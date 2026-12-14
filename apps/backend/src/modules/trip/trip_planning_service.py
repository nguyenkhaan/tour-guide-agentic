# Lập lịch trình UC-02: kiểm owner/version/profile, chạy lệnh plan của graph trip rồi lưu itinerary.
import asyncio
import inspect
import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from functools import partial, wraps
from time import perf_counter
from typing import Any, Literal, Protocol, runtime_checkable

from fastapi import HTTPException
from fastapi import status as http_status
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.memory.contract import UserPreferenceMemoryItem, UserPreferenceSnapshot
from src.agentic.memory.planning import PlannerMemoryPolicy
from src.agentic.memory.reader import MemoryReader, exclude_saved_memories
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.tools.get_poi.tool import GetPoiTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.privacy import sanitize_replan_feedback
from src.agentic.trace.database_sink import DatabaseTraceSink, write_trace_events
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.intake.nodes.validate_profile import (
    build_accommodation_question,
    profile_from_client,
)
from src.agentic.workflows.planning.contract import (
    PlannerDraft,
    PlannerDraftDay,
    PlannerDraftStop,
    PlanningResult,
)
from src.agentic.workflows.planning.graph import create_planner_agent
from src.agentic.workflows.planning.review_adapter import PlannerReviewAdapter
from src.agentic.workflows.planning_review.graph import (
    PlanningReviewResult,
    ReviewProgressPhase,
    create_planning_review_agent,
)
from src.agentic.workflows.trip.contract import TripWorkflowDeps
from src.agentic.workflows.trip.graph import create_trip_workflow
from src.db import get_sessionmaker
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.trip_states import TripStateModel
from src.modules.booking.booking_service import BookingService
from src.modules.memory_proposal.memory_proposal_service import (
    PENDING_MEMORY_PROPOSALS,
    MemoryProposalStore,
    trip_profile_digest,
)
from src.modules.trip.trip_dto import (
    CandidateDependency,
    CandidatePreparationResult,
    CandidateReviewSummary,
    ItineraryCandidate,
    PrepareItineraryRequest,
    ReplanItineraryRequest,
    TripResponse,
    compute_itinerary_diff,
)
from src.modules.trip.trip_service import TripService
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import (
    LODGING_ROLES,
    CreateItineraryRequest,
    DayPlanDTO,
    DayWeatherDTO,
    ItineraryDTO,
    ItineraryProgressEvent,
    ItineraryResponse,
    ItineraryRunState,
    ItineraryRunStatusResponse,
    ItineraryRunStepStatus,
    PlannerMemoryContext,
    RunStepName,
    RunStepState,
    SlotDTO,
)
from src.shared.memory_dto import (
    PlanningMemoryCandidate,
    PlanningMemoryItem,
    PlanningMemoryReference,
    TripPlanningMemoriesResponse,
)
from src.shared.review_dto import REVIEWER_NAMES
from src.shared.trip_profile_dto import LodgingPreference, TripProfile
from src.shared.trip_state_dto import TripState

logger = logging.getLogger(__name__)

_PLANNER_ERROR_STATUS = {
    "conflict": (http_status.HTTP_409_CONFLICT, "Trip profile is not ready for planning"),
    "invalid_data": (http_status.HTTP_422_UNPROCESSABLE_CONTENT, "Itinerary planning failed"),
}

_RUN_STEP_ORDER: tuple[RunStepName, ...] = (
    "gather_facts",
    "draft_itinerary",
    "enrich_slots",
    "validate_draft",
    "review_draft",
)
_REVISION_RESET_STEPS: tuple[RunStepName, ...] = (
    "draft_itinerary",
    "enrich_slots",
    "validate_draft",
    "review_draft",
)
_RUN_STEP_MAP: dict[str, RunStepName] = {step: step for step in _RUN_STEP_ORDER}
_MAX_COMPLETED_RUNS = 200
_MAX_ACTIVE_RUNS_PER_USER = 2
_MAX_ACTIVE_RUNS_TOTAL = 32
RUN_IN_PROGRESS_DETAIL = "An itinerary run is already in progress for this trip"


def _planning_memory_label(item: UserPreferenceMemoryItem, poi_names: dict[str, str]) -> str:
    value = item.value
    if item.kind == "pace":
        pace_labels = {"relaxed": "Thong thả", "moderate": "Vừa phải", "packed": "Dày lịch"}
        pace = pace_labels.get(str(value.get("preferred_pace")))
        return f"Nhịp độ: {pace}" if pace else "Nhịp độ đã lưu"
    if item.kind == "food_preference":
        dish = value.get("cuisine_or_dish")
        if not isinstance(dish, str) or not dish.strip():
            return "Sở thích ăn uống"
        if dish.strip().casefold() in {"vegetarian", "ăn chay"}:
            return "Ăn chay" if value.get("preference") == "like" else "Hạn chế món chay"
        prefix = "Hạn chế" if value.get("preference") == "dislike" else "Ưu tiên"
        return f"{prefix} {dish.strip()}"
    if item.kind == "dietary_allergy":
        label = value.get("label_vi") or value.get("item")
        return f"Dị ứng: {label.strip()}" if isinstance(label, str) else "Lưu ý dị ứng"
    if item.kind == "mobility":
        if value.get("requires_step_free_access") is True:
            return "Cần lối đi không bậc thang"
        return "Lưu ý hỗ trợ di chuyển"
    if item.kind == "visited_poi":
        name = poi_names.get(str(value.get("poi_id")))
        return f"Đã ghé: {name}" if name else "Địa điểm đã ghé"
    return "Ghi chú đã lưu"


@dataclass
class _ItineraryRunRecord:
    run_id: uuid.UUID
    trip_id: uuid.UUID
    user_id: str
    destination_id: str
    updated_at: datetime
    status: ItineraryRunState = "running"
    current_step: RunStepName | None = "gather_facts"
    round: int = 0
    review_round: int = 0
    steps: dict[RunStepName, ItineraryRunStepStatus] = field(default_factory=dict)
    result: ItineraryResponse | None = None
    error_detail: str | None = None
    task: asyncio.Task[None] | None = None

    @classmethod
    def create(
        cls, *, run_id: uuid.UUID, trip_id: uuid.UUID, user_id: str, destination_id: str
    ) -> "_ItineraryRunRecord":
        now = datetime.now(UTC)
        steps: dict[RunStepName, ItineraryRunStepStatus] = {
            step: ItineraryRunStepStatus(step=step, status="pending", round=0, updated_at=now)
            for step in _RUN_STEP_ORDER
        }
        return cls(
            run_id=run_id,
            trip_id=trip_id,
            user_id=user_id,
            destination_id=destination_id,
            updated_at=now,
            steps=steps,
        )

    def apply_progress(self, event: ItineraryProgressEvent) -> None:
        if self.status != "running":
            return
        step_name = _RUN_STEP_MAP.get(event.stage)
        if step_name is None:
            return
        now = datetime.now(UTC)
        step_state: RunStepState
        if event.status in ("completed", "warning"):
            step_state = "completed"
        elif event.status == "failed":
            step_state = "failed"
        else:
            step_state = "running"

        if step_name == "draft_itinerary" and step_state == "running" and event.round > 1:
            for later_step in ("enrich_slots", "validate_draft"):
                self.steps[later_step] = ItineraryRunStepStatus(
                    step=later_step, status="pending", round=event.round, updated_at=now
                )

        self.current_step = step_name
        self.round = event.round
        self.steps[step_name] = ItineraryRunStepStatus(
            step=step_name, status=step_state, round=event.round, updated_at=now
        )
        self.updated_at = now

    def apply_review_progress(self, phase: ReviewProgressPhase, review_round: int) -> None:
        if self.status != "running":
            return
        now = datetime.now(UTC)
        self.review_round = review_round
        if phase == "revision_started":
            # The planner re-runs to address reviewer findings; facts are reused.
            for step in _REVISION_RESET_STEPS:
                self.steps[step] = ItineraryRunStepStatus(
                    step=step, status="pending", round=review_round, updated_at=now
                )
            self.current_step = "draft_itinerary"
        else:
            # Keep review_draft running on review_finished until DB persistence finishes
            # in mark_completed so the UI never displays all 5 steps completed while waiting.
            self.current_step = "review_draft"
            self.steps["review_draft"] = ItineraryRunStepStatus(
                step="review_draft",
                status="running",
                round=review_round,
                updated_at=now,
            )
        self.updated_at = now

    def is_active(self) -> bool:
        return self.status == "running" and not (self.task is not None and self.task.done())

    def mark_completed(self, result: ItineraryResponse) -> None:
        now = datetime.now(UTC)
        if self.review_round > 0 or self.steps["review_draft"].status == "running":
            self.steps["review_draft"] = ItineraryRunStepStatus(
                step="review_draft",
                status="completed",
                round=self.review_round or self.round,
                updated_at=now,
            )
        self.status = "completed"
        self.result = result
        self.error_detail = None
        self.updated_at = now

    def mark_failed(self, detail: str) -> None:
        now = datetime.now(UTC)
        self.status = "failed"
        self.result = None
        self.error_detail = detail
        if self.current_step is not None:
            self.steps[self.current_step] = ItineraryRunStepStatus(
                step=self.current_step, status="failed", round=self.round, updated_at=now
            )
        self.updated_at = now

    def mark_cancelled(self) -> None:
        now = datetime.now(UTC)
        self.status = "cancelled"
        self.result = None
        self.updated_at = now

    def to_response(self) -> ItineraryRunStatusResponse:
        return ItineraryRunStatusResponse(
            run_id=self.run_id,
            trip_id=self.trip_id,
            destination_id=self.destination_id,
            status=self.status,
            current_step=self.current_step,
            round=self.round,
            review_round=self.review_round,
            steps=tuple(self.steps[step] for step in _RUN_STEP_ORDER),
            result=self.result,
            error_detail=self.error_detail,
            updated_at=self.updated_at,
        )


