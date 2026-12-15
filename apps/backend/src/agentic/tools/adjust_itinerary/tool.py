import re
import unicodedata
from collections.abc import Awaitable, Callable
from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.skills.runner import SkillRunner
from src.agentic.tools.adjust_itinerary.contract import (
    AdjustItineraryChatbotToolInput,
    AdjustItineraryToolInput,
    AdjustItineraryToolOutput,
)
from src.agentic.tools.create_itinerary.contract import summarize_days
from src.agentic.tools.create_itinerary.tool import (
    check_draft_scope,
    map_workflow_error,
    resolve_scoped_destination,
    scoped_chatbot_context,
    scoped_skill_runner,
    validate_poi_constraints,
)
from src.agentic.tools.shared.contract import ApprovalStageOutcome, ToolError
from src.modules.trip.trip_dto import ReplanItineraryRequest
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import ItineraryDTO, ItineraryResponse
from src.shared.planning_preview import StagedPlanPreview
from src.shared.trip_state_dto import TripState

NAME = "adjust_itinerary"
DURATION_CHANGE_ISSUE = "duration_change_unsupported"
NO_ITINERARY_CHANGES = "no_itinerary_changes_persisted"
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
AdjustItineraryStager = Callable[
    [AdjustItineraryToolInput | AdjustItineraryChatbotToolInput, StagedPlanPreview],
    Awaitable[ApprovalStageOutcome],
]

_NUMBER = (
    r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"mot|hai|ba|bon|nam|sau|bay|tam|chin|muoi)"
)
_DAY = r"(?:day|days|ngay)"
_TRIP = r"(?:trip|itinerary|plan|draft|chuyen di|lich trinh|ke hoach|ban nhap)"
_GAP = r"[^.!?\n]{0,60}"
_SHORTEN = (
    r"(?:shorten(?:ed|ing)?|reduce(?:d|ing)?|cut|trim(?:med|ming)?|"
    r"compress(?:ed|ing)?|condense(?:d|ing)?|rut ngan|rut gon)"
)
_EXTEND = (
    r"(?:extend(?:ed|ing)?|lengthen(?:ed|ing)?|expand(?:ed|ing)?|"
    r"stretch(?:ed|ing)?|prolong(?:ed|ing)?|keo dai)"
)
_CHANGE = (
    r"(?:change(?:d|ing)?|set|make|made|turn(?:ed|ing)?|convert(?:ed|ing)?|"
    r"adjust(?:ed|ing)?|alter(?:ed|ing)?|doi)"
)
_NEGATED_DURATION_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\bkhong\s+(?:thay\s+)?doi\s+(?:so\s+)?ngay\b",
        r"\bkhong\s+(?:thay\s+)?doi\s+(?:so\s+)?thoi\s+luong"
        r"(?:\s+(?:chuyen\s+di|lich\s+trinh|trip))?\b",
        r"\bgiu\s+nguyen\s+(?:so\s+)?ngay\b",
        r"\bgiu\s+nguyen\s+(?:so\s+)?thoi\s+luong\b",
        r"\b(?:without|no)\s+chang(?:e|ing)\s+(?:the\s+)?(?:trip\s+)?"
        r"(?:length|duration|number\s+of\s+days|day\s+count)\b",
        r"\b(?:do\s+not|don't|dont)\s+change\s+(?:the\s+)?(?:trip\s+)?"
        r"(?:length|duration|number\s+of\s+days|day\s+count)\b",
        r"\bkeep\s+(?:the\s+)?(?:same\s+)?"
        r"(?:number\s+of\s+days|day\s+count|trip\s+length|trip\s+duration)\b",
    )
)
_DURATION_CHANGE_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        rf"\b{_SHORTEN}\b{_GAP}\b{_TRIP}\b",
        rf"\b{_EXTEND}\b{_GAP}\b{_TRIP}\b",
        rf"\b{_SHORTEN}\b{_GAP}\b(?:to|into|down to|con|thanh|xuong)\b{_GAP}{_NUMBER}[\s-]*{_DAY}\b",
        rf"\b{_EXTEND}\b{_GAP}\b(?:to|into|con|thanh|len)\b{_GAP}{_NUMBER}[\s-]*{_DAY}\b",
        rf"\b{_SHORTEN}\b{_GAP}\bby\b{_GAP}{_NUMBER}[\s-]*{_DAY}\b",
        rf"\b{_EXTEND}\b{_GAP}\bby\b{_GAP}{_NUMBER}[\s-]*{_DAY}\b",
        rf"\b(?:add|remove|drop|delete|insert)\s+(?:an?\s+|one\s+|another\s+|extra\s+|more\s+|fewer\s+|less\s+|\d+\s+)?{_DAY}\b",
        rf"\b(?:remove|drop|delete|cut|add|insert)\b{_GAP}\b(?:first|second|third|fourth|fifth|last|final|extra|another)\s+{_DAY}\b",
        rf"\b(?:them|bot|giam|tang)\s+(?:them\s+|bot\s+|giam\s+|tang\s+)?"
        rf"(?:so\s+)?(?:{_NUMBER}\s*)?{_DAY}\b",
        rf"\b(?:xoa|bo)\s+(?:bot\s+)?(?:{_NUMBER}\s*)?{_DAY}\b",
        rf"\b(?:fewer|more|less|extra)\b\s+{_DAY}\b",
        rf"\b{_DAY}\b\s+(?:fewer|more|less)\b",
        rf"\b{_CHANGE}\b{_GAP}\b(?:to|into|thanh|con)\b{_GAP}(?:an?\s+)?{_NUMBER}[\s-]*{_DAY}\b",
        rf"\bmake\b{_GAP}\b(?:it|this|that|the trip|the plan|the draft)\b{_GAP}(?:an?\s+)?{_NUMBER}[\s-]*{_DAY}\b",
        rf"\b(?:change(?:d|ing)?|alter(?:ed|ing)?|adjust(?:ed|ing)?|set|doi)\b{_GAP}\b(?:trip length|trip duration|number of days|day count|so ngay|thoi luong chuyen di)\b",
        rf"\b{_NUMBER}[\s-]*{_DAY}\b{_GAP}\b(?:instead of|rather than|thay vi)\b",
    )
)


