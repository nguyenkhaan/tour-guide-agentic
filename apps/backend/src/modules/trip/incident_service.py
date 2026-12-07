from collections.abc import Callable
from datetime import UTC, date, datetime
from time import perf_counter
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import (
    PromptBudget,
    create_agent_runtime,
    create_planning_prompt_budget,
)
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.poi_catalog import read_restrictions
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.planning.contract import PlannerCompaction, PlanningResult
from src.agentic.workflows.planning.graph import create_planner_agent
from src.agentic.workflows.trip.contract import TripWorkflowDeps
from src.agentic.workflows.trip.incident import IncidentProposal, run_incident_workflow
from src.agentic.workflows.trip.nodes.checkpoint import save_checkpoint
from src.modules.trip.incident_dto import (
    ChooseIncidentRequest,
    IncidentDecisionResponse,
    IncidentOption,
    ReportIncidentRequest,
)
from src.modules.trip.trip_dto import ReplanItineraryRequest, TripResponse
from src.modules.trip.trip_planning_service import (
    TripPlanningService,
    _planning_profile,
    _PreparedReplanContext,
)
from src.modules.trip.trip_service import TripCheckpointStore, TripService
from src.services.destination_registry import DestinationRegistry
from src.services.itinerary_validator import ItineraryValidator
from src.shared.itinerary_dto import (
    LODGING_ROLES,
    ItineraryDTO,
    SlotDTO,
    ValidationResult,
    Violation,
)
from src.shared.trip_profile_dto import TripProfile
from src.shared.trip_state_dto import PendingDecision, TripState


def _slots(itinerary: ItineraryDTO) -> dict[str, SlotDTO]:
    return {slot.slot_id: slot for day in itinerary.days for slot in day.slots}


def _protected_slots(state: TripState, itinerary: ItineraryDTO) -> set[str]:
    protected = set(state.completed_slot_ids)
    confirmed = [booking for booking in state.bookings if booking.get("status") == "confirmed"]
    if not confirmed:
        return protected
    catalog = {
        poi["poi_id"]: poi for poi in DestinationRegistry().list_pois(itinerary.destination_id)
    }
    for booking in confirmed:
        slot_id = booking.get("slot_id")
        poi_id = booking.get("poi_id")
        if isinstance(slot_id, str):
            protected.add(slot_id)
        if isinstance(poi_id, str):
            protected.update(
                slot.slot_id for slot in _slots(itinerary).values() if slot.poi_id == poi_id
            )
        if not slot_id and not poi_id:
            # Existing synthetic stay bookings have no slot reference; lock every lodging slot.
            protected.update(
                slot.slot_id
                for slot in _slots(itinerary).values()
                if slot.slot_role in LODGING_ROLES
                or catalog.get(slot.poi_id, {}).get("category") == "accommodation"
            )
    return protected


def _cost_delta(old: ItineraryDTO, validation: ValidationResult) -> int | None:
    old_slots = list(_slots(old).values())
    if validation.summary.has_incomplete_budget or any(
        slot.cost_vnd is None or slot.price_status != "verified" for slot in old_slots
    ):
        return None
    return validation.summary.total_cost_vnd - sum(slot.cost_vnd or 0 for slot in old_slots)


_TRAVEL_FIELDS = frozenset(
    {
        "travel_minutes_from_prev",
        "travel_status",
        "travel_mode",
        "walking_distance_m_from_prev",
        "travel_distance_m_from_prev",
    }
)


def _without_travel(slot: SlotDTO) -> dict[str, Any]:
    return slot.model_dump(exclude=set(_TRAVEL_FIELDS))


def _unverified_leg(slot: SlotDTO) -> SlotDTO:
    """Drop a travel leg whose origin changed: never keep a duration measured from another POI."""
    return slot.model_copy(
        update={
            "travel_minutes_from_prev": None,
            "travel_status": "unverified",
            "travel_mode": None,
            "walking_distance_m_from_prev": None,
            "travel_distance_m_from_prev": None,
        }
    )