class ItineraryRunStore:
    def __init__(self) -> None:
        self._runs: dict[uuid.UUID, _ItineraryRunRecord] = {}

    def ensure_can_start(self, user_id: str, trip_id: uuid.UUID) -> None:
        active = [run for run in self._runs.values() if run.is_active()]
        if any(run.user_id == user_id and run.trip_id == trip_id for run in active):
            raise HTTPException(http_status.HTTP_409_CONFLICT, RUN_IN_PROGRESS_DETAIL)
        if (
            sum(run.user_id == user_id for run in active) >= _MAX_ACTIVE_RUNS_PER_USER
            or len(active) >= _MAX_ACTIVE_RUNS_TOTAL
        ):
            raise HTTPException(
                http_status.HTTP_503_SERVICE_UNAVAILABLE,
                "Itinerary planning capacity is temporarily unavailable",
            )

    def register(self, record: _ItineraryRunRecord) -> None:
        # Re-check with no await before the insert so concurrent starts cannot both pass.
        self.ensure_can_start(record.user_id, record.trip_id)
        self._evict_finished_if_needed()
        self._runs[record.run_id] = record

    def get_owned(self, user_id: str, trip_id: uuid.UUID, run_id: uuid.UUID) -> _ItineraryRunRecord:
        record = self._runs.get(run_id)
        if record is None or record.user_id != user_id or record.trip_id != trip_id:
            raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Itinerary run not found")
        return record

    def _evict_finished_if_needed(self) -> None:
        finished = [run_id for run_id, rec in self._runs.items() if rec.status != "running"]
        if len(finished) > _MAX_COMPLETED_RUNS:
            for run_id in finished[: len(finished) - _MAX_COMPLETED_RUNS]:
                self._runs.pop(run_id, None)


_DEFAULT_RUN_STORE = ItineraryRunStore()


def _daily_weather_for_planning(planning: PlanningResult) -> dict[date, DayWeatherDTO]:
    if planning.daily_weather:
        return dict(planning.daily_weather)
    return {day.date: day.weather for day in planning.itinerary.days if day.weather is not None}


def _planning_profile(profile: TripProfile, context: PlannerMemoryContext | None) -> TripProfile:
    return profile.model_copy(
        update={
            "lodging": profile.planning_lodging(),
            "pace": context.effective_pace if context and context.effective_pace else profile.pace,
        }
    )


def _build_stored_state(
    trip_state: TripState, planning: PlanningResult, run_id: uuid.UUID
) -> TripState:
    profile = trip_state.profile
    assert profile is not None
    context = planning.memory_context
    if context:
        # Trip-only values expire with the session.
        overrides: dict[str, Any] = {"session_constraint_count": 0}
        if context.pace_source == "session":
            overrides.update(
                pace_source="unset",
                effective_pace=None,
                max_activity_minutes_per_day=None,
                max_walking_distance_m_per_day=None,
            )
        context = context.model_copy(update=overrides)
    return trip_state.model_copy(
        update={
            "itinerary": {
                "planning_profile": _planning_profile(profile, context).model_dump(mode="json"),
                "memory_context": context.model_dump(mode="json") if context else None,
                "run_id": str(run_id),
                "planner_rounds": planning.planner_rounds,
                "weather_status": {
                    day.isoformat(): status for day, status in planning.weather_status.items()
                },
                "itinerary": planning.itinerary.model_dump(mode="json"),
                "validation": planning.validation.model_dump(mode="json"),
            },
            "itinerary_confirmation": "draft",
            "review_round": 0,
            "review_reports": [],
        }
    )


def _build_itinerary_response(
    *,
    trip_id: uuid.UUID,
    run_id: uuid.UUID,
    version: int,
    plan_status: Literal["draft", "planned"],
    planning: PlanningResult,
    profile: TripProfile | None,
    review: PlanningReviewResult | None = None,
) -> ItineraryResponse:
    latest_review = review.review_results[-1] if review and review.review_results else None
    return ItineraryResponse(
        trip_id=trip_id,
        run_id=run_id,
        destination_id=planning.itinerary.destination_id,
        version=version,
        status=plan_status,
        validation_status=planning.validation.status,
        planner_rounds=planning.planner_rounds,
        weather_status=planning.weather_status,
        daily_weather=_daily_weather_for_planning(planning),
        itinerary=planning.itinerary,
        validation=planning.validation,
        review_round=review.review_rounds_completed if review else 0,
        review_complete=bool(
            latest_review
            and not latest_review.missing_reviewers
            and set(REVIEWER_NAMES).issubset(report.reviewer for report in latest_review.reports)
        ),
        requires_user_attention=(review.requires_user_attention if review else True)
        or bool(
            planning.memory_context
            and (
                planning.memory_context.requires_preference_confirmation
                or planning.memory_context.has_unverified_constraints
            )
        ),
        has_high_findings=review.unresolved_high_findings if review else False,
        planning_profile=_planning_profile(profile, planning.memory_context) if profile else None,
        memory_context=planning.memory_context,
    )


@dataclass(frozen=True)
class _PreparedReplanContext:
    profile: TripProfile
    previous_draft: PlannerDraft
    full_preserved_days: dict[int, DayPlanDTO]
    sanitized_preserved_days: dict[int, DayPlanDTO]
    full_locked_slots: dict[str, SlotDTO]
    sanitized_locked_slots: dict[int, tuple[SlotDTO, ...]]
    target_days: tuple[int, ...]
    must_include_poi_ids: tuple[str, ...]
    must_exclude_poi_ids: tuple[str, ...]
    replan_feedback: list[str]


@runtime_checkable
class _PreferenceSession(Protocol):
    async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> Any: ...
    async def scalars(self, statement: Any, *args: Any, **kwargs: Any) -> Any: ...


def _bound_trip_only_planning(operation):
    """Bound the complete sync workflow, including reviewer calls, by the RAM deadline."""

    @wraps(operation)
    async def invoke(self, user_id, trip_id, body):
        if not body.session_constraint_ids:
            return await operation(self, user_id, trip_id, body)
        if self._session_jti is None:
            raise HTTPException(401, "Authenticated session is required")
        deadline = self._constraint_store.session_deadline(
            user_id, self._session_jti, trip_id, body.session_constraint_ids
        )
        try:
            async with asyncio.timeout((deadline - datetime.now(UTC)).total_seconds()):
                return await operation(self, user_id, trip_id, body)
        except TimeoutError:
            raise HTTPException(409, "Trip-only constraints expired; apply them again") from None

    return invoke


def _bound_trip_only_background(operation):
    @wraps(operation)
    async def invoke(self, **kwargs):
        snapshot = kwargs.get("user_preferences")
        deadline = snapshot.session_expires_at if snapshot else None
        if deadline is None:
            return await operation(self, **kwargs)
        try:
            async with asyncio.timeout((deadline - datetime.now(UTC)).total_seconds()):
                await operation(self, **kwargs)
            if kwargs["record"].status != "completed":
                self._check_session_constraints(snapshot)
        except (TimeoutError, HTTPException):
            kwargs["record"].mark_failed(
                "Trip-only constraints expired or were removed; apply them again"
            )

    return invoke