def feedback_requests_duration_change(feedback: tuple[str, ...]) -> bool:
    """Detect a requested trip-length change that scoped replanning cannot persist."""
    folded = " ".join(feedback).casefold().replace("đ", "d")
    text = "".join(
        character
        for character in unicodedata.normalize("NFD", folded)
        if not unicodedata.combining(character)
    )
    for pattern in _NEGATED_DURATION_PATTERNS:
        text = pattern.sub(" ", text)
    return any(pattern.search(text) for pattern in _DURATION_CHANGE_PATTERNS)


SlotSnapshot = tuple[str, str | None, str | None, str, str]
DaySnapshot = tuple[int, tuple[SlotSnapshot, ...]]


def _snapshot_days(
    itinerary: ItineraryDTO, target_days: tuple[int, ...]
) -> tuple[DaySnapshot, ...]:
    selected = frozenset(target_days)
    return tuple(
        (
            day.day_number,
            tuple(
                (
                    slot.poi_id,
                    slot.poi_name,
                    slot.slot_role,
                    slot.start_time.isoformat(),
                    slot.end_time.isoformat(),
                )
                for slot in day.slots
            ),
        )
        for day in itinerary.days
        if not selected or day.day_number in selected
    )


class AdjustItineraryTool:
    def __init__(
        self,
        destinations: DestinationRegistry,
        *,
        session: AsyncSession | None = None,
        runner: AdjustItineraryRunner | None = None,
        skills: SkillRunner | None = None,
        version_resolver: Callable[[AuthenticatedRunContext], Awaitable[int]] | None = None,
        preview_stager: AdjustItineraryStager | None = None,
    ) -> None:
        self._destinations = destinations
        self._session = session
        self._runner = runner
        self._skills = skills
        self._version_resolver = version_resolver
        self._preview_stager = preview_stager

    async def _adjust(
        self, context: AuthenticatedRunContext, request: ReplanItineraryRequest
    ) -> ItineraryResponse | StagedPlanPreview:
        if self._runner is not None:
            return await self._runner(context, request)
        if self._session is None or context.trip_id is None:
            raise ToolError("unavailable", NAME)
        from src.modules.trip.trip_planning_service import TripPlanningService

        if self._preview_stager is not None:
            return await TripPlanningService(self._session).preview_replan_for_chat(
                context.user_id,
                context.trip_id,
                request,
                expected_destination_id=context.destination_id,
            )
        return await TripPlanningService(self._session).replan_itinerary(
            context.user_id,
            context.trip_id,
            request,
            expected_destination_id=context.destination_id,
        )

    async def _owned_trip(
        self, context: AuthenticatedRunContext, trip_id: UUID
    ) -> tuple[str, int, frozenset[str]] | None:
        if self._session is None:
            raise ToolError("unavailable", NAME)
        from src.modules.trip.trip_service import TripService

        try:
            active = await TripService(self._session).get_trip(context.user_id, trip_id)
            destination = active.destination_id
            version = active.version
            state_json = active.state_json
        except HTTPException as error:
            if error.status_code == 404:
                return None
            raise map_workflow_error(error, NAME) from None
        finally:
            await self._session.rollback()
        if destination is None:
            return None
        try:
            state = TripState.model_validate(state_json)
        except ValidationError:
            raise ToolError("invalid_data", NAME) from None
        return destination, version, frozenset(state.completed_slot_ids)

    async def execute(
        self,
        context: AuthenticatedRunContext,
        arguments: AdjustItineraryToolInput | AdjustItineraryChatbotToolInput,
    ) -> AdjustItineraryToolOutput:
        if context.actor != "chatbot":
            raise ToolError("permission_denied", NAME)
        args = arguments
        requested_trip_id = context.trip_id or getattr(args, "trip_id", None)
        destination = context.destination_id
        resolved_version: int | None = None
        completed: frozenset[str] = frozenset()
        if destination is None:
            if requested_trip_id is None:
                return AdjustItineraryToolOutput(
                    status="needs_clarification",
                    destination_id=None,
                    trip_id=None,
                    missing_fields=("trip_id",),
                    issues=("no_active_trip",),
                )
            owned = await self._owned_trip(context, requested_trip_id)
            if owned is None:
                return AdjustItineraryToolOutput(
                    status="needs_clarification",
                    destination_id=None,
                    trip_id=None,
                    issues=("no_active_trip",),
                )
            destination, resolved_version, completed = owned
            destination = resolve_scoped_destination(context, destination, self._destinations, NAME)
        elif requested_trip_id is None:
            return AdjustItineraryToolOutput(
                status="needs_clarification", destination_id=destination, issues=("no_active_trip",)
            )
        call_context = scoped_chatbot_context(context, destination, NAME, trip_id=requested_trip_id)
        skills = scoped_skill_runner(self._skills, call_context, NAME)
        trip_id = requested_trip_id
        instruction = "\n".join(text.strip() for text in args.feedback if text.strip()) or None
        if feedback_requests_duration_change(args.feedback):
            active_version = resolved_version
            if active_version is None and self._session is not None:
                owned = await self._owned_trip(context, trip_id)
                if owned is None:
                    return AdjustItineraryToolOutput(
                        status="needs_clarification",
                        destination_id=destination,
                        trip_id=None,
                        issues=("no_active_trip",),
                    )
                owned_destination, active_version, _ = owned
                if owned_destination != destination:
                    raise ToolError("invalid_data", NAME)
            if active_version is None and self._version_resolver is not None:
                active_version = await self._version_resolver(call_context)
            if active_version is None:
                active_version = args.expected_version
            return AdjustItineraryToolOutput(
                status="needs_clarification",
                destination_id=destination,
                trip_id=str(trip_id),
                version=active_version,
                issues=(DURATION_CHANGE_ISSUE,),
            )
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
        try:
            request = ReplanItineraryRequest(
                expected_version=args.expected_version if args.expected_version is not None else 1,
                instruction=instruction,
                target_days=args.target_days,
                must_include_poi_ids=args.must_include_poi_ids,
                must_exclude_poi_ids=args.must_exclude_poi_ids,
                lodging_mode=args.lodging_mode,
                accommodation_poi_id=args.accommodation_poi_id,
                budget_total_vnd=args.budget_total_vnd,
            )
        except ValidationError:
            return AdjustItineraryToolOutput(
                status="needs_clarification",
                destination_id=destination,
                issues=("invalid_or_missing_adjustment_directive",),
            )

        try:
            version = (
                args.expected_version if args.expected_version is not None else resolved_version
            )
            before_snapshot: tuple[DaySnapshot, ...] | None = None
            before_budget: int | None = None
            if self._session is not None and self._runner is None:
                from src.modules.trip.trip_service import TripService

                try:
                    active = await TripService(self._session).get_trip(
                        context.user_id, trip_id, destination_id=destination
                    )
                    version = active.version if version is None else version
                    active_state = TripState.model_validate(active.state_json)
                    if (
                        active_state.profile is not None
                        and active_state.profile.budget_vnd is not None
                    ):
                        before_budget = active_state.profile.budget_vnd.total
                    if not completed:
                        completed = frozenset(active_state.completed_slot_ids)
                    if active_state.itinerary is not None:
                        try:
                            saved = ItineraryDTO.model_validate(active_state.itinerary["itinerary"])
                        except (KeyError, ValidationError):
                            before_snapshot = None
                        else:
                            before_snapshot = _snapshot_days(saved, args.target_days)
                finally:
                    await self._session.rollback()
            if version is None and self._version_resolver is not None:
                version = await self._version_resolver(call_context)
            if version is None:
                raise ToolError("unavailable", NAME)
            request = ReplanItineraryRequest.model_validate(
                request.model_dump() | {"expected_version": version}
            )

            async def plan(_: UUID) -> ItineraryResponse:
                adjusted = await self._adjust(call_context, request)
                return adjusted.response if isinstance(adjusted, StagedPlanPreview) else adjusted

            staged: StagedPlanPreview | None = None
            approval: ApprovalStageOutcome | None = None
            if self._preview_stager is not None:
                adjusted = await self._adjust(call_context, request)
                if not isinstance(adjusted, StagedPlanPreview):
                    raise ToolError("unavailable", NAME)
                staged = adjusted
                draft = staged.response
            elif skills is None:
                adjusted = await self._adjust(call_context, request)
                if isinstance(adjusted, StagedPlanPreview):
                    raise ToolError("invalid_data", NAME)
                draft = adjusted
            else:
                skill = await skills.require("itinerary-adjustment", node=NAME)
                adjusted = await skills.run(skill, plan, node=NAME)
                if isinstance(adjusted, StagedPlanPreview):
                    raise ToolError("invalid_data", NAME)
                draft = adjusted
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
                    destination_id=destination if context.destination_id is not None else None,
                    trip_id=None,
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
        warnings: tuple[str, ...] = ()
        unchanged = (
            before_snapshot is not None
            and _snapshot_days(draft.itinerary, args.target_days) == before_snapshot
            and (args.budget_total_vnd is None or args.budget_total_vnd == before_budget)
            and args.lodging_mode is None
            and args.accommodation_poi_id is None
        )
        if unchanged:
            warnings = (NO_ITINERARY_CHANGES,)
        elif self._preview_stager is not None and staged is not None:
            approval = await self._preview_stager(args, staged)
        return AdjustItineraryToolOutput(
            status="preview_ready" if approval is not None else "draft_adjusted",
            destination_id=destination,
            trip_id=str(draft.trip_id),
            version=draft.version,
            trip_status="draft",
            preserved_completed_slots=True,
            warnings=warnings,
            days=summarize_days(draft, completed_slot_ids=completed),
            approval_id=str(approval.approval_id) if approval is not None else None,
            expires_at=approval.expires_at if approval is not None else None,
        )