def _refresh_protected_legs(
    old: ItineraryDTO, new: ItineraryDTO, protected: set[str]
) -> ItineraryDTO:
    """Keep protected slots fixed but mark their inbound leg unverified when the stop before
    them changed, so a replan around a completed/booked slot stays truthful instead of failing."""
    previous_poi: dict[str, str | None] = {
        slot.slot_id: (day.slots[index - 1].poi_id if index else None)
        for day in old.days
        for index, slot in enumerate(day.slots)
    }
    days = []
    for day in new.days:
        slots = list(day.slots)
        for index, slot in enumerate(slots):
            if slot.slot_id not in protected or slot.slot_id not in previous_poi:
                continue
            before = slots[index - 1].poi_id if index else None
            if before != previous_poi[slot.slot_id] and index:
                slots[index] = _unverified_leg(slot)
        days.append(day.model_copy(update={"slots": tuple(slots)}))
    return new.model_copy(update={"days": tuple(days)})


def _preserves_scope(
    old: ItineraryDTO, new: ItineraryDTO, protected: set[str], days: set[int]
) -> bool:
    if old.destination_id != new.destination_id or (
        old.trip_id is not None and old.trip_id != new.trip_id
    ):
        return False
    old_days = {day.day_number: day for day in old.days}
    new_days = {day.day_number: day for day in new.days}
    if set(old_days) != set(new_days) or len(new_days) != len(new.days):
        return False
    if len(_slots(new)) != sum(len(day.slots) for day in new.days):
        return False
    for number, day in old_days.items():
        candidate = new_days[number]
        if day.date != candidate.date or (number not in days and day != candidate):
            return False
        for slot in day.slots:
            if slot.slot_id not in protected:
                continue
            # Completed/booked slots keep place, time and facts; only an inbound travel leg
            # may be re-marked unverified when its predecessor changed.
            expected = _without_travel(slot)
            matches = [item for item in candidate.slots if _without_travel(item) == expected]
            if len(matches) != 1:
                return False
    return all(slot.destination_id == old.destination_id for slot in _slots(new).values())


def _activity_seconds(slots: tuple[SlotDTO, ...]) -> float:
    return sum(
        (
            datetime.combine(date.min, item.end_time) - datetime.combine(date.min, item.start_time)
        ).total_seconds()
        for item in slots
        if item.slot_role not in LODGING_ROLES
    )


def _incident_rejection(
    old: ItineraryDTO, new: ItineraryDTO, body: ReportIncidentRequest
) -> str | None:
    """Why ``new`` does not address the reported incident, or ``None`` when it does.

    Each incident type only requires what actually resolves it: rain only forces *outdoor*
    activities out of the affected window, and fatigue is judged on the whole day.
    """
    affected = [_slots(old)[slot_id] for slot_id in body.affected_slot_ids]
    changed = False
    for day in old.days:
        candidate = next(item for item in new.days if item.day_number == day.day_number)
        changed = changed or candidate.slots != day.slots
        activities = [slot for slot in affected if slot in day.slots]
        if not activities:
            continue
        kept = [item for item in candidate.slots if item.slot_role not in LODGING_ROLES]
        for slot in activities:
            if slot.slot_role in LODGING_ROLES:
                continue
            unchanged = any(
                (item.poi_id, item.start_time, item.end_time)
                == (slot.poi_id, slot.start_time, slot.end_time)
                for item in kept
            )
            if body.incident_type == "poi_closed" and any(
                item.poi_id == slot.poi_id for item in kept
            ):
                return "closed_poi_kept"
            if body.incident_type == "heavy_rain" and slot.is_outdoor:
                if any(
                    item.is_outdoor
                    and item.start_time < slot.end_time
                    and item.end_time > slot.start_time
                    for item in kept
                ):
                    return "outdoor_in_rain_window"
            if body.incident_type == "delay" and any(
                item.poi_id == slot.poi_id and item.start_time <= slot.start_time for item in kept
            ):
                return "delayed_slot_not_moved"
            if body.incident_type == "other" and unchanged:
                return "affected_slot_unchanged"
        if body.incident_type == "fatigue":
            old_walk = sum(item.walking_distance_m_from_prev or 0 for item in day.slots)
            new_walk = sum(item.walking_distance_m_from_prev or 0 for item in candidate.slots)
            old_count = sum(item.slot_role not in LODGING_ROLES for item in day.slots)
            new_count = sum(item.slot_role not in LODGING_ROLES for item in candidate.slots)
            lighter = (
                new_walk < old_walk
                or new_count < old_count
                or _activity_seconds(candidate.slots) < _activity_seconds(day.slots)
            )
            if new_walk > old_walk or not lighter:
                return "day_not_lighter"
    return None if changed else "itinerary_unchanged"