class TripPlanningService:
    def __init__(
        self,
        db: AsyncSession,
        trip_service: TripService | None = None,
        run_store: ItineraryRunStore | None = None,
        memory_reader: MemoryReader | None = None,
        session_jti: str | None = None,
        constraint_store: MemoryProposalStore | None = None,
    ) -> None:
        self.db = db
        self._has_custom_trip_service = trip_service is not None
        self._trips = trip_service or TripService(db)
        self._run_store = run_store or _DEFAULT_RUN_STORE
        self._session_jti = session_jti
        self._constraint_store = constraint_store or PENDING_MEMORY_PROPOSALS
        self._memory_reader = memory_reader or (
            MemoryReader(db) if isinstance(db, _PreferenceSession) else None
        )

    async def get_planning_memories(
        self, user_id: str, trip_id: uuid.UUID
    ) -> TripPlanningMemoriesResponse:
        trip = TripResponse.model_validate(await self._trips.get_trip(user_id, trip_id))
        if not trip.destination_id or not trip.profile:
            raise HTTPException(409, "Trip has no destination or profile for planning memories")
        try:
            profile = TripProfile.model_validate(trip.profile)
        except ValidationError:
            raise HTTPException(409, "Trip profile is incompatible") from None
        if profile.destination_id != trip.destination_id:
            raise HTTPException(409, "Trip destination mismatch")

        context = AuthenticatedRunContext(
            user_id=user_id, trip_id=trip_id, destination_id=trip.destination_id
        )
        snapshot = await self._read_user_preferences(context)
        if snapshot is None:
            raise HTTPException(503, "Planning memories are unavailable")
        policy = PlannerMemoryPolicy(profile, snapshot)
        items = snapshot.active_memories
        poi_names: dict[str, str] = {}
        if any(item.kind == "visited_poi" for item in items):
            try:
                pois = DestinationRegistry().list_pois(trip.destination_id)
            except (OSError, ValueError):
                pois = []
            poi_names = {str(poi["poi_id"]): str(poi["name_vi"]) for poi in pois}
        candidates = tuple(
            PlanningMemoryCandidate(
                memory_id=item.memory_id,
                kind=item.kind,
                scope=item.scope,
                destination_id=item.destination_id,
                sensitivity=item.sensitivity,
                label=_planning_memory_label(item, poi_names),
                status=policy.preview_status(item),
            )
            for item in items
        )
        by_revision = {
            (item.memory_id, item.updated_at): PlanningMemoryItem.model_validate(
                candidate.model_dump(exclude={"status"})
            )
            for item, candidate in zip(items, candidates, strict=True)
            if item.updated_at is not None
        }

        def resolve(
            references: tuple[PlanningMemoryReference, ...],
        ) -> tuple[PlanningMemoryItem, ...]:
            return tuple(
                match
                for ref in references
                if (match := by_revision.get((ref.memory_id, ref.updated_at))) is not None
            )

        saved = trip.memory_context
        applied = resolve(saved.applied_memories) if saved else ()
        return TripPlanningMemoriesResponse(
            trip_id=trip_id,
            destination_id=trip.destination_id,
            trip_version=trip.version,
            trip_pace=profile.pace,
            candidates=candidates,
            applied=applied,
            overridden=resolve(saved.overridden_memories) if saved else (),
            unavailable_applied_count=max(0, saved.applied_memory_count - len(applied))
            if saved
            else 0,
        )

    async def _validate_plan_preconditions(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        expected_version: int,
        *,
        allow_completed_slots: bool = False,
    ) -> tuple[str, TripState, int]:
        trip = await self._trips.get_trip(user_id, trip_id)
        version = trip.version
        destination_id = trip.destination_id
        raw_state = dict(trip.state_json or {})
        if version != expected_version:
            await self.db.rollback()
            raise HTTPException(http_status.HTTP_409_CONFLICT, "Trip version conflict")
        try:
            trip_state = TripState.model_validate(raw_state)
        except ValidationError:
            await self.db.rollback()
            raise HTTPException(
                http_status.HTTP_409_CONFLICT, "Trip state is incompatible"
            ) from None
        if (
            trip_state.profile is None
            or trip_state.profile.route != "plan"
            or destination_id is None
        ):
            await self.db.rollback()
            raise HTTPException(
                http_status.HTTP_409_CONFLICT, "Trip profile is not ready for planning"
            )
        if trip_state.pending_decision is not None or (
            trip_state.completed_slot_ids and not allow_completed_slots
        ):
            await self.db.rollback()
            raise HTTPException(409, "Trip has completed slots or a pending decision")
        if trip_state.profile.destination_id != destination_id:
            await self.db.rollback()
            raise HTTPException(409, "Trip destination mismatch")
        try:
            profile, _ = profile_from_client(trip_state.profile)
        except ValueError:
            await self.db.rollback()
            raise HTTPException(422, "Invalid accommodation or selected POI") from None
        trip_state = trip_state.model_copy(update={"profile": profile})
        await self.db.rollback()  # No transaction stays open across model/tool calls.
        return destination_id, trip_state, version

    async def _read_user_preferences(
        self,
        context: AuthenticatedRunContext,
        *,
        session_constraint_ids: tuple[uuid.UUID, ...] = (),
        profile: TripProfile | None = None,
        excluded_memory_ids: tuple[uuid.UUID, ...] = (),
        session_jti: str | None = None,
    ) -> UserPreferenceSnapshot | None:
        snapshot: UserPreferenceSnapshot | None = None
        try:
            if self._memory_reader is not None:
                snapshot = await self._memory_reader.read_user_preferences(context)
        finally:
            if self._memory_reader is not None:
                await self.db.rollback()  # End memory reads before awaiting model/tool calls.
        if excluded_memory_ids:
            excluded = set(excluded_memory_ids)
            if snapshot is None or not excluded <= {
                item.memory_id for item in snapshot.active_memories
            }:
                raise HTTPException(409, "Planning memories changed; refresh the selection")
            snapshot = exclude_saved_memories(snapshot, excluded, context.destination_id)
        if session_constraint_ids:
            effective_jti = session_jti if session_jti is not None else self._session_jti
            if effective_jti is None:
                raise HTTPException(401, "Authenticated session is required")
            if context.trip_id is None or profile is None:
                raise HTTPException(409, "Trip profile is not ready")
            snapshot = self._constraint_store.resolve_constraints(
                context.user_id,
                effective_jti,
                context.trip_id,
                profile,
                session_constraint_ids,
                snapshot or UserPreferenceSnapshot(),
            )
        return snapshot

    @staticmethod
    def _check_session_constraints(snapshot: UserPreferenceSnapshot | None) -> None:
        if (
            snapshot
            and snapshot.trip_only_constraints
            and (
                not snapshot.session_is_active()
                or snapshot.session_expires_at is None
                or snapshot.session_expires_at <= datetime.now(UTC)
            )
        ):
            raise HTTPException(
                409, "Trip-only constraints expired or were removed; apply them again"
            )

    @staticmethod
    def _strip_day_notes(day: DayPlanDTO) -> DayPlanDTO:
        return day.model_copy(
            update={"slots": tuple(slot.model_copy(update={"note": None}) for slot in day.slots)}
        )

    @staticmethod
    def _restore_preserved_state(
        planning: PlanningResult,
        *,
        full_preserved_days: dict[int, DayPlanDTO],
        full_locked_slots: dict[str, SlotDTO],
    ) -> PlanningResult:
        if not full_preserved_days and not full_locked_slots:
            return planning
        by_day: dict[int, DayPlanDTO] = {day.day_number: day for day in planning.itinerary.days}
        for day_num, preserved_day in full_preserved_days.items():
            by_day[day_num] = preserved_day
        for day_num, day in list(by_day.items()):
            if day_num in full_preserved_days:
                continue
            by_day[day_num] = day.model_copy(
                update={
                    "slots": tuple(full_locked_slots.get(slot.slot_id, slot) for slot in day.slots)
                }
            )
        restored_itinerary = planning.itinerary.model_copy(
            update={"days": tuple(by_day[number] for number in sorted(by_day))}
        )
        return planning.model_copy(update={"itinerary": restored_itinerary})

    @staticmethod
    def _protected_slot_ids(state: TripState, saved: ItineraryDTO) -> set[str]:
        """Protect both completed slots and slots backed by confirmed bookings (UC-04/D-29)."""
        protected = set(state.completed_slot_ids)
        confirmed = [booking for booking in state.bookings if booking.get("status") == "confirmed"]
        if not confirmed:
            return protected
        all_slots = [slot for day in saved.days for slot in day.slots]
        catalog = {
            poi["poi_id"]: poi for poi in DestinationRegistry().list_pois(saved.destination_id)
        }
        for booking in confirmed:
            slot_id = booking.get("slot_id")
            poi_id = booking.get("poi_id")
            if isinstance(slot_id, str):
                protected.add(slot_id)
            if isinstance(poi_id, str):
                protected.update(slot.slot_id for slot in all_slots if slot.poi_id == poi_id)
            if not slot_id and not poi_id:
                protected.update(
                    slot.slot_id
                    for slot in all_slots
                    if slot.slot_role in LODGING_ROLES
                    or catalog.get(slot.poi_id, {}).get("category") == "accommodation"
                )
        return protected

    async def _prepare_replan_context(
        self,
        destination_id: str,
        trip_state: TripState,
        body: ReplanItineraryRequest,
        *,
        lock_confirmed_bookings: bool = False,
    ) -> _PreparedReplanContext:
        assert trip_state.profile is not None
        try:
            saved = ItineraryDTO.model_validate((trip_state.itinerary or {})["itinerary"])
            if saved.destination_id != destination_id:
                raise ValueError("Destination mismatch")
        except (KeyError, ValueError):
            raise HTTPException(409, "Trip has no compatible itinerary") from None

        profile_days = (
            (trip_state.profile.end_date - trip_state.profile.start_date).days + 1
            if trip_state.profile.start_date is not None and trip_state.profile.end_date is not None
            else len(saved.days)
        )
        max_days = max(profile_days, len(saved.days))
        for day_num in body.target_days:
            if day_num < 1 or day_num > max_days:
                raise HTTPException(
                    http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                    f"target_days value {day_num} is outside trip duration (1..{max_days})",
                )

        get_poi = GetPoiTool(DestinationRegistry())
        for poi_id in (*body.must_include_poi_ids, *body.must_exclude_poi_ids):
            try:
                await get_poi(destination_id, poi_id)
            except ToolError:
                raise HTTPException(
                    http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                    f"POI '{poi_id}' does not belong to destination '{destination_id}'",
                ) from None

        full_preserved_days: dict[int, DayPlanDTO] = {}
        sanitized_preserved_days: dict[int, DayPlanDTO] = {}
        full_locked_slots: dict[str, SlotDTO] = {}
        sanitized_locked_slots: dict[int, tuple[SlotDTO, ...]] = {}
        target_days: tuple[int, ...] = ()

        completed_set = (
            self._protected_slot_ids(trip_state, saved)
            if lock_confirmed_bookings
            else set(trip_state.completed_slot_ids)
        )
        if body.target_days:
            target_days = tuple(sorted(body.target_days))
            target_day_set = set(target_days)
            for day in saved.days:
                if day.day_number not in target_day_set:
                    full_preserved_days[day.day_number] = day
                    sanitized_preserved_days[day.day_number] = self._strip_day_notes(day)
        for day in saved.days:
            day_locked: list[SlotDTO] = []
            for slot in day.slots:
                if slot.slot_id in completed_set:
                    if slot.poi_id in body.must_exclude_poi_ids and (
                        not target_days or day.day_number in target_days
                    ):
                        raise HTTPException(
                            http_status.HTTP_409_CONFLICT,
                            "Cannot exclude a completed slot POI",
                        )
                    full_locked_slots[slot.slot_id] = slot
                    day_locked.append(slot.model_copy(update={"note": None}))
            if day_locked:
                sanitized_locked_slots[day.day_number] = tuple(day_locked)

        previous_draft = PlannerDraft(
            days=[
                PlannerDraftDay(
                    day_number=day.day_number,
                    stops=[
                        PlannerDraftStop(
                            poi_id=slot.poi_id,
                            role=slot.slot_role,
                            start_time=slot.start_time,
                            end_time=slot.end_time,
                        )
                        for slot in day.slots
                    ],
                )
                for day in saved.days
            ]
        )
        registry = DestinationRegistry()
        catalog = {item["poi_id"]: item for item in registry.list_pois(destination_id)}
        profile = trip_state.profile
        old_lodging = profile.lodging
        existing_hotels = {
            slot.poi_id
            for day in saved.days
            for slot in day.slots
            if catalog.get(slot.poi_id, {}).get("category") == "accommodation"
        }
        existing_id = old_lodging.accommodation_poi_id if old_lodging else None
        if existing_id is None and len(existing_hotels) == 1:
            existing_id = next(iter(existing_hotels))
        accommodation_id = body.accommodation_poi_id or existing_id
        mode = body.lodging_mode or (
            "selected" if accommodation_id else old_lodging.mode if old_lodging else "auto"
        )
        if body.accommodation_poi_id:
            hotel = catalog.get(body.accommodation_poi_id)
            if hotel is None or hotel.get("category") != "accommodation":
                raise HTTPException(422, "Accommodation must belong to the destination catalog")
            mode = "selected"
        if mode == "none":
            accommodation_id = None
        elif accommodation_id:
            mode = "selected"
        anchored_hotels = {
            slot.poi_id
            for day in saved.days
            for slot in day.slots
            if (day.day_number in full_preserved_days or slot.slot_id in completed_set)
            and catalog.get(slot.poi_id, {}).get("category") == "accommodation"
        }
        if anchored_hotels and (mode == "none" or anchored_hotels != {accommodation_id}):
            raise HTTPException(
                409, "Cannot change accommodation anchored by completed slots or preserved days"
            )
        if accommodation_id in body.must_exclude_poi_ids:
            raise HTTPException(409, "Cannot exclude the locked accommodation")
        lodging = LodgingPreference(
            mode=mode,
            accommodation_poi_id=accommodation_id,
            drop_off_or_checkin_before_sightseeing=(
                body.drop_off_or_checkin_before_sightseeing
                if body.drop_off_or_checkin_before_sightseeing is not None
                else old_lodging.drop_off_or_checkin_before_sightseeing
                if old_lodging
                else True
            ),
        )
        profile = profile.model_copy(update={"lodging": lodging})
        return _PreparedReplanContext(
            profile=profile,
            previous_draft=previous_draft,
            full_preserved_days=full_preserved_days,
            sanitized_preserved_days=sanitized_preserved_days,
            full_locked_slots=full_locked_slots,
            sanitized_locked_slots=sanitized_locked_slots,
            target_days=target_days,
            must_include_poi_ids=tuple(body.must_include_poi_ids),
            must_exclude_poi_ids=tuple(body.must_exclude_poi_ids),
            replan_feedback=sanitize_replan_feedback(body.preferences, body.instruction),
        )

    @staticmethod
    def _build_review_summary(review: PlanningReviewResult | None) -> CandidateReviewSummary:
        latest_review = review.review_results[-1] if review and review.review_results else None
        reports = tuple(latest_review.reports) if latest_review else ()
        missing = tuple(latest_review.missing_reviewers) if latest_review else tuple(REVIEWER_NAMES)
        review_complete = bool(
            latest_review
            and not latest_review.missing_reviewers
            and set(REVIEWER_NAMES).issubset(report.reviewer for report in latest_review.reports)
        )
        return CandidateReviewSummary(
            review_round=review.review_rounds_completed if review else 0,
            review_complete=review_complete,
            requires_user_attention=review.requires_user_attention if review else True,
            has_high_findings=review.unresolved_high_findings if review else False,
            reports=reports,
            missing_reviewers=missing,
        )

    @staticmethod
    def _collect_candidate_dependencies(
        *,
        profile: TripProfile,
        destination_id: str,
        user_preferences: UserPreferenceSnapshot | None,
        target_trip_id: uuid.UUID | None,
        session_constraint_ids: tuple[uuid.UUID, ...],
    ) -> tuple[CandidateDependency, ...]:
        """Extract opaque server-only dependency refs; never includes raw memory values or JWT."""
        if user_preferences is None:
            return ()
        policy = PlannerMemoryPolicy(profile, user_preferences)
        session_ids = set(session_constraint_ids)
        deps: list[CandidateDependency] = []
        seen_mem: set[uuid.UUID] = set()
        for item in policy.dependency_items():
            if item.memory_id in session_ids:
                continue
            if item.memory_id in seen_mem or item.updated_at is None:
                continue
            seen_mem.add(item.memory_id)
            deps.append(
                CandidateDependency(
                    kind="memory",
                    ref_id=item.memory_id,
                    revision=item.updated_at.isoformat(),
                    expires_at=None,
                    destination_id=item.destination_id,
                )
            )
        if session_constraint_ids and target_trip_id is not None:
            digest = trip_profile_digest(profile)
            for constraint_id in dict.fromkeys(session_constraint_ids):
                deps.append(
                    CandidateDependency(
                        kind="trip_only_constraint",
                        ref_id=constraint_id,
                        binding_digest=digest,
                        expires_at=user_preferences.session_expires_at,
                        trip_id=target_trip_id,
                        destination_id=destination_id,
                    )
                )
        return tuple(deps)

    async def prepare_candidate(
        self,
        user: AuthenticatedUser,
        body: PrepareItineraryRequest,
        *,
        session_id: uuid.UUID,
    ) -> CandidatePreparationResult:
        """Compute a validated & reviewed itinerary candidate without writing trip_states or bookings."""
        if body.operation == "create":
            return await self._prepare_create_candidate(user, body, session_id=session_id)
        return await self._prepare_update_candidate(user, body, session_id=session_id)

    async def _prepare_create_candidate(
        self,
        user: AuthenticatedUser,
        body: PrepareItineraryRequest,
        *,
        session_id: uuid.UUID,
    ) -> CandidatePreparationResult:
        # Never create a stub trip to bind trip-only constraints; require consent/clarification.
        if body.session_constraint_ids or body.has_unresolved_sensitive_input:
            return CandidatePreparationResult(
                status="needs_clarification",
                reason="sensitive_input_requires_consent",
                message=(
                    "Thông tin nhạy cảm hoặc lưu ý tạm cho chuyến đi cần được xác nhận đồng thuận "
                    "trước khi tạo bản xem trước lịch trình mới."
                ),
            )
        assert body.profile is not None
        raw_dest = body.profile.destination_id
        if raw_dest is None:
            return CandidatePreparationResult(
                status="needs_clarification",
                reason="profile_incomplete",
                message="Cần chọn một điểm đến được hỗ trợ trước khi lập bản xem trước lịch trình.",
            )
        try:
            DestinationRegistry().get(raw_dest)
        except ValueError:
            return CandidatePreparationResult(
                status="needs_clarification",
                reason="unsupported_destination",
                message="Điểm đến chưa được hỗ trợ trong danh mục hiện hành.",
            )
        try:
            profile, _ = profile_from_client(body.profile)
        except ValueError:
            return CandidatePreparationResult(
                status="needs_clarification",
                reason="profile_incomplete",
                message="Hồ sơ chuyến đi có địa điểm ưu tiên hoặc chỗ ở chưa hợp lệ.",
            )
        if profile.route != "plan" or profile.destination_id is None:
            return CandidatePreparationResult(
                status="needs_clarification",
                reason="profile_incomplete",
                message="Hồ sơ chuyến đi chưa đủ thông tin bắt buộc để lập lịch trình.",
            )

        destination_id = profile.destination_id
        candidate_id = uuid.uuid4()
        # Keep context.trip_id=None for create previews so trace never references an unpersisted FK.
        context = AuthenticatedRunContext(
            user_id=user.user_id,
            agent_session_id=session_id,
            trip_id=None,
            destination_id=destination_id,
            actor="planner",
        )
        user_preferences = await self._read_user_preferences(
            context,
            profile=profile,
            excluded_memory_ids=body.excluded_memory_ids,
            session_jti=user.jti,
        )
        planning, review, events = await self._run_candidate_pipeline(
            context=context,
            local_itinerary_trip_id=candidate_id,
            profile=profile,
            user_preferences=user_preferences,
            feedback=sanitize_replan_feedback(body.preferences, body.instruction),
            must_include_poi_ids=body.must_include_poi_ids,
            must_exclude_poi_ids=body.must_exclude_poi_ids,
        )
        await self._persist_trace(events, user.user_id)
        if not planning.validation.is_valid or planning.validation.status == "invalid":
            return CandidatePreparationResult(
                status="needs_clarification",
                reason="invalid_candidate",
                message=(
                    "Bản xem trước lịch trình chưa đạt điều kiện hợp lệ. "
                    "Hãy điều chỉnh lại yêu cầu hoặc khung thời gian để lập lại."
                ),
            )

        diff = compute_itinerary_diff(None, planning.itinerary, planning.validation)
        if not diff.has_changes:
            return CandidatePreparationResult(
                status="no_change",
                reason="no_change",
                message="Không có điểm dừng nào được tạo trong bản xem trước lịch trình.",
            )
        dependencies = self._collect_candidate_dependencies(
            profile=profile,
            destination_id=destination_id,
            user_preferences=user_preferences,
            target_trip_id=None,
            session_constraint_ids=(),
        )
        candidate = ItineraryCandidate(
            candidate_id=candidate_id,
            run_id=context.run_id,
            session_id=session_id,
            destination_id=destination_id,
            operation="create",
            title=body.title,
            profile=_planning_profile(profile, planning.memory_context),
            itinerary=planning.itinerary,
            diff=diff,
            validation=planning.validation,
            review=self._build_review_summary(review),
            planner_rounds=planning.planner_rounds,
            weather_status=dict(planning.weather_status),
            daily_weather=_daily_weather_for_planning(planning),
            memory_context=planning.memory_context,
            target_trip_id=None,
            base_version=None,
            dependencies=dependencies,
        )
        return CandidatePreparationResult(status="ready", candidate=candidate)

    async def _prepare_update_candidate(
        self,
        user: AuthenticatedUser,
        body: PrepareItineraryRequest,
        *,
        session_id: uuid.UUID,
    ) -> CandidatePreparationResult:
        assert body.target_trip_id is not None and body.base_version is not None
        trip = await self._trips.get_trip(user.user_id, body.target_trip_id)
        if trip.version != body.base_version:
            await self.db.rollback()
            raise HTTPException(http_status.HTTP_409_CONFLICT, "Trip version conflict")
        destination_id = trip.destination_id
        try:
            trip_state = TripState.model_validate(dict(trip.state_json or {}))
        except ValidationError:
            await self.db.rollback()
            raise HTTPException(
                http_status.HTTP_409_CONFLICT, "Trip state is incompatible"
            ) from None
        if trip_state.pending_decision is not None:
            await self.db.rollback()
            raise HTTPException(
                http_status.HTTP_409_CONFLICT,
                "Trip has a pending incident decision; resolve it before editing the itinerary",
            )
        if (
            trip_state.profile is None
            or trip_state.profile.route != "plan"
            or destination_id is None
            or trip_state.profile.destination_id != destination_id
        ):
            await self.db.rollback()
            raise HTTPException(
                http_status.HTTP_409_CONFLICT, "Trip profile is not ready for planning"
            )
        try:
            saved_itinerary = ItineraryDTO.model_validate((trip_state.itinerary or {})["itinerary"])
            if saved_itinerary.destination_id != destination_id:
                raise ValueError("Destination mismatch")
        except (KeyError, ValueError):
            await self.db.rollback()
            raise HTTPException(
                http_status.HTTP_409_CONFLICT, "Trip has no compatible itinerary"
            ) from None

        saved_days = (
            (trip_state.profile.end_date - trip_state.profile.start_date).days + 1
            if trip_state.profile.start_date is not None and trip_state.profile.end_date is not None
            else len(saved_itinerary.days)
        )
        duration_changed = (
            body.requested_duration_days is not None and body.requested_duration_days != saved_days
        ) or (
            body.profile is not None
            and (body.profile.start_date, body.profile.end_date)
            != (trip_state.profile.start_date, trip_state.profile.end_date)
        )
        if duration_changed:
            await self.db.rollback()
            return CandidatePreparationResult(
                status="needs_clarification",
                reason="unsupported_duration_change",
                message=(
                    "Chỉnh sửa ngày hoặc thời lượng chuyến đi hiện chưa được hỗ trợ trong bản xem "
                    "trước sửa lịch trình; hãy chỉnh sửa trong khung ngày hiện tại hoặc tạo chuyến mới."
                ),
            )
        if body.has_unresolved_sensitive_input:
            await self.db.rollback()
            return CandidatePreparationResult(
                status="needs_clarification",
                reason="sensitive_input_requires_consent",
                message=(
                    "Thông tin nhạy cảm cần được xác nhận dùng cho chuyến hoặc lưu có đồng thuận "
                    "trước khi lập bản xem trước sửa lịch trình."
                ),
            )
        await self.db.rollback()

        if body.target_days:
            max_days = max(saved_days, len(saved_itinerary.days))
            if any(day < 1 or day > max_days for day in body.target_days):
                return CandidatePreparationResult(
                    status="needs_clarification",
                    reason="invalid_target_days",
                    message=f"Ngày cần sửa phải nằm trong phạm vi chuyến đi (từ ngày 1 đến ngày {max_days}).",
                )

        replan_request = ReplanItineraryRequest(
            expected_version=body.base_version,
            session_constraint_ids=body.session_constraint_ids,
            instruction=body.instruction or "Adjust itinerary within selected constraints",
            preferences=body.preferences,
            target_days=body.target_days,
            must_include_poi_ids=body.must_include_poi_ids,
            must_exclude_poi_ids=body.must_exclude_poi_ids,
            lodging_mode=body.lodging_mode,
            accommodation_poi_id=body.accommodation_poi_id,
            drop_off_or_checkin_before_sightseeing=body.drop_off_or_checkin_before_sightseeing,
        )
        try:
            replan_ctx = await self._prepare_replan_context(
                destination_id,
                trip_state,
                replan_request,
                lock_confirmed_bookings=True,
            )
        except HTTPException as exc:
            if exc.status_code == http_status.HTTP_409_CONFLICT:
                return CandidatePreparationResult(
                    status="needs_clarification",
                    reason="completed_or_booked_slot_conflict",
                    message=(
                        "Không thể bỏ hoặc thay đổi điểm dừng đã hoàn thành hoặc có đặt chỗ đã xác nhận."
                    ),
                )
            raise

        context = AuthenticatedRunContext(
            user_id=user.user_id,
            agent_session_id=session_id,
            trip_id=body.target_trip_id,
            destination_id=destination_id,
            actor="planner",
        )
        user_preferences = await self._read_user_preferences(
            context,
            session_constraint_ids=body.session_constraint_ids,
            profile=replan_ctx.profile,
            excluded_memory_ids=body.excluded_memory_ids,
            session_jti=user.jti,
        )
        planning, review, events = await self._run_candidate_pipeline(
            context=context,
            local_itinerary_trip_id=body.target_trip_id,
            profile=replan_ctx.profile,
            user_preferences=user_preferences,
            feedback=replan_ctx.replan_feedback,
            previous_draft=replan_ctx.previous_draft,
            target_days=replan_ctx.target_days,
            must_include_poi_ids=replan_ctx.must_include_poi_ids,
            must_exclude_poi_ids=replan_ctx.must_exclude_poi_ids,
            sanitized_preserved_days=replan_ctx.sanitized_preserved_days,
            sanitized_locked_slots=replan_ctx.sanitized_locked_slots,
            full_preserved_days=replan_ctx.full_preserved_days,
            full_locked_slots=replan_ctx.full_locked_slots,
        )
        self._check_session_constraints(user_preferences)
        await self._persist_trace(events, user.user_id)

        if not planning.validation.is_valid or planning.validation.status == "invalid":
            return CandidatePreparationResult(
                status="needs_clarification",
                reason="invalid_candidate",
                message=(
                    "Bản xem trước chỉnh sửa chưa vượt qua kiểm tra hợp lệ. "
                    "Hãy điều chỉnh lại yêu cầu sửa lịch trình."
                ),
            )
        diff = compute_itinerary_diff(saved_itinerary, planning.itinerary, planning.validation)
        if not diff.has_changes:
            return CandidatePreparationResult(
                status="no_change",
                reason="no_change",
                message="Yêu cầu hiện tại không tạo ra thay đổi nào so với lịch trình đã lưu.",
            )
        dependencies = self._collect_candidate_dependencies(
            profile=replan_ctx.profile,
            destination_id=destination_id,
            user_preferences=user_preferences,
            target_trip_id=body.target_trip_id,
            session_constraint_ids=body.session_constraint_ids,
        )
        candidate = ItineraryCandidate(
            candidate_id=uuid.uuid4(),
            run_id=context.run_id,
            session_id=session_id,
            destination_id=destination_id,
            operation="update",
            title=body.title or trip.title,
            profile=_planning_profile(replan_ctx.profile, planning.memory_context),
            itinerary=planning.itinerary,
            diff=diff,
            validation=planning.validation,
            review=self._build_review_summary(review),
            planner_rounds=planning.planner_rounds,
            weather_status=dict(planning.weather_status),
            daily_weather=_daily_weather_for_planning(planning),
            memory_context=planning.memory_context,
            target_trip_id=body.target_trip_id,
            base_version=body.base_version,
            dependencies=dependencies,
        )
        return CandidatePreparationResult(status="ready", candidate=candidate)

    async def _run_candidate_pipeline(
        self,
        *,
        context: AuthenticatedRunContext,
        local_itinerary_trip_id: uuid.UUID,
        profile: TripProfile,
        user_preferences: UserPreferenceSnapshot | None,
        feedback: list[str],
        previous_draft: PlannerDraft | None = None,
        target_days: tuple[int, ...] = (),
        must_include_poi_ids: tuple[str, ...] = (),
        must_exclude_poi_ids: tuple[str, ...] = (),
        sanitized_preserved_days: dict[int, DayPlanDTO] | None = None,
        sanitized_locked_slots: dict[int, tuple[SlotDTO, ...]] | None = None,
        full_preserved_days: dict[int, DayPlanDTO] | None = None,
        full_locked_slots: dict[str, SlotDTO] | None = None,
    ) -> tuple[PlanningResult, PlanningReviewResult, list[TraceEvent]]:
        """Shared planner + 3-reviewer execution path with zero trip_states or booking writes."""
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        try:
            runtime = create_agent_runtime(
                context=context, session=self.db, trace_sink=buffer, purpose="planning"
            )
        except ValueError:
            raise HTTPException(
                http_status.HTTP_503_SERVICE_UNAVAILABLE, "Agent model is not configured"
            ) from None
        trace = TraceRecorder(context, buffer)
        # Prepare never passes BookingService so preview cannot mutate bookings.
        planner_agent = create_planner_agent(runtime, booking_service=None)
        started = perf_counter()
        try:
            planning = await planner_agent.plan(
                profile,
                trip_id=local_itinerary_trip_id,
                feedback=feedback,
                previous_draft=previous_draft,
                user_preferences=user_preferences,
                target_days=target_days,
                must_include_poi_ids=must_include_poi_ids,
                must_exclude_poi_ids=must_exclude_poi_ids,
                preserved_days=sanitized_preserved_days or None,
                locked_slots=sanitized_locked_slots or None,
            )
            review_adapter = PlannerReviewAdapter(
                planner_agent,
                profile,
                local_itinerary_trip_id,
                user_preferences=user_preferences,
                target_days=target_days,
                must_include_poi_ids=must_include_poi_ids,
                must_exclude_poi_ids=must_exclude_poi_ids,
                preserved_days=sanitized_preserved_days or None,
                locked_slots=sanitized_locked_slots or None,
            )
            review = await create_planning_review_agent(runtime, review_adapter).coordinate(
                review_adapter.initial(planning, preference_feedback=feedback)
            )
            planning = self._restore_preserved_state(
                review_adapter.latest_result or planning,
                full_preserved_days=full_preserved_days or {},
                full_locked_slots=full_locked_slots or {},
            )
            await trace.record(
                node="planning_review",
                event_type="workflow_step",
                started=started,
                status="success",
                metadata={
                    "operation": "prepare_candidate",
                    "decision": "requires_attention"
                    if review.requires_user_attention
                    else "reviewed",
                    "round": review.review_rounds_completed,
                },
            )
        except ToolError as error:
            await self._persist_trace_after_failure(events, context.user_id)
            status_code, detail = _PLANNER_ERROR_STATUS.get(
                error.code, (503, "Itinerary planner is unavailable")
            )
            raise HTTPException(status_code, detail) from None
        except (asyncio.CancelledError, Exception):
            await self._persist_trace_after_failure(events, context.user_id)
            raise
        return planning, review, events

    async def replan_itinerary(
        self, user_id: str, trip_id: uuid.UUID, body: ReplanItineraryRequest
    ) -> ItineraryResponse:
        return await self.create_itinerary(user_id, trip_id, body)

    @_bound_trip_only_planning
    async def create_itinerary(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        body: CreateItineraryRequest | ReplanItineraryRequest,
    ) -> ItineraryResponse:
        allow_completed = isinstance(body, ReplanItineraryRequest) and bool(body.target_days)
        destination_id, trip_state, version = await self._validate_plan_preconditions(
            user_id,
            trip_id,
            body.expected_version,
            allow_completed_slots=allow_completed,
        )
        return await self._create_itinerary(
            user_id, trip_id, body, destination_id, trip_state, version
        )

    async def create_draft_plan_for_chat(
        self,
        user_id: str,
        profile: TripProfile,
        *,
        title: str | None,
        feedback: list[str],
        must_exclude_poi_ids: tuple[str, ...],
        on_review: Callable[[], Awaitable[None]],
        publish_draft: Callable[[ItineraryResponse], Awaitable[None]] | None = None,
    ) -> ItineraryResponse:
        profile, _ = profile_from_client(profile)
        destination_id = profile.destination_id
        if profile.route != "plan" or destination_id is None:
            raise HTTPException(422, "Trip profile is not ready for planning")
        state = TripState(profile=profile)
        draft = TripStateModel(
            trip_id=uuid.uuid4(),
            user_id=user_id,
            destination_id=destination_id,
            title=title,
            start_date=profile.start_date,
            end_date=profile.end_date,
            status="draft",
            version=1,
            state_json=state.model_dump(mode="json"),
        )
        return await self._create_itinerary(
            user_id,
            draft.trip_id,
            CreateItineraryRequest(expected_version=1),
            destination_id,
            state,
            1,
            new_draft=draft,
            variation_feedback=[
                *feedback,
                "Prefer a compact route with fewer feasible nearby stops over filling the day. "
                "Leave generous gaps between stops for the requested transport, finish each "
                "visit within verified opening hours, and finish checkout by its verified deadline. "
                "When repairing a schedule, move or remove optional stops that cannot fit.",
            ],
            variation_exclusions=must_exclude_poi_ids,
            on_review=on_review,
            publish_draft=publish_draft,
        )

    async def _create_itinerary(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        body: CreateItineraryRequest | ReplanItineraryRequest,
        destination_id: str,
        trip_state: TripState,
        version: int,
        *,
        new_draft: TripStateModel | None = None,
        variation_feedback: list[str] | None = None,
        variation_exclusions: tuple[str, ...] = (),
        on_review: Callable[[], Awaitable[None]] | None = None,
        publish_draft: Callable[[ItineraryResponse], Awaitable[None]] | None = None,
    ) -> ItineraryResponse:
        replan_ctx = (
            await self._prepare_replan_context(destination_id, trip_state, body)
            if isinstance(body, ReplanItineraryRequest)
            else None
        )
        previous_draft = replan_ctx.previous_draft if replan_ctx else None
        if replan_ctx:
            trip_state = trip_state.model_copy(update={"profile": replan_ctx.profile})
        full_preserved_days = replan_ctx.full_preserved_days if replan_ctx else {}
        sanitized_preserved_days = replan_ctx.sanitized_preserved_days if replan_ctx else {}
        full_locked_slots = replan_ctx.full_locked_slots if replan_ctx else {}
        sanitized_locked_slots = replan_ctx.sanitized_locked_slots if replan_ctx else {}
        target_days = replan_ctx.target_days if replan_ctx else ()
        must_include_poi_ids = replan_ctx.must_include_poi_ids if replan_ctx else ()
        must_exclude_poi_ids = (
            replan_ctx.must_exclude_poi_ids if replan_ctx else variation_exclusions
        )
        context = AuthenticatedRunContext(
            user_id=user_id, trip_id=trip_id, destination_id=destination_id
        )
        user_preferences = await self._read_user_preferences(
            context,
            session_constraint_ids=body.session_constraint_ids,
            profile=trip_state.profile,
            excluded_memory_ids=body.excluded_memory_ids
            if isinstance(body, CreateItineraryRequest)
            else (),
        )
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        try:
            runtime = create_agent_runtime(
                context=context, session=self.db, trace_sink=buffer, purpose="planning"
            )
        except ValueError:
            raise HTTPException(
                http_status.HTTP_503_SERVICE_UNAVAILABLE, "Agent model is not configured"
            ) from None
        trace = TraceRecorder(context, buffer)
        booking_service = BookingService(self.db, trips=self._trips) if new_draft is None else None
        planner_agent = create_planner_agent(runtime, booking_service=booking_service)
        workflow = create_trip_workflow(
            TripWorkflowDeps(
                context=context,
                trace=trace,
                planner_agent=planner_agent,
                user_preferences=user_preferences,
            )
        )
        try:
            replan_feedback = variation_feedback or []
            if isinstance(body, ReplanItineraryRequest):
                replan_feedback = sanitize_replan_feedback(body.preferences, body.instruction)
            if isinstance(body, ReplanItineraryRequest) or new_draft is not None:
                assert trip_state.profile is not None
                planning = await planner_agent.plan(
                    trip_state.profile,
                    trip_id=trip_id,
                    feedback=replan_feedback,
                    previous_draft=previous_draft,
                    user_preferences=user_preferences,
                    target_days=target_days,
                    must_include_poi_ids=must_include_poi_ids,
                    must_exclude_poi_ids=must_exclude_poi_ids,
                    preserved_days=sanitized_preserved_days or None,
                    locked_slots=sanitized_locked_slots or None,
                )
            else:
                result = await workflow.run(
                    "plan",
                    state_version=version,
                    trip_state=trip_state,
                    destination_id=destination_id,
                )
                if result.planning is None:
                    code = result.error.code if result.error is not None else "unavailable"
                    status_code, detail = _PLANNER_ERROR_STATUS.get(
                        code, (503, "Itinerary planner is unavailable")
                    )
                    raise HTTPException(status_code, detail)
                planning = result.planning
            if on_review is not None:
                await on_review()
            review_adapter = PlannerReviewAdapter(
                planner_agent,
                trip_state.profile,
                trip_id,
                user_preferences=user_preferences,
                target_days=target_days,
                must_include_poi_ids=must_include_poi_ids,
                must_exclude_poi_ids=must_exclude_poi_ids,
                preserved_days=sanitized_preserved_days or None,
                locked_slots=sanitized_locked_slots or None,
            )
            review = await create_planning_review_agent(runtime, review_adapter).coordinate(
                review_adapter.initial(planning, preference_feedback=replan_feedback)
            )
            planning = self._restore_preserved_state(
                review_adapter.latest_result or planning,
                full_preserved_days=full_preserved_days,
                full_locked_slots=full_locked_slots,
            )
        except ToolError as error:
            await self._persist_trace_after_failure(events, user_id)
            status_code, detail = _PLANNER_ERROR_STATUS.get(
                error.code, (503, "Itinerary planner is unavailable")
            )
            raise HTTPException(status_code, detail) from None
        except (asyncio.CancelledError, Exception):
            await self._persist_trace_after_failure(events, user_id)
            raise
        self._check_session_constraints(user_preferences)
        if new_draft is not None and (
            not planning.validation.is_valid or planning.validation.status == "invalid"
        ):
            await trace.record(
                node="persist_itinerary",
                event_type="workflow_step",
                started=perf_counter(),
                status="error",
                metadata={"operation": "persist_itinerary", "decision": "invalid_not_persisted"},
            )
            await trace.record(
                node="planning_review",
                event_type="workflow_step",
                started=perf_counter(),
                status="error",
                metadata={
                    "operation": "planning_review",
                    "decision": "invalid_after_review"
                    if review.review_results
                    else "skipped_invalid",
                    "round": review.review_rounds_completed,
                },
            )
            await self._persist_trace_after_failure(events, user_id)
            raise HTTPException(
                http_status.HTTP_422_UNPROCESSABLE_CONTENT, "Generated itinerary failed validation"
            )
        latest_reports = review.review_results[-1].reports if review.review_results else ()
        stored = _build_stored_state(trip_state, planning, context.run_id).model_copy(
            update={
                "review_round": review.review_rounds_completed,
                "review_reports": [report.model_dump(mode="json") for report in latest_reports],
            }
        )
        await trace.record(
            node="persist_itinerary",
            event_type="workflow_step",
            started=perf_counter(),
            status="success",
            metadata={"operation": "persist_itinerary", "decision": planning.validation.status},
        )
        await trace.record(
            node="planning_review",
            event_type="workflow_step",
            started=perf_counter(),
            status="success",
            metadata={
                "operation": "planning_review",
                "decision": "requires_attention" if review.requires_user_attention else "reviewed",
                "round": review.review_rounds_completed,
            },
        )
        plan_status: Literal["draft", "planned"] = "draft"
        session_only = bool(user_preferences and user_preferences.trip_only_constraints)
        atomic_persistence = session_only or new_draft is not None
        persistence_options: dict[str, Any] = {"commit": False} if atomic_persistence else {}
        try:
            if new_draft is not None:
                self.db.add(new_draft)
                await self.db.flush()
            updated = await self._trips.update_trip_state(
                user_id,
                trip_id,
                expected_version=version,
                state_json=stored.model_dump(mode="json"),
                status=plan_status,
                destination_id=destination_id,
                **persistence_options,
            )
            response = _build_itinerary_response(
                trip_id=trip_id,
                run_id=context.run_id,
                version=updated.version,
                plan_status=plan_status,
                planning=planning,
                profile=stored.profile,
                review=review,
            )
            self._check_session_constraints(user_preferences)
            if atomic_persistence:
                await self._write_trace_to_session(
                    self.db,
                    events,
                    user_id,
                    suppress_errors=False,
                    preserve_transaction=True,
                    session_preferences=user_preferences,
                    commit=partial(publish_draft, response) if publish_draft is not None else None,
                )
        except Exception:
            await self._persist_trace_after_failure(events, user_id)
            raise
        if not atomic_persistence:
            await self._persist_trace(events, user_id)
        return response

    async def start_itinerary_run(
        self, user_id: str, trip_id: uuid.UUID, body: CreateItineraryRequest
    ) -> ItineraryRunStatusResponse:
        destination_id, trip_state, version = await self._validate_plan_preconditions(
            user_id, trip_id, body.expected_version
        )
        # Fail fast, before memory reads or the clarification write below touch the trip.
        self._run_store.ensure_can_start(user_id, trip_id)
        profile = trip_state.profile
        assert profile is not None
        context = AuthenticatedRunContext(
            user_id=user_id, trip_id=trip_id, destination_id=destination_id
        )
        user_preferences = await self._read_user_preferences(
            context,
            session_constraint_ids=body.session_constraint_ids,
            profile=profile,
            excluded_memory_ids=body.excluded_memory_ids,
        )

        if (
            profile.lodging is None
            and profile.start_date is not None
            and profile.end_date is not None
            and profile.end_date > profile.start_date
        ):
            question = build_accommodation_question(profile, DestinationRegistry())
            updated = await self._trips.update_trip_state(
                user_id,
                trip_id,
                expected_version=version,
                state_json=trip_state.model_copy(
                    update={"clarification_questions": [question]}
                ).model_dump(mode="json"),
                status="draft",
                destination_id=destination_id,
            )
            return ItineraryRunStatusResponse(
                run_id=uuid.uuid4(),
                trip_id=trip_id,
                destination_id=destination_id,
                status="needs_clarification",
                steps=(),
                clarification_questions=(question,),
                trip_version=updated.version,
                updated_at=datetime.now(UTC),
            )

        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        try:
            runtime = create_agent_runtime(
                context=context, session=self.db, trace_sink=buffer, purpose="planning"
            )
        except ValueError:
            raise HTTPException(
                http_status.HTTP_503_SERVICE_UNAVAILABLE, "Agent model is not configured"
            ) from None
        trace = TraceRecorder(context, buffer)
        planner = create_planner_agent(runtime)

        record = _ItineraryRunRecord.create(
            run_id=context.run_id,
            trip_id=trip_id,
            user_id=user_id,
            destination_id=destination_id,
        )
        self._run_store.register(record)
        record.task = asyncio.create_task(
            self._execute_run(
                record=record,
                planner=planner,
                profile=profile,
                trip_state=trip_state,
                version=version,
                events=events,
                trace=trace,
                user_preferences=user_preferences,
                runtime=runtime,
            )
        )
        return record.to_response()

    async def start_replan_run(
        self, user_id: str, trip_id: uuid.UUID, body: ReplanItineraryRequest
    ) -> ItineraryRunStatusResponse:
        allow_completed = bool(body.target_days)
        destination_id, trip_state, version = await self._validate_plan_preconditions(
            user_id,
            trip_id,
            body.expected_version,
            allow_completed_slots=allow_completed,
        )
        self._run_store.ensure_can_start(user_id, trip_id)
        replan_ctx = await self._prepare_replan_context(destination_id, trip_state, body)
        profile = replan_ctx.profile
        trip_state = trip_state.model_copy(update={"profile": profile})
        assert profile is not None

        context = AuthenticatedRunContext(
            user_id=user_id, trip_id=trip_id, destination_id=destination_id
        )
        user_preferences = await self._read_user_preferences(
            context, session_constraint_ids=body.session_constraint_ids, profile=profile
        )
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        try:
            runtime = create_agent_runtime(
                context=context, session=self.db, trace_sink=buffer, purpose="planning"
            )
        except ValueError:
            raise HTTPException(
                http_status.HTTP_503_SERVICE_UNAVAILABLE, "Agent model is not configured"
            ) from None
        trace = TraceRecorder(context, buffer)
        planner = create_planner_agent(runtime)

        record = _ItineraryRunRecord.create(
            run_id=context.run_id,
            trip_id=trip_id,
            user_id=user_id,
            destination_id=destination_id,
        )
        self._run_store.register(record)
        record.task = asyncio.create_task(
            self._execute_run(
                record=record,
                planner=planner,
                profile=profile,
                trip_state=trip_state,
                version=version,
                events=events,
                trace=trace,
                user_preferences=user_preferences,
                runtime=runtime,
                replan_ctx=replan_ctx,
            )
        )
        return record.to_response()

    async def get_itinerary_run(
        self, user_id: str, trip_id: uuid.UUID, run_id: uuid.UUID
    ) -> ItineraryRunStatusResponse:
        return self._run_store.get_owned(user_id, trip_id, run_id).to_response()

    async def cancel_itinerary_run(
        self, user_id: str, trip_id: uuid.UUID, run_id: uuid.UUID
    ) -> ItineraryRunStatusResponse:
        record = self._run_store.get_owned(user_id, trip_id, run_id)
        if record.status == "running":
            record.mark_cancelled()
            if record.task is not None and not record.task.done():
                record.task.cancel()
        return record.to_response()

    @_bound_trip_only_background
    async def _execute_run(
        self,
        *,
        record: _ItineraryRunRecord,
        planner,
        profile: TripProfile,
        trip_state: TripState,
        version: int,
        events: list[TraceEvent],
        trace: TraceRecorder,
        user_preferences: UserPreferenceSnapshot | None = None,
        runtime: Any = None,
        replan_ctx: _PreparedReplanContext | None = None,
    ) -> None:
        async def on_progress(event: ItineraryProgressEvent) -> None:
            record.apply_progress(event)

        async def on_review_progress(phase: ReviewProgressPhase, review_round: int) -> None:
            record.apply_review_progress(phase, review_round)

        try:
            params = inspect.signature(planner.plan).parameters
            has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
            plan_kwargs: dict[str, Any] = {
                "trip_id": record.trip_id,
                "progress_callback": on_progress,
            }
            if "user_preferences" in params or has_var_kw:
                plan_kwargs["user_preferences"] = user_preferences
            if replan_ctx is not None:
                plan_kwargs["feedback"] = replan_ctx.replan_feedback
                plan_kwargs["previous_draft"] = replan_ctx.previous_draft
                if "target_days" in params or has_var_kw:
                    plan_kwargs["target_days"] = replan_ctx.target_days
                    plan_kwargs["must_include_poi_ids"] = replan_ctx.must_include_poi_ids
                    plan_kwargs["must_exclude_poi_ids"] = replan_ctx.must_exclude_poi_ids
                    plan_kwargs["preserved_days"] = replan_ctx.sanitized_preserved_days or None
                    plan_kwargs["locked_slots"] = replan_ctx.sanitized_locked_slots or None
            planning = await planner.plan(profile, **plan_kwargs)
            self._check_session_constraints(user_preferences)

            review_round = 0
            review = None
            review_reports: list[dict[str, Any]] = []
            if runtime is not None:
                review_adapter = PlannerReviewAdapter(
                    planner,
                    profile,
                    record.trip_id,
                    user_preferences=user_preferences,
                    target_days=replan_ctx.target_days if replan_ctx else (),
                    must_include_poi_ids=replan_ctx.must_include_poi_ids if replan_ctx else (),
                    must_exclude_poi_ids=replan_ctx.must_exclude_poi_ids if replan_ctx else (),
                    preserved_days=replan_ctx.sanitized_preserved_days or None
                    if replan_ctx
                    else None,
                    locked_slots=replan_ctx.sanitized_locked_slots or None if replan_ctx else None,
                    progress_callback=on_progress,
                )
                review = await create_planning_review_agent(
                    runtime, review_adapter, progress_callback=on_review_progress
                ).coordinate(
                    review_adapter.initial(
                        planning,
                        preference_feedback=replan_ctx.replan_feedback if replan_ctx else None,
                    )
                )
                planning = review_adapter.latest_result or planning
                if replan_ctx is not None:
                    planning = self._restore_preserved_state(
                        planning,
                        full_preserved_days=replan_ctx.full_preserved_days,
                        full_locked_slots=replan_ctx.full_locked_slots,
                    )
                latest_reports = review.review_results[-1].reports if review.review_results else ()
                review_round = review.review_rounds_completed
                review_reports = [report.model_dump(mode="json") for report in latest_reports]
                await trace.record(
                    node="planning_review",
                    event_type="workflow_step",
                    started=perf_counter(),
                    status="success",
                    metadata={
                        "operation": "planning_review",
                        "decision": "requires_attention"
                        if review.requires_user_attention
                        else "reviewed",
                        "round": review.review_rounds_completed,
                    },
                )
        except asyncio.CancelledError:
            record.mark_cancelled()
            await self._persist_trace_for_run(events, record.user_id, suppress_errors=True)
            return
        except ToolError as error:
            await self._persist_trace_for_run(events, record.user_id, suppress_errors=True)
            _, detail = _PLANNER_ERROR_STATUS.get(
                error.code,
                (http_status.HTTP_503_SERVICE_UNAVAILABLE, "Itinerary planner is unavailable"),
            )
            record.mark_failed(detail)
            return
        except Exception:
            logger.warning("Unexpected failure in background itinerary run", exc_info=True)
            await self._persist_trace_for_run(events, record.user_id, suppress_errors=True)
            record.mark_failed("Itinerary planner is unavailable")
            return

        if record.status != "running":
            await self._persist_trace_for_run(events, record.user_id, suppress_errors=True)
            return

        stored = _build_stored_state(trip_state, planning, record.run_id)
        if review is not None:
            stored = stored.model_copy(
                update={
                    "review_round": review_round,
                    "review_reports": review_reports,
                }
            )
        await trace.record(
            node="persist_itinerary",
            event_type="workflow_step",
            started=perf_counter(),
            status="success",
            metadata={"operation": "persist_itinerary", "decision": planning.validation.status},
        )
        plan_status: Literal["draft", "planned"] = "draft"

        try:
            self._check_session_constraints(user_preferences)
            new_version = await self._persist_completed_run(
                user_id=record.user_id,
                trip_id=record.trip_id,
                destination_id=record.destination_id,
                expected_version=version,
                stored=stored,
                plan_status=plan_status,
                events=events,
                session_preferences=user_preferences,
            )
        except HTTPException as error:
            record.mark_failed(str(error.detail))
            return
        except Exception:
            logger.warning("Failed to persist completed itinerary run", exc_info=True)
            record.mark_failed("Could not persist itinerary result")
            return

        if record.status != "running":
            return

        response = _build_itinerary_response(
            trip_id=record.trip_id,
            run_id=record.run_id,
            version=new_version,
            plan_status=plan_status,
            planning=planning,
            profile=profile,
            review=review,
        )
        record.mark_completed(response)

    async def _persist_completed_run(
        self,
        *,
        user_id: str,
        trip_id: uuid.UUID,
        destination_id: str,
        expected_version: int,
        stored: TripState,
        plan_status: Literal["draft", "planned"],
        events: list[TraceEvent],
        session_preferences: UserPreferenceSnapshot | None = None,
    ) -> int:
        session_only = bool(session_preferences and session_preferences.trip_only_constraints)
        persistence_options: dict[str, Any] = {"commit": False} if session_only else {}
        if self._has_custom_trip_service:
            updated = await self._trips.update_trip_state(
                user_id,
                trip_id,
                expected_version=expected_version,
                state_json=stored.model_dump(mode="json"),
                status=plan_status,
                destination_id=destination_id,
                **persistence_options,
            )
            if session_only:
                await self._write_trace_to_session(
                    self.db,
                    events,
                    user_id,
                    suppress_errors=False,
                    preserve_transaction=True,
                    session_preferences=session_preferences,
                )
            else:
                await self._persist_trace(events, user_id)
            return updated.version

        async with get_sessionmaker()() as bg_session:
            bg_trips = TripService(bg_session)
            try:
                updated = await bg_trips.update_trip_state(
                    user_id,
                    trip_id,
                    expected_version=expected_version,
                    state_json=stored.model_dump(mode="json"),
                    status=plan_status,
                    destination_id=destination_id,
                    **persistence_options,
                )
            except Exception:
                await self._write_trace_to_session(
                    bg_session, events, user_id, suppress_errors=True
                )
                raise
            await self._write_trace_to_session(
                bg_session,
                events,
                user_id,
                suppress_errors=False,
                preserve_transaction=session_only,
                session_preferences=session_preferences,
            )
            return updated.version

    async def _persist_trace_for_run(
        self, events: list[TraceEvent], user_id: str, *, suppress_errors: bool
    ) -> None:
        if self._has_custom_trip_service:
            if suppress_errors:
                await self._persist_trace_after_failure(events, user_id)
            else:
                await self._persist_trace(events, user_id)
            return
        try:
            async with get_sessionmaker()() as bg_session:
                await self._write_trace_to_session(
                    bg_session, events, user_id, suppress_errors=suppress_errors
                )
        except Exception:
            if not suppress_errors:
                raise
            logger.warning("Could not open DB session for background trace", exc_info=True)

    async def _persist_trace_after_failure(self, events: list[TraceEvent], user_id: str) -> None:
        """Best-effort trace on an error path: never replace the original planner/HTTP error."""
        try:
            await self._persist_trace(events, user_id)
        except Exception:
            logger.warning("Could not persist planner trace after a failed run", exc_info=True)

    async def _persist_trace(self, events: list[TraceEvent], user_id: str) -> None:
        """Write buffered events in their own short transaction, also after a failure."""
        await self._write_trace_to_session(self.db, events, user_id, suppress_errors=False)

    async def _write_trace_to_session(
        self,
        session: AsyncSession,
        events: list[TraceEvent],
        user_id: str,
        *,
        suppress_errors: bool,
        preserve_transaction: bool = False,
        session_preferences: UserPreferenceSnapshot | None = None,
        commit: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        try:
            if not preserve_transaction:
                await session.rollback()
            sink = DatabaseTraceSink(session=session, authenticated_subject=user_id)
            await write_trace_events(sink, events)
            self._check_session_constraints(session_preferences)
            await (commit or session.commit)()
        except Exception:
            await session.rollback()
            if not suppress_errors:
                raise
            logger.warning("Could not persist planner trace after a failed run", exc_info=True)


## Kết quả: trả ItineraryResponse hoặc ItineraryRunStatusResponse và lưu state_json.itinerary + status planned; trace luôn được ghi.
