from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.poi_catalog import read_restrictions
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.planning.contract import PlanningResult
from src.agentic.workflows.planning.graph import create_planner_agent
from src.agentic.workflows.trip.contract import TripWorkflowDeps
from src.agentic.workflows.trip.incident import run_incident_workflow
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
from src.shared.itinerary_dto import LODGING_ROLES, ItineraryDTO, SlotDTO, ValidationResult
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
        for index, slot in enumerate(day.slots):
            if slot.slot_id not in protected:
                continue
            matches = [i for i, item in enumerate(candidate.slots) if item == slot]
            if len(matches) != 1:
                return False
            # The preserved travel leg must still refer to the same predecessor POI.
            previous = day.slots[index - 1].poi_id if index else None
            new_index = matches[0]
            new_previous = candidate.slots[new_index - 1].poi_id if new_index else None
            if previous != new_previous:
                return False
    return all(slot.destination_id == old.destination_id for slot in _slots(new).values())


def _resolves_incident(old: ItineraryDTO, new: ItineraryDTO, body: ReportIncidentRequest) -> bool:
    affected = [_slots(old)[slot_id] for slot_id in body.affected_slot_ids]
    for day in old.days:
        affected_day = [slot for slot in affected if slot in day.slots]
        if not affected_day:
            continue
        candidate = next(item for item in new.days if item.day_number == day.day_number)
        for slot in affected_day:
            if any(
                (item.poi_id, item.start_time, item.end_time)
                == (slot.poi_id, slot.start_time, slot.end_time)
                for item in candidate.slots
            ):
                return False
            if body.incident_type == "poi_closed" and any(
                item.poi_id == slot.poi_id for item in candidate.slots
            ):
                return False
            if body.incident_type == "heavy_rain" and any(
                item.is_outdoor
                and item.start_time < slot.end_time
                and item.end_time > slot.start_time
                for item in candidate.slots
            ):
                return False
            if body.incident_type == "delay" and any(
                item.poi_id == slot.poi_id and item.start_time <= slot.start_time
                for item in candidate.slots
            ):
                return False
        if body.incident_type == "fatigue":

            def duration(slots: tuple[SlotDTO, ...]) -> float:
                return sum(
                    (
                        datetime.combine(date.min, item.end_time)
                        - datetime.combine(date.min, item.start_time)
                    ).total_seconds()
                    for item in slots
                    if item.slot_role not in LODGING_ROLES
                )

            old_walk = sum(item.walking_distance_m_from_prev or 0 for item in day.slots)
            new_walk = sum(item.walking_distance_m_from_prev or 0 for item in candidate.slots)
            if new_walk > old_walk or (
                duration(candidate.slots) >= duration(day.slots) and new_walk >= old_walk
            ):
                return False
    return True


class IncidentService:
    def __init__(self, db: AsyncSession, planning: TripPlanningService) -> None:
        self.db = db
        self.planning = planning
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
                        {key: item[key] for key in IncidentOption.model_fields}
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
        events: list[TraceEvent] = []
        deps = self._deps(user_id, trip_id, destination, events)

        async def generate(pending_version: int) -> PendingDecision:
            options: list[dict[str, Any]] = []
            signatures: set[tuple[Any, ...]] = set()
            failure: ToolError | None = None
            for strategy in (
                "Replace the affected activity with a suitable alternative.",
                "Reschedule the affected activity within the same day if feasible.",
                "Reduce activities or leave time for rest if feasible.",
            ):
                attempt_events: list[TraceEvent] = []
                try:
                    option = await self._generate_option(
                        deps, attempt_events, old, body, protected, days, replan, strategy
                    )
                except ToolError as error:
                    failure = error
                    continue
                finally:
                    events.extend(attempt_events)
                itinerary = ItineraryDTO.model_validate(option["itinerary"])
                signature = tuple(
                    (day.day_number, slot.poi_id, slot.start_time, slot.end_time)
                    for day in itinerary.days
                    for slot in day.slots
                )
                if signature not in signatures:
                    signatures.add(signature)
                    options.append(option)
            if not options:
                raise failure or ToolError("invalid_data", "incident_validator")
            return PendingDecision(
                decision_id=str(uuid4()),
                incident_type=body.incident_type,
                scope="affected_days",
                affected_slot_ids=body.affected_slot_ids,
                options=options,
                created_at=datetime.now(UTC),
                state_version=pending_version,
            )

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
    ) -> dict[str, Any]:
        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        try:
            runtime = create_agent_runtime(context=deps.context, session=self.db, trace_sink=buffer)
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
        )
        if any(day.status == "unavailable" for day in planning.daily_weather.values()) or any(
            event.event_type == "tool_call"
            and event.payload.tool_name in {"search_poi", "get_poi"}
            and event.payload.status != "success"
            for event in events
        ):
            raise ToolError("unavailable", "incident_provider")
        if not planning.validation.is_valid:
            raise ToolError("invalid_data", "incident_validator")
        for day in planning.itinerary.days:
            if day.day_number not in days:
                continue
            for slot in day.slots:
                locked = replan.full_locked_slots.get(slot.slot_id)
                if locked is not None and (slot.poi_id, slot.start_time, slot.end_time) != (
                    locked.poi_id,
                    locked.start_time,
                    locked.end_time,
                ):
                    raise ToolError("invalid_data", "incident_scope")
        planning = self.planning._restore_preserved_state(
            planning,
            full_preserved_days=replan.full_preserved_days,
            full_locked_slots=replan.full_locked_slots,
        )
        candidate = planning.itinerary
        if (
            candidate.trip_id != str(deps.context.trip_id)
            or not _preserves_scope(old, candidate, protected, days)
            or not _resolves_incident(old, candidate, body)
        ):
            raise ToolError("invalid_data", "incident_scope")
        registry = DestinationRegistry()
        validation = ItineraryValidator(
            restrictions=list(read_restrictions(registry, old.destination_id)),
            weather_forecasts=planning.facts.weather if planning.facts else {},
            destination_registry=registry,
        ).validate(candidate, replan.profile)
        if not validation.is_valid:
            raise ToolError("invalid_data", "incident_validator")
        option = IncidentOption(
            option_id=uuid4(),
            itinerary=candidate,
            validation=validation,
            cost_delta_vnd=_cost_delta(old, validation),
            requires_booking_change=False,
        )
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
                {key: option[key] for key in IncidentOption.model_fields}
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