def _drop_affected_activities(
    old: ItineraryDTO, affected: set[str], protected: set[str]
) -> ItineraryDTO | None:
    """Deterministic "reduce activities / rest" option: remove the affected activities and mark
    the next stop's inbound leg unverified (its origin changed). No model call, no guessed data."""
    days = []
    removed = False
    for day in old.days:
        slots: list[SlotDTO] = []
        origin_changed = False
        for slot in day.slots:
            if (
                slot.slot_id in affected
                and slot.slot_id not in protected
                and slot.slot_role not in LODGING_ROLES
            ):
                removed = origin_changed = True
                continue
            if origin_changed and slots:
                slot = _unverified_leg(slot)
            elif origin_changed:
                slot = slot.model_copy(
                    update={
                        "travel_minutes_from_prev": 0,
                        "travel_status": "verified",
                        "travel_mode": None,
                        "walking_distance_m_from_prev": None,
                        "travel_distance_m_from_prev": None,
                    }
                )
            origin_changed = False
            slots.append(slot)
        if not slots:
            return None  # A day with no stop at all is not a valid itinerary day.
        days.append(day.model_copy(update={"slots": tuple(slots)}))
    return old.model_copy(update={"days": tuple(days)}) if removed else None


def _unfixable_baseline_errors(
    old: ItineraryDTO, profile: TripProfile, target_days: set[int]
) -> list[Violation]:
    """Validator errors in the saved itinerary that an incident replan cannot repair.

    Only the affected days are replanned, so an error on a preserved day, or one with no
    slot reference (trip-wide rules such as lodging), would fail every option.
    """
    if {day.day_number for day in old.days} <= target_days:
        return []
    registry = DestinationRegistry()
    baseline = ItineraryValidator(
        restrictions=list(read_restrictions(registry, old.destination_id)),
        weather_forecasts={},
        destination_registry=registry,
    ).validate(old, profile)
    preserved_slots = {
        slot.slot_id for day in old.days if day.day_number not in target_days for slot in day.slots
    }
    return [
        violation
        for violation in baseline.violations
        if violation.severity == "error"
        and (violation.slot_ref is None or violation.slot_ref in preserved_slots)
    ]


async def _trace_option(
    deps: TripWorkflowDeps,
    decision: str,
    validation: ValidationResult | None,
    *,
    status: Literal["success", "error"] = "error",
) -> None:
    """Record why an incident option was kept or dropped (rule names only, no itinerary data)."""
    refs = (
        tuple(v.rule for v in validation.violations if v.severity == "error") if validation else ()
    )
    await deps.trace.record(
        node="incident_option_check",
        event_type="validator_run",
        started=perf_counter(),
        status=status,
        metadata={
            "operation": "incident_option_check",
            "decision": decision,
            **({"violation_refs": refs} if refs else {}),
        },
    )


