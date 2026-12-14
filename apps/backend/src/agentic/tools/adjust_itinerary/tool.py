from collections.abc import Awaitable, Callable
from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.skills.runner import SkillRunner
from src.agentic.tools.adjust_itinerary.contract import (
    AdjustItineraryToolInput,
    AdjustItineraryToolOutput,
)
from src.agentic.tools.create_itinerary.contract import summarize_days
from src.agentic.tools.create_itinerary.tool import (
    check_draft_scope,
    map_workflow_error,
    validate_poi_constraints,
)
from src.agentic.tools.shared.contract import ToolError
from src.modules.trip.trip_dto import ReplanItineraryRequest
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import ItineraryResponse
from src.shared.trip_state_dto import TripState

NAME = "adjust_itinerary"
CONFLICT_ISSUES = {
    "Trip version conflict": "stale_trip_version",
    "Trip state has changed; reload it and try again": "stale_trip_version",
    "Trip has completed slots or a pending decision": "completed_slots_or_pending_decision",
    "Cannot exclude a completed slot POI": "completed_slot_conflict",
    "Cannot change accommodation anchored by completed slots or preserved days": "locked_accommodation_conflict",
    "Cannot exclude the locked accommodation": "locked_accommodation_conflict",
}
AdjustItineraryRunner = Callable[
    [AuthenticatedRunContext, ReplanItineraryRequest], Awaitable[ItineraryResponse]
]


class AdjustItineraryTool:
    def __init__(
        self,
        destinations: DestinationRegistry,
        *,
        session: AsyncSession | None = None,
        runner: AdjustItineraryRunner | None = None,
        skills: SkillRunner | None = None,
        version_resolver: Callable[[AuthenticatedRunContext], Awaitable[int]] | None = None,
    ) -> None:
        self._destinations = destinations
        self._session = session
        self._runner = runner
        self._skills = skills
        self._version_resolver = version_resolver

    async def _adjust(
        self, context: AuthenticatedRunContext, request: ReplanItineraryRequest
    ) -> ItineraryResponse:
        if self._runner is not None:
            return await self._runner(context, request)
        if self._session is None or context.trip_id is None:
            raise ToolError("unavailable", NAME)
        from src.modules.trip.trip_planning_service import TripPlanningService

        return await TripPlanningService(self._session).replan_itinerary(
            context.user_id,
            context.trip_id,
            request,
            expected_destination_id=context.destination_id,
        )

    async def execute(
        self, context: AuthenticatedRunContext, arguments: AdjustItineraryToolInput
    ) -> AdjustItineraryToolOutput:
        if context.actor != "chatbot" or (
            self._skills is not None and self._skills.context != context
        ):
            raise ToolError("permission_denied", NAME)
        destination, trip_id = context.destination_id, context.trip_id
        if destination is None:
            raise ToolError("invalid_data", NAME)
        if trip_id is None:
            return AdjustItineraryToolOutput(
                status="needs_clarification", destination_id=destination, issues=("no_active_trip",)
            )
        args = arguments
        missing, issues = validate_poi_constraints(
            self._destinations,
            destination,
            args.must_include_poi_ids,
            args.must_exclude_poi_ids,
            args.lodging_mode,
            args.accommodation_poi_id,
        )
        if missing or issues:
            return AdjustItineraryToolOutput(
                status="needs_clarification",
                destination_id=destination,
                missing_fields=missing,
                issues=issues,
            )
        instruction = "\n".join(text.strip() for text in args.feedback if text.strip()) or None
        try:
            request = ReplanItineraryRequest(
                expected_version=args.expected_version if args.expected_version is not None else 1,
                instruction=instruction,
                target_days=args.target_days,
                must_include_poi_ids=args.must_include_poi_ids,
                must_exclude_poi_ids=args.must_exclude_poi_ids,
                lodging_mode=args.lodging_mode,
                accommodation_poi_id=args.accommodation_poi_id,
            )
        except ValidationError:
            return AdjustItineraryToolOutput(
                status="needs_clarification",
                destination_id=destination,
                issues=("invalid_or_missing_adjustment_directive",),
            )

        completed: frozenset[str] = frozenset()
        try:
            version = args.expected_version
            if self._session is not None and self._runner is None:
                from src.modules.trip.trip_service import TripService

                try:
                    active = await TripService(self._session).get_trip(
                        context.user_id, trip_id, destination_id=destination
                    )
                    version = active.version if version is None else version
                    completed = frozenset(
                        TripState.model_validate(active.state_json).completed_slot_ids
                    )
                finally:
                    await self._session.rollback()
            if version is None and self._version_resolver is not None:
                version = await self._version_resolver(context)
            if version is None:
                raise ToolError("unavailable", NAME)
            request = ReplanItineraryRequest.model_validate(
                request.model_dump() | {"expected_version": version}
            )

            async def plan(_: UUID) -> ItineraryResponse:
                return await self._adjust(context, request)

            if self._skills is None:
                draft = await self._adjust(context, request)
            else:
                skill = await self._skills.require("itinerary-adjustment", node=NAME)
                draft = await self._skills.run(skill, plan, node=NAME)
        except ValidationError:
            return AdjustItineraryToolOutput(
                status="conflict", destination_id=destination, issues=("invalid_active_trip_state",)
            )
        except HTTPException as error:
            if error.status_code == 409:
                issue = (
                    CONFLICT_ISSUES.get(error.detail, "trip_revision_conflict")
                    if isinstance(error.detail, str)
                    else "trip_revision_conflict"
                )
                return AdjustItineraryToolOutput(
                    status="conflict",
                    destination_id=destination,
                    issues=(issue,),
                )
            if error.status_code == 422:
                return AdjustItineraryToolOutput(
                    status="validation_failed",
                    destination_id=destination,
                    issues=("itinerary_validation_failed",),
                )
            if error.status_code == 404:
                return AdjustItineraryToolOutput(
                    status="needs_clarification",
                    destination_id=destination,
                    issues=("no_active_trip",),
                )
            raise map_workflow_error(error, NAME) from None
        check_draft_scope(draft, destination, NAME)
        if draft.trip_id != trip_id:
            raise ToolError("invalid_data", NAME)
        if draft.validation_status == "invalid" or not draft.validation.is_valid:
            return AdjustItineraryToolOutput(
                status="validation_failed",
                destination_id=destination,
                issues=("itinerary_validation_failed",),
            )
        return AdjustItineraryToolOutput(
            status="draft_adjusted",
            destination_id=destination,
            trip_id=str(draft.trip_id),
            version=draft.version,
            trip_status="draft",
            preserved_completed_slots=True,
            days=summarize_days(draft, completed_slot_ids=completed),
        )
