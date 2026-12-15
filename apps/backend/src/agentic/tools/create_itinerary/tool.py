from collections.abc import Awaitable, Callable
from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.skills.runner import SkillRunner
from src.agentic.tools.create_itinerary.contract import (
    CreateItineraryChatbotToolInput,
    CreateItineraryToolInput,
    CreateItineraryToolOutput,
    summarize_days,
)
from src.agentic.tools.shared.contract import ApprovalStageOutcome, ToolError
from src.agentic.tools.shared.poi_catalog import require_poi
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import ItineraryResponse
from src.shared.planning_preview import StagedPlanPreview
from src.shared.trip_profile_dto import (
    MAX_TRAVELERS,
    MAX_TRIP_DAYS,
    BudgetVnd,
    LodgingMode,
    LodgingPreference,
    Travelers,
    TripProfile,
)

NAME = "create_itinerary"
CreateItineraryRunner = Callable[
    [AuthenticatedRunContext, TripProfile, CreateItineraryToolInput], Awaitable[ItineraryResponse]
]
CreateItineraryStager = Callable[
    [CreateItineraryToolInput | CreateItineraryChatbotToolInput, StagedPlanPreview],
    Awaitable[ApprovalStageOutcome],
]


def validate_poi_constraints(
    destinations: DestinationRegistry,
    destination_id: str,
    include: tuple[str, ...],
    exclude: tuple[str, ...],
    mode: LodgingMode | None,
    accommodation_id: str | None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    missing = ("accommodation_poi_id",) if mode == "selected" and not accommodation_id else ()
    issues = []
    if set(include) & set(exclude):
        issues.append("poi_constraints_overlap")
    for name, values in (("must_include_poi_ids", include), ("must_exclude_poi_ids", exclude)):
        try:
            for value in values:
                require_poi(destinations, destination_id, value)
        except ToolError as error:
            if error.code != "not_found":
                raise
            issues.append(f"invalid_{name}")
    if accommodation_id:
        if mode in {"none", "auto"}:
            issues.append("accommodation_requires_selected_lodging")
        try:
            if (
                require_poi(destinations, destination_id, accommodation_id).category
                != "accommodation"
            ):
                issues.append("invalid_accommodation_poi_id")
        except ToolError as error:
            if error.code != "not_found":
                raise
            issues.append("invalid_accommodation_poi_id")
    return missing, tuple(issues)


def check_draft_scope(draft: ItineraryResponse, destination_id: str, source: str) -> None:
    if (
        draft.destination_id != destination_id
        or draft.itinerary.destination_id != destination_id
        or any(
            slot.destination_id != destination_id
            for day in draft.itinerary.days
            for slot in day.slots
        )
        or draft.status != "draft"
    ):
        raise ToolError("invalid_data", source)


def resolve_scoped_destination(
    context: AuthenticatedRunContext,
    requested: str | None,
    destinations: DestinationRegistry,
    source: str,
) -> str:
    """Resolve one enabled destination without letting a pinned context switch scope."""
    destination = context.destination_id
    if destination is not None:
        if requested is not None and requested != destination:
            raise ToolError("invalid_data", source)
    else:
        if requested is None:
            raise ToolError("invalid_data", source)
        destination = requested
    try:
        destinations.get(destination)
    except ValueError:
        raise ToolError("invalid_data", source) from None
    return destination


def scoped_chatbot_context(
    context: AuthenticatedRunContext, destination: str, source: str, *, trip_id=None
) -> AuthenticatedRunContext:
    if context.actor != "chatbot":
        raise ToolError("permission_denied", source)
    if context.destination_id is not None and context.destination_id != destination:
        raise ToolError("invalid_data", source)
    if context.trip_id is not None and trip_id is not None and context.trip_id != trip_id:
        raise ToolError("invalid_data", source)
    if context.destination_id == destination and (trip_id is None or context.trip_id == trip_id):
        return context
    return context.model_copy(update={"destination_id": destination, "trip_id": trip_id})


def scoped_skill_runner(
    runner: SkillRunner | None, context: AuthenticatedRunContext, source: str
) -> SkillRunner | None:
    if runner is None:
        return None
    if runner.context.actor != "chatbot" or runner.context.user_id != context.user_id:
        raise ToolError("permission_denied", source)
    return runner.with_context(context)


def map_workflow_error(error: HTTPException, source: str) -> ToolError:
    if error.status_code in (401, 403):
        return ToolError("permission_denied", source)
    if error.status_code == 404:
        return ToolError("not_found", source)
    if error.status_code == 409:
        return ToolError("conflict", source)
    if error.status_code == 504:
        return ToolError("timeout", source)
    return ToolError("unavailable", source)


class CreateItineraryTool:
    def __init__(
        self,
        destinations: DestinationRegistry,
        *,
        session: AsyncSession | None = None,
        runner: CreateItineraryRunner | None = None,
        skills: SkillRunner | None = None,
        preview_stager: CreateItineraryStager | None = None,
    ) -> None:
        self._destinations = destinations
        self._session = session
        self._runner = runner
        self._skills = skills
        self._preview_stager = preview_stager

    async def _create(
        self, context: AuthenticatedRunContext, profile: TripProfile, args: CreateItineraryToolInput
    ) -> ItineraryResponse | StagedPlanPreview:
        if self._runner is not None:
            return await self._runner(context, profile, args)
        if self._session is None:
            raise ToolError("unavailable", NAME)
        from src.modules.trip.trip_planning_service import TripPlanningService

        async def on_review() -> None:
            return None

        if self._preview_stager is not None:
            return await TripPlanningService(self._session).preview_draft_plan_for_chat(
                context.user_id,
                profile,
                title=args.title,
                feedback=list(args.feedback),
                must_exclude_poi_ids=args.must_exclude_poi_ids,
                must_include_poi_ids=args.must_include_poi_ids,
            )
        return await TripPlanningService(self._session).create_draft_plan_for_chat(
            context.user_id,
            profile,
            title=args.title,
            feedback=list(args.feedback),
            must_exclude_poi_ids=args.must_exclude_poi_ids,
            on_review=on_review,
            must_include_poi_ids=args.must_include_poi_ids,
        )

    async def execute(
        self,
        context: AuthenticatedRunContext,
        arguments: CreateItineraryToolInput | CreateItineraryChatbotToolInput,
    ) -> CreateItineraryToolOutput:
        if context.actor != "chatbot":
            raise ToolError("permission_denied", NAME)
        destination = resolve_scoped_destination(
            context,
            getattr(arguments, "destination_id", None),
            self._destinations,
            NAME,
        )
        call_context = scoped_chatbot_context(context, destination, NAME)
        skills = scoped_skill_runner(self._skills, call_context, NAME)
        args = arguments
        start, end, adults, budget = (
            args.start_date,
            args.end_date,
            args.adults,
            args.budget_total_vnd,
        )
        missing, issues = validate_poi_constraints(
            self._destinations,
            destination,
            args.must_include_poi_ids,
            args.must_exclude_poi_ids,
            args.lodging_mode,
            args.accommodation_poi_id,
        )
        missing += tuple(
            field
            for field, value in (
                ("start_date", start),
                ("end_date", end),
                ("adults", adults),
                ("budget_total_vnd", budget),
            )
            if value is None
        )
        if start is not None and end is not None and not 0 <= (end - start).days < MAX_TRIP_DAYS:
            issues += ("invalid_date_range",)
        if args.children < 0 or (
            adults is not None and not 1 <= adults <= MAX_TRAVELERS - args.children
        ):
            issues += ("invalid_traveler_count",)
        if args.children > 0 and not args.child_ages:
            missing += ("child_ages",)
        elif len(args.child_ages) != args.children:
            issues += ("child_ages_count_mismatch",)
        if budget is not None and budget <= 0:
            issues += ("invalid_budget",)
        if missing or issues:
            return CreateItineraryToolOutput(
                status="needs_clarification",
                destination_id=destination,
                missing_fields=missing,
                issues=issues,
            )
        try:
            lodging_mode = args.lodging_mode or ("selected" if args.accommodation_poi_id else None)
            profile = TripProfile(
                destination_id=destination,
                start_date=start,
                end_date=end,
                travelers=Travelers(adults=adults, children=list(args.child_ages))
                if adults is not None
                else None,
                budget_vnd=BudgetVnd(total=budget),
                pace=args.pace,
                interests=list(args.interests),
                transport=args.transport,
                language=args.language,
                route="plan",
                preferred_poi_ids=list(args.must_include_poi_ids),
                lodging=LodgingPreference(
                    mode=lodging_mode, accommodation_poi_id=args.accommodation_poi_id
                )
                if lodging_mode
                else None,
            )
        except ValidationError:
            return CreateItineraryToolOutput(
                status="needs_clarification",
                destination_id=destination,
                issues=("invalid_trip_profile",),
            )

        async def plan(_: UUID) -> ItineraryResponse:
            created = await self._create(call_context, profile, args)
            return created.response if isinstance(created, StagedPlanPreview) else created

        staged: StagedPlanPreview | None = None
        approval: ApprovalStageOutcome | None = None
        try:
            if self._preview_stager is not None:
                created = await self._create(call_context, profile, args)
                if not isinstance(created, StagedPlanPreview):
                    raise ToolError("unavailable", NAME)
                staged = created
                draft = staged.response
                approval = await self._preview_stager(args, staged)
            elif skills is None:
                created = await self._create(call_context, profile, args)
                if isinstance(created, StagedPlanPreview):
                    raise ToolError("invalid_data", NAME)
                draft = created
            else:
                skill = await skills.require("itinerary-planning", node=NAME)
                created = await skills.run(skill, plan, node=NAME)
                if isinstance(created, StagedPlanPreview):
                    raise ToolError("invalid_data", NAME)
                draft = created
        except HTTPException as error:
            if error.status_code != 422:
                raise map_workflow_error(error, NAME) from None
            return CreateItineraryToolOutput(
                status="validation_failed",
                destination_id=destination,
                issues=("itinerary_validation_failed",),
            )
        check_draft_scope(draft, destination, NAME)
        if draft.validation_status == "invalid" or not draft.validation.is_valid:
            return CreateItineraryToolOutput(
                status="validation_failed",
                destination_id=destination,
                issues=("itinerary_validation_failed",),
            )
        return CreateItineraryToolOutput(
            status="preview_ready" if approval is not None else "draft_created",
            destination_id=destination,
            trip_id=str(draft.trip_id),
            version=draft.version,
            trip_status="draft",
            validation_status=draft.validation_status,
            review_status="requires_attention"
            if draft.requires_user_attention
            else ("reviewed" if draft.review_complete else "incomplete"),
            days=summarize_days(draft),
            approval_id=str(approval.approval_id) if approval is not None else None,
            expires_at=approval.expires_at if approval is not None else None,
        )