async def _check_option(
    deps: TripWorkflowDeps,
    old: ItineraryDTO,
    candidate: ItineraryDTO,
    body: ReportIncidentRequest,
    protected: set[str],
    days: set[int],
    profile: TripProfile,
    weather: Any,
) -> ValidationResult:
    """Deterministic gate shared by model and fallback options; raises ``invalid_data``."""
    trip_id = str(deps.context.trip_id)
    if (candidate.trip_id is not None and candidate.trip_id != trip_id) or not _preserves_scope(
        old, candidate, protected, days
    ):
        await _trace_option(deps, "scope_violation", None)
        raise ToolError("invalid_data", "incident_scope")
    reason = _incident_rejection(old, candidate, body)
    if reason is not None:
        await _trace_option(deps, reason, None)
        raise ToolError("invalid_data", "incident_scope")
    registry = DestinationRegistry()
    validation = ItineraryValidator(
        restrictions=list(read_restrictions(registry, old.destination_id)),
        weather_forecasts=weather,
        destination_registry=registry,
    ).validate(candidate, profile)
    if not validation.is_valid:
        await _trace_option(deps, "validator_invalid", validation)
        raise ToolError("invalid_data", "incident_validator")
    return validation


class IncidentService:
    def __init__(
        self,
        db: AsyncSession,
        planning: TripPlanningService,
        prompt_budget: Callable[[], PromptBudget] = create_planning_prompt_budget,
    ) -> None:
        self.db = db
        self.planning = planning
        self.prompt_budget = prompt_budget
        self.trips = TripService(db)

    async def _read(self, user_id: str, trip_id: UUID) -> tuple[str, TripState, int]:
        trip = await self.trips.get_trip(user_id, trip_id)
        destination_id, version, raw = (
            trip.destination_id,
            trip.version,
            dict(trip.state_json or {}),
        )
        await self.db.rollback()
        try:
            state = TripState.model_validate(raw)
        except ValidationError:
            raise HTTPException(409, "Trip state is incompatible") from None
        if destination_id is None:
            raise HTTPException(409, "Trip destination is missing")
        return destination_id, state, version

    @staticmethod
    def _itinerary(state: TripState) -> ItineraryDTO:
        try:
            return ItineraryDTO.model_validate((state.itinerary or {})["itinerary"])
        except (KeyError, ValidationError):
            raise HTTPException(409, "Trip has no compatible itinerary") from None

    @staticmethod
    def _response(trip_id: UUID, state: TripState, version: int) -> IncidentDecisionResponse:
        pending = state.pending_decision
        if pending is None or pending.kind != "incident":
            return IncidentDecisionResponse(
                trip_id=trip_id, state_version=version, status="no_pending"
            )
        try:
            return IncidentDecisionResponse.model_validate(
                {
                    "trip_id": trip_id,
                    "state_version": version,
                    "status": "awaiting_user",
                    "decision_id": pending.decision_id,
                    "incident_type": pending.incident_type,
                    "scope": pending.scope,
                    "affected_slot_ids": pending.affected_slot_ids,
                    "options": [
                        {key: item[key] for key in IncidentOption.model_fields if key in item}
                        for item in pending.options
                    ],
                }
            )
        except (KeyError, ValidationError):
            raise HTTPException(409, "Incident decision is incompatible") from None

    def _deps(
        self, user_id: str, trip_id: UUID, destination: str, events: list[TraceEvent]
    ) -> TripWorkflowDeps:
        context = AuthenticatedRunContext(
            user_id=user_id, trip_id=trip_id, destination_id=destination
        )

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        return TripWorkflowDeps(
            context=context,
            trace=TraceRecorder(context, buffer),
            checkpoint=TripCheckpointStore(
                self.trips, self.db, user_id=user_id, trip_id=trip_id, destination_id=destination
            ),
        )

    async def pending(self, user_id: str, trip_id: UUID) -> IncidentDecisionResponse:
        _, state, version = await self._read(user_id, trip_id)
        return self._response(trip_id, state, version)

    async def report(
        self, user_id: str, trip_id: UUID, body: ReportIncidentRequest
    ) -> IncidentDecisionResponse:
        destination, state, version = await self._read(user_id, trip_id)
        if version != body.expected_version or state.pending_decision is not None:
            raise HTTPException(409, "Trip version conflict or pending decision")
        old = self._itinerary(state)
        if (
            state.profile is None
            or state.profile.route != "plan"
            or state.profile.destination_id != destination
            or old.destination_id != destination
            or (old.trip_id is not None and old.trip_id != str(trip_id))
        ):
            raise HTTPException(409, "Trip profile or destination is incompatible")
        protected = _protected_slots(state, old)
        affected = set(body.affected_slot_ids)
        if not affected <= _slots(old).keys():
            raise HTTPException(422, "Unknown affected slot")
        if affected & protected:
            raise HTTPException(409, "Affected slots include completed or confirmed booking slots")
        days = {
            day.day_number
            for day in old.days
            if any(slot.slot_id in affected for slot in day.slots)
        }
        excluded = (
            tuple(sorted({_slots(old)[slot_id].poi_id for slot_id in affected}))
            if body.incident_type == "poi_closed"
            else ()
        )
        locked_state = state.model_copy(update={"completed_slot_ids": sorted(protected)})
        replan = await self.planning._prepare_replan_context(
            destination,
            locked_state,
            ReplanItineraryRequest(
                expected_version=version,
                target_days=tuple(sorted(days)),
                must_exclude_poi_ids=excluded,
            ),
        )
        if _unfixable_baseline_errors(old, replan.profile, days):
            # Fail before the checkpoint and the planner: the incident may only change the
            # affected days, so no option could pass validation (e.g. legacy plans saved
            # before the lodging rules existed).
            raise HTTPException(409, "Saved itinerary must be re-optimized before reporting")
        try:
            # D-13 needs the context window; fail before any checkpoint, never guess it.
            budget = self.prompt_budget()
        except ValueError:
            raise HTTPException(503, "Agent context window is not configured") from None
        open_issue = (
            f"Resolve {body.incident_type} incident for slots "
            f"{', '.join(body.affected_slot_ids)}; next: propose options and await user choice"
        )
        events: list[TraceEvent] = []
        deps = self._deps(user_id, trip_id, destination, events)

        async def generate(pending_version: int) -> IncidentProposal:
            options: list[dict[str, Any]] = []
            signatures: set[tuple[Any, ...]] = set()
            failure: ToolError | None = None
            summary: dict[str, Any] | None = None
            compaction = PlannerCompaction(
                # Unlocked state: booked slots are references, not "completed" slots.
                trip_state=state,
                # The incident_before_replan checkpoint this replan is built from.
                state_version=pending_version - 1,
                budget=budget.budget,
                counter=budget.counter,
                model_config=budget.model_config,
                open_issue=open_issue,
            )

            def add(option: dict[str, Any]) -> None:
                itinerary = ItineraryDTO.model_validate(option["itinerary"])
                signature = tuple(
                    (day.day_number, slot.poi_id, slot.start_time, slot.end_time)
                    for day in itinerary.days
                    for slot in day.slots
                )
                if signature not in signatures:
                    signatures.add(signature)
                    options.append(option)

            attempt_events: list[TraceEvent] = []
            try:
                option, summary = await self._generate_option(
                    deps,
                    attempt_events,
                    old,
                    body,
                    protected,
                    days,
                    replan,
                    "Replace or reschedule the affected activity when feasible.",
                    compaction=compaction,
                )
            except ToolError as error:
                failure = error
            else:
                add(option)
            finally:
                events.extend(attempt_events)
            fallback = await self._fallback_option(
                deps, state, old, body, protected, days, replan.profile
            )
            if fallback is not None:
                add(fallback)
            if not options:
                raise failure or ToolError("invalid_data", "incident_validator")
            pending = PendingDecision(
                decision_id=str(uuid4()),
                incident_type=body.incident_type,
                scope="affected_days",
                affected_slot_ids=body.affected_slot_ids,
                options=options,
                created_at=datetime.now(UTC),
                state_version=pending_version,
            )
            return IncidentProposal(pending, summary)

        try:
            result = await run_incident_workflow(deps, state, version, generate)
        except ToolError as error:
            await self.planning._persist_trace_after_failure(events, user_id)
            raise HTTPException(
                {"conflict": 409, "not_found": 404, "invalid_data": 422}.get(error.code, 503),
                "Incident planning failed",
            ) from None
        except BaseException:
            await self.planning._persist_trace_after_failure(events, user_id)
            raise
        await self.planning._persist_trace_after_failure(events, user_id)
        return self._response(trip_id, result["trip_state"], result["version"])

    async def _generate_option(
        self,
        deps: TripWorkflowDeps,
        events: list[TraceEvent],
        old: ItineraryDTO,
        body: ReportIncidentRequest,
        protected: set[str],
        days: set[int],
        replan: _PreparedReplanContext,
        strategy: str,
        *,
        compaction: PlannerCompaction | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        """The validated model option and the compaction summary its planner sent, if any."""

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        try:
            runtime = create_agent_runtime(
                context=deps.context, session=self.db, trace_sink=buffer, purpose="planning"
            )
        except ValueError:
            raise HTTPException(503, "Agent model is not configured") from None
        preferences = await self.planning._read_user_preferences(deps.context)
        planner = create_planner_agent(runtime)
        feedback = {
            "heavy_rain": "Heavy rain: replace affected outdoor activities with indoor activities.",
            "poi_closed": "Unexpected closure: replace the excluded POIs.",
            "delay": "Delay: postpone or remove affected activities and avoid schedule conflicts.",
            "fatigue": "Fatigue: reduce walking and activity duration, with rest breaks.",
            "other": "Replace affected activities with feasible alternatives.",
        }[body.incident_type]
        feedback += " " + strategy
        affected = [slot for slot in _slots(old).values() if slot.slot_id in body.affected_slot_ids]
        feedback += " Affected slots: " + ", ".join(
            f"{slot.slot_id} ({slot.poi_id})" for slot in affected
        )
        assert deps.context.trip_id is not None
        planning: PlanningResult = await planner.plan(
            replan.profile,
            trip_id=deps.context.trip_id,
            feedback=[feedback],
            previous_draft=replan.previous_draft,
            user_preferences=preferences,
            target_days=replan.target_days,
            must_exclude_poi_ids=replan.must_exclude_poi_ids,
            preserved_days=replan.sanitized_preserved_days or None,
            locked_slots=replan.sanitized_locked_slots or None,
            compaction=compaction,
        )
        # A POI lookup the model got wrong (e.g. not_found) is recovered inside the planner;
        # only a provider outage means the facts behind the option cannot be trusted.
        if any(
            event.event_type == "tool_call"
            and event.payload.tool_name in {"search_poi", "get_poi"}
            and event.payload.status != "success"
            and event.payload.code in {"timeout", "unavailable"}
            for event in events
        ):
            raise ToolError("unavailable", "incident_provider")
        if not planning.validation.is_valid:
            await _trace_option(deps, "planner_invalid", planning.validation)
            raise ToolError("invalid_data", "incident_validator")
        # Locked (completed/booked) slots are put back as saved; scope and validation below
        # reject the option only if that restoration makes it infeasible.
        planning = self.planning._restore_preserved_state(
            planning,
            full_preserved_days=replan.full_preserved_days,
            full_locked_slots=replan.full_locked_slots,
        )
        candidate = _refresh_protected_legs(old, planning.itinerary, protected)
        validation = await _check_option(
            deps,
            old,
            candidate,
            body,
            protected,
            days,
            replan.profile,
            planning.facts.weather if planning.facts else {},
        )
        option = IncidentOption(
            option_id=uuid4(),
            itinerary=candidate,
            validation=validation,
            cost_delta_vnd=_cost_delta(old, validation),
            requires_booking_change=False,
            weather_status=planning.weather_status,
        )
        await _trace_option(deps, "accepted", validation, status="success")
        return option.model_dump(mode="json") | {
            "run_id": str(deps.context.run_id),
            "planning_profile": _planning_profile(
                replan.profile, planning.memory_context
            ).model_dump(mode="json"),
            "memory_context": planning.memory_context.model_dump(mode="json")
            if planning.memory_context
            else None,
            "planner_rounds": planning.planner_rounds,
            "weather_status": {
                day.isoformat(): status for day, status in planning.weather_status.items()
            },
            "replacement_slots": [
                slot.model_dump(mode="json")
                for day in candidate.days
                if day.day_number in days
                for slot in day.slots
            ],
        }, planning.compaction_summary

    async def _fallback_option(
        self,
        deps: TripWorkflowDeps,
        state: TripState,
        old: ItineraryDTO,
        body: ReportIncidentRequest,
        protected: set[str],
        days: set[int],
        profile: TripProfile,
    ) -> dict[str, Any] | None:
        candidate = _drop_affected_activities(old, set(body.affected_slot_ids), protected)
        if candidate is None:
            await _trace_option(deps, "fallback_not_applicable", None)
            return None
        try:
            validation = await _check_option(
                deps, old, candidate, body, protected, days, profile, {}
            )
        except ToolError:
            return None
        saved = state.itinerary or {}
        weather_status = saved.get("weather_status") or {}
        option = IncidentOption(
            option_id=uuid4(),
            itinerary=candidate,
            validation=validation,
            cost_delta_vnd=_cost_delta(old, validation),
            requires_booking_change=False,
            weather_status=weather_status,
        )
        await _trace_option(deps, "fallback_accepted", validation, status="success")
        return option.model_dump(mode="json") | {
            "run_id": str(deps.context.run_id),
            "planning_profile": saved.get("planning_profile"),
            "memory_context": saved.get("memory_context"),
            "planner_rounds": saved.get("planner_rounds") or 1,
            "weather_status": weather_status,
            "replacement_slots": [
                slot.model_dump(mode="json")
                for day in candidate.days
                if day.day_number in days
                for slot in day.slots
            ],
        }

    async def choose(
        self, user_id: str, trip_id: UUID, body: ChooseIncidentRequest
    ) -> TripResponse:
        destination, state, version = await self._read(user_id, trip_id)
        pending = state.pending_decision
        if (
            version != body.expected_version
            or pending is None
            or pending.kind != "incident"
            or pending.decision_id != str(body.decision_id)
            or pending.state_version != version
        ):
            raise HTTPException(409, "Incident decision is stale or missing")
        option = next(
            (item for item in pending.options if item.get("option_id") == str(body.option_id)), None
        )
        if option is None:
            raise HTTPException(422, "Unknown incident option")
        try:
            selected = IncidentOption.model_validate(
                {key: option[key] for key in IncidentOption.model_fields if key in option}
            )
        except (KeyError, ValidationError):
            raise HTTPException(409, "Incident option is incompatible") from None
        old = self._itinerary(state)
        protected = _protected_slots(state, old)
        days = {
            day.day_number
            for day in old.days
            if any(slot.slot_id in pending.affected_slot_ids for slot in day.slots)
        }
        if (
            selected.requires_booking_change
            or not selected.validation.is_valid
            or selected.itinerary.destination_id != destination
            or not _preserves_scope(old, selected.itinerary, protected, days)
        ):
            raise HTTPException(409, "Incident option no longer preserves trip constraints")
        stored = {
            "run_id": option["run_id"],
            "planning_profile": option.get("planning_profile"),
            "memory_context": option.get("memory_context"),
            "planner_rounds": option["planner_rounds"],
            "weather_status": option["weather_status"],
            "itinerary": selected.itinerary.model_dump(mode="json"),
            "validation": selected.validation.model_dump(mode="json"),
        }
        updated = state.model_copy(
            update={
                "itinerary": stored,
                "pending_decision": None,
                "review_round": 0,
                "review_reports": [],
                "active_slot_id": state.active_slot_id
                if state.active_slot_id in protected
                else None,
            }
        )
        events: list[TraceEvent] = []
        deps = self._deps(user_id, trip_id, destination, events)
        try:
            await save_checkpoint(
                deps,
                updated,
                expected_version=version,
                node="incident_choose",
                reason="after_side_effect",
            )
        except ToolError as error:
            raise HTTPException(
                {"conflict": 409, "not_found": 404, "invalid_data": 422}.get(error.code, 503),
                "Incident choice failed",
            ) from None
        finally:
            await self.planning._persist_trace_after_failure(events, user_id)
        return TripResponse.model_validate(await self.trips.get_trip(user_id, trip_id))
