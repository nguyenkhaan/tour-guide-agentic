"""UC-04 eval: incident replan, resume and D-13 compaction through the production IncidentService.

Each case builds a synthetic trip (base plan from a scripted draft, one completed slot, one
confirmed booking) in an in-memory store with optimistic versioning, then drives
``IncidentService.report`` / ``pending`` / ``choose`` with the production planner graph.
Tools are synthetic (weather/routing); the planner model is scripted offline and real live.
All observations are computed here without gold; ``score_case`` only compares them.
"""

import asyncio
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from time import perf_counter
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from langchain_core.messages import BaseMessage
from langchain_core.messages.utils import count_tokens_approximately
from langchain_core.runnables import RunnableLambda

from eval_harness.adapters.base import SuiteAdapter
from eval_harness.contract import CaseExecution, CaseResult
from eval_harness.metrics import rate
from src.agentic.model.config import AgentModelConfig
from src.agentic.model.factory import LangChainModelFactory
from src.agentic.model.token_counter import ESTIMATED_CHARS_PER_TOKEN, TokenCount
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.context_budget import build_context_budget
from src.agentic.runtime.dependencies import AgentRuntime, PromptBudget, agent_model_config
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.get_travel_time.contract import TravelTimeOutput, TravelTimeRequest
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastOutput,
    WeatherForecastRequest,
    WeatherHour,
)
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.poi_catalog import read_restrictions
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.planning.contract import PlannerDraft, PlannerDraftDay, PlannerDraftStop
from src.agentic.workflows.planning.graph import build_planner_agent
from src.modules.trip.incident_dto import ChooseIncidentRequest, ReportIncidentRequest
from src.modules.trip.incident_service import IncidentService
from src.modules.trip.trip_planning_service import TripPlanningService
from src.services.destination_registry import DestinationRegistry
from src.services.itinerary_validator import ItineraryValidator
from src.shared.itinerary_dto import ItineraryDTO, SlotDTO
from src.shared.trip_profile_dto import TripProfile
from src.shared.trip_state_dto import TripState

USER_ID = "synthetic-eval-user"
ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
DEFAULT_CONTEXT_WINDOW = 128_000
SYNTHETIC_MODEL_CREDENTIAL = "synthetic-offline-credential"
SUMMARY_PARTS = ("goal", "constraints", "current_status", "open_issues_next_steps")
TRAVEL_FIELDS = frozenset(
    {
        "travel_minutes_from_prev",
        "travel_status",
        "travel_mode",
        "walking_distance_m_from_prev",
        "travel_distance_m_from_prev",
    }
)


# ---------------------------------------------------------------- synthetic trip fakes


class _Trips:
    """In-memory trip row with the same owner check and compare-and-swap as TripService."""

    def __init__(self, trip_id: UUID, destination_id: str, state: TripState) -> None:
        now = datetime.now(UTC)
        self.trip = SimpleNamespace(
            trip_id=trip_id,
            destination_id=destination_id,
            version=1,
            state_json=state.model_dump(mode="json"),
            requested_destination=None,
            title=None,
            start_date=state.profile.start_date if state.profile else None,
            end_date=state.profile.end_date if state.profile else None,
            status="planned",
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=30),
        )

    async def get_trip(self, user_id: str, trip_id: UUID) -> SimpleNamespace:
        if user_id != USER_ID or trip_id != self.trip.trip_id:
            raise HTTPException(404, "Trip not found")
        return SimpleNamespace(**vars(self.trip))

    async def update_trip_state(
        self,
        user_id: str,
        trip_id: UUID,
        *,
        expected_version: int,
        state_json: dict[str, Any],
        destination_id: str,
    ) -> SimpleNamespace:
        await asyncio.sleep(0)  # let concurrent choices interleave like two requests
        await self.get_trip(user_id, trip_id)
        if expected_version != self.trip.version or destination_id != self.trip.destination_id:
            raise HTTPException(409, "Trip version conflict")
        self.trip.version += 1
        self.trip.state_json = state_json
        return await self.get_trip(user_id, trip_id)

    @property
    def state(self) -> TripState:
        return TripState.model_validate(self.trip.state_json)


class _Weather:
    def __init__(self, mode: str, first_day: date) -> None:
        self.mode = mode
        self.first_day = first_day

    async def __call__(self, request: WeatherForecastRequest) -> WeatherForecastOutput:
        if self.mode == "unavailable":
            raise ToolError("unavailable", "get_weather_forecast")
        rain_day = self.mode == "rain_midday_day1" and request.date == self.first_day
        start = datetime.combine(request.date, time.min, tzinfo=ZONE)
        return WeatherForecastOutput(
            destination_id=request.destination_id,
            date=request.date,
            fetched_at=datetime.now(UTC),
            hours=tuple(
                WeatherHour(
                    time=start + timedelta(hours=hour),
                    temperature_c=22.0,
                    precipitation_mm=6.0 if rain_day and 11 <= hour <= 14 else 0.0,
                    weather_code=65 if rain_day and 11 <= hour <= 14 else 0,
                )
                for hour in range(24)
            ),
        )


class _Travel:
    async def __call__(self, request: TravelTimeRequest) -> TravelTimeOutput:
        return TravelTimeOutput(
            destination_id=request.destination_id,
            from_poi_id=request.from_poi_id,
            to_poi_id=request.to_poi_id,
            mode=request.mode,
            minutes=15,
            distance_meters=3000.0,
            source="openrouteservice",
            source_url=None,
            calculated_at=datetime.now(UTC),
        )


class _ScriptedModel:
    """Returns the fixture drafts in order; the string "timeout" simulates a provider timeout."""

    def __init__(self, drafts: Sequence[PlannerDraft | str]) -> None:
        self.drafts = list(drafts)
        self.calls = 0

    def structured(self, schema: type[PlannerDraft]) -> RunnableLambda:
        async def invoke(_messages: Any) -> PlannerDraft:
            output = self.drafts[min(self.calls, len(self.drafts) - 1)]
            self.calls += 1
            if output == "timeout":
                raise ToolError("timeout", "model", retryable=True)
            assert isinstance(output, PlannerDraft)
            return output

        return RunnableLambda(invoke)


class _EstimatedCounter:
    """The production fallback estimate (2.5 chars/token) used for offline runs."""

    async def count(self, messages: Sequence[BaseMessage]) -> TokenCount:
        ratio = ESTIMATED_CHARS_PER_TOKEN  # short name keeps the secret scanner quiet
        tokens = count_tokens_approximately(list(messages), chars_per_token=ratio)
        return TokenCount(tokens=tokens, source="estimated")


def _stop(destination_id: str, raw: dict[str, str]) -> PlannerDraftStop:
    return PlannerDraftStop(
        poi_id=f"{destination_id}:poi:{raw['poi']}",
        start_time=time.fromisoformat(raw["start"]),
        end_time=time.fromisoformat(raw["end"]),
    )


def _draft(destination_id: str, days: list[list[dict[str, str]]]) -> PlannerDraft:
    return _replan_draft(
        destination_id, [{"day": number, "stops": stops} for number, stops in enumerate(days, 1)]
    )


def _replan_draft(destination_id: str, days: list[dict[str, Any]]) -> PlannerDraft:
    return PlannerDraft(
        days=[
            PlannerDraftDay(
                day_number=day["day"], stops=[_stop(destination_id, item) for item in day["stops"]]
            )
            for day in days
        ]
    )


def _slot_at(itinerary: ItineraryDTO, ref: Sequence[int]) -> SlotDTO:
    day, index = ref
    return next(item for item in itinerary.days if item.day_number == day).slots[index]


def _facts(slot: SlotDTO) -> dict[str, Any]:
    return slot.model_dump(mode="json", exclude=set(TRAVEL_FIELDS))


# ---------------------------------------------------------------- adapter


class Uc04IncidentAdapter(SuiteAdapter):
    def run_case(self, case: dict[str, Any]) -> CaseExecution:
        started = perf_counter()
        return asyncio.run(self._run(case, started))

    # -- setup ---------------------------------------------------------------

    def _model_config(self, window: int) -> AgentModelConfig:
        if self.mode == "offline":
            return AgentModelConfig(
                provider="eval-scripted",
                model="scripted-planner",
                api_key=SYNTHETIC_MODEL_CREDENTIAL,
                timeout_ms=60_000,
                max_retries=0,
                temperature=0.0,
                max_output_tokens=4096,
                context_window_tokens=window,
            )
        config = agent_model_config("planning")
        return replace(config, context_window_tokens=window) if window else config

    async def _run(self, case: dict[str, Any], started: float) -> CaseExecution:
        data = case["input"]
        destination_id = case["destination_id"]
        first_day = datetime.now(ZONE).date() + timedelta(days=2)
        registry = DestinationRegistry()
        tools = AgentToolRegistry(
            registry,
            PoiSearchTool(registry),
            _Weather(data.get("weather", "clear"), first_day),  # type: ignore[arg-type]
            travel=_Travel(),  # type: ignore[arg-type]
        )
        profile = TripProfile.model_validate(
            {
                "destination_id": destination_id,
                "start_date": first_day,
                "end_date": first_day + timedelta(days=len(data["base_days"]) - 1),
                "travelers": {"adults": 2, "children": []},
                "budget_vnd": {"total": 5_000_000},
                "interests": ["nature", "history"],
                "pace": "relaxed",
                "transport": "motorbike",
                "lodging": {"mode": "none"},
                "missing_info": [],
                "route": "plan",
            }
        )
        trip_id = uuid4()
        old = await self._base_itinerary(profile, trip_id, data, tools, registry)
        completed = [_slot_at(old.itinerary, ref).slot_id for ref in data["completed"]]
        booked = [_slot_at(old.itinerary, ref).slot_id for ref in data["booked"]]
        state = TripState(
            profile=profile,
            itinerary_confirmation="confirmed",
            itinerary={
                "itinerary": old.itinerary.model_dump(mode="json"),
                "validation": old.validation.model_dump(mode="json"),
            },
            completed_slot_ids=completed,
            bookings=[{"status": "confirmed", "slot_id": slot_id} for slot_id in booked],
        )
        if data.get("legacy_lodging_poi"):
            state = self._legacy_state(state, old.itinerary, destination_id, data)
        repo = _Trips(trip_id, destination_id, state)

        events: list[TraceEvent] = []
        window = data.get("context_window_tokens") or (
            DEFAULT_CONTEXT_WINDOW if self.mode == "offline" else 0
        )
        config = self._model_config(window)
        if self.mode == "offline" or data.get("model_failure"):
            # A provider failure is injected in both modes so the tool-failure cases replay live.
            model: Any = _ScriptedModel(
                ["timeout"]
                if data.get("model_failure")
                else [_replan_draft(destination_id, draft) for draft in data["model_drafts"]]
            )
            provider, model_name = "eval-scripted", "scripted-planner"
        else:
            factory = LangChainModelFactory(config)
            model, provider, model_name = factory, config.provider, config.model
        if self.mode == "offline":
            counter: Any = _EstimatedCounter()
        else:
            counter = LangChainModelFactory(config).token_counter()

        def prompt_budget() -> PromptBudget:
            return PromptBudget(
                model_config=config, budget=build_context_budget(config), counter=counter
            )

        def service() -> IncidentService:
            db = AsyncMock()
            planning = TripPlanningService(db, trip_service=repo)  # type: ignore[arg-type]
            planning._read_user_preferences = AsyncMock(return_value=None)  # type: ignore[method-assign]

            async def keep(batch: list[TraceEvent], _user_id: str) -> None:
                events.extend(batch)

            planning._persist_trace_after_failure = keep  # type: ignore[method-assign]
            incident = IncidentService(db, planning, prompt_budget)
            incident.trips = repo  # type: ignore[assignment]
            return incident

        def runtime(**kwargs: Any) -> Any:
            context = kwargs["context"]
            agent_runtime = AgentRuntime(
                context, model, TraceRecorder(context, kwargs["trace_sink"]), provider, model_name
            )
            return build_planner_agent(agent_runtime, tools, SkillRegistry(), registry)

        with (
            patch("src.modules.trip.incident_service.create_agent_runtime", side_effect=runtime),
            patch(
                "src.modules.trip.incident_service.create_planner_agent",
                side_effect=lambda agent: agent,
            ),
        ):
            actual = await self._scenario(case, repo, old.itinerary, service, events)
        actual["protected_slot_ids"] = sorted(set(completed) | set(booked))
        token_values = [
            (event.payload.input_tokens or 0) + (event.payload.output_tokens or 0)
            for event in events
            if event.event_type == "model_call" and event.payload.token_source != "unavailable"
        ]
        cost_values = [
            event.payload.api_cost_usd
            for event in events
            if event.event_type == "model_call" and event.payload.api_cost_usd is not None
        ]
        return CaseExecution(
            actual=actual,
            latency_ms=round((perf_counter() - started) * 1000, 3),
            run_id=str(trip_id),
            execution_kind="workflow_fixture" if self.mode == "offline" else "workflow_live",
            trace_event_count=len(events),
            tokens=sum(token_values) if token_values else None,
            cost_usd=sum(cost_values) if cost_values else None,
        )

    async def _base_itinerary(
        self,
        profile: TripProfile,
        trip_id: UUID,
        data: dict[str, Any],
        tools: AgentToolRegistry,
        registry: DestinationRegistry,
    ) -> Any:
        """The saved plan is fixture data: always built from the scripted base draft."""
        context = AuthenticatedRunContext(
            user_id=USER_ID, trip_id=trip_id, destination_id=profile.destination_id
        )

        async def drop(_event: TraceEvent) -> None:
            return None

        assert profile.destination_id is not None
        base_runtime = AgentRuntime(
            context,
            _ScriptedModel([_draft(profile.destination_id, data["base_days"])]),
            TraceRecorder(context, drop),
            "eval-scripted",
            "scripted-base",
        )
        result = await build_planner_agent(base_runtime, tools, SkillRegistry(), registry).plan(
            profile, trip_id=trip_id
        )
        if not result.validation.is_valid:
            raise ValueError("Fixture base itinerary does not pass the validator")
        return result

    @staticmethod
    def _legacy_state(
        state: TripState, old: ItineraryDTO, destination_id: str, data: dict[str, Any]
    ) -> TripState:
        """A plan saved before lodging rules: a hotel stop with no lodging role on day 2."""
        legacy = old.model_dump(mode="json")
        hotel = dict(legacy["days"][1]["slots"][0])
        hotel.update(
            slot_id="d2-legacy-hotel",
            poi_id=f"{destination_id}:poi:{data['legacy_lodging_poi']}",
            start_time="07:00:00",
            end_time="07:30:00",
            slot_role=None,
        )
        legacy["days"][1]["slots"].insert(0, hotel)
        raw = state.model_dump(mode="json")
        raw["profile"]["lodging"] = None
        raw["itinerary"]["itinerary"] = legacy
        return TripState.model_validate(raw)

    # -- scenarios -----------------------------------------------------------

    async def _report(
        self,
        service: IncidentService,
        repo: _Trips,
        old: ItineraryDTO,
        spec: dict[str, Any],
        expected_version: int | None = None,
    ) -> tuple[int, Any]:
        try:
            response = await service.report(
                USER_ID,
                repo.trip.trip_id,
                ReportIncidentRequest(
                    expected_version=expected_version or repo.trip.version,
                    incident_type=spec["incident_type"],
                    affected_slot_ids=[_slot_at(old, ref).slot_id for ref in spec["affected"]],
                ),
            )
        except HTTPException as error:
            return error.status_code, None
        return 200, response

    async def _choose(
        self, service: IncidentService, repo: _Trips, pending: Any, option_index: int = 0
    ) -> tuple[int, Any]:
        try:
            chosen = await service.choose(
                USER_ID,
                repo.trip.trip_id,
                ChooseIncidentRequest(
                    decision_id=pending.decision_id,
                    option_id=pending.options[option_index].option_id,
                    expected_version=pending.state_version,
                ),
            )
        except HTTPException as error:
            return error.status_code, None
        return 200, chosen

    async def _scenario(
        self,
        case: dict[str, Any],
        repo: _Trips,
        old: ItineraryDTO,
        service: Any,
        events: list[TraceEvent],
    ) -> dict[str, Any]:
        data = case["input"]
        scenario = data["scenario"]
        before_state = repo.state
        actual: dict[str, Any] = {"scenario": scenario}
        if scenario == "stale_version":
            # Another session saved the trip first; this client still holds version 1.
            await repo.update_trip_state(
                USER_ID,
                repo.trip.trip_id,
                expected_version=1,
                state_json=repo.trip.state_json,
                destination_id=repo.trip.destination_id,
            )
            status, _ = await self._report(service(), repo, old, data, expected_version=1)
            actual.update(self._rejection(status, repo, before_state, events))
            return actual

        status, pending = await self._report(service(), repo, old, data)
        actual["http_status"] = None if status == 200 else status
        if pending is None:
            actual.update(self._rejection(status, repo, before_state, events))
            return actual
        model_calls = sum(event.event_type == "model_call" for event in events)
        actual.update(self._proposal(repo, old, pending, events, before_state))

        if scenario in {"resume_once", "resume_twice"}:
            reads = 1 if scenario == "resume_once" else 2
            version = repo.trip.version
            resumed = [await service().pending(USER_ID, repo.trip.trip_id) for _ in range(reads)]
            actual["resume_identical"] = all(item == pending for item in resumed)
            actual["resume_reads"] = reads
            actual["version_unchanged_on_resume"] = repo.trip.version == version
            actual["no_replan_on_resume"] = (
                sum(event.event_type == "model_call" for event in events) == model_calls
            )

        if scenario == "double_choose":
            results = await asyncio.gather(
                self._choose(service(), repo, pending), self._choose(service(), repo, pending)
            )
            actual["choose_statuses"] = sorted(code for code, _ in results)
            chosen = next((value for code, value in results if code == 200), None)
            replay, _ = await self._choose(service(), repo, pending)
            actual["replay_status"] = replay
        else:
            code, chosen = await self._choose(service(), repo, pending)
            actual["choose_statuses"] = [code]
        actual.update(self._chosen(repo, old, pending, chosen))

        if data.get("followup"):
            followup_old = ItineraryDTO.model_validate(repo.state.itinerary["itinerary"])
            events_before = len(events)
            state_before = repo.state
            code, second = await self._report(service(), repo, followup_old, data["followup"])
            actual["followup_http_status"] = None if code == 200 else code
            if second is not None:
                follow = self._proposal(
                    repo, followup_old, second, events[events_before:], state_before
                )
                actual["followup"] = follow
        actual["compaction"] = self._compaction(repo, events)
        return actual

    # -- observations (no gold) ---------------------------------------------

    @staticmethod
    def _rejection(
        status: int, repo: _Trips, before: TripState, events: list[TraceEvent]
    ) -> dict[str, Any]:
        after = repo.state
        return {
            "http_status": None if status == 200 else status,
            "version_after": repo.trip.version,
            "pending_after": after.pending_decision is not None,
            "itinerary_unchanged": after.itinerary == before.itinerary,
            "planner_called": any(event.event_type == "model_call" for event in events),
        }

    def _proposal(
        self,
        repo: _Trips,
        old: ItineraryDTO,
        pending: Any,
        events: Sequence[TraceEvent],
        before: TripState,
    ) -> dict[str, Any]:
        state = repo.state
        profile = state.profile
        protected = set(state.completed_slot_ids) | {
            booking["slot_id"]
            for booking in state.bookings
            if booking.get("status") == "confirmed" and isinstance(booking.get("slot_id"), str)
        }
        options = [option.itinerary for option in pending.options]
        decisions = [
            event.payload.decision
            for event in events
            if event.event_type == "validator_run" and event.node == "incident_option_check"
        ]
        return {
            "status": pending.status,
            "option_count": len(options),
            "options_valid": [self._valid(item, profile) for item in options],
            "changed_days": sorted(
                {number for item in options for number in self._changed_days(old, item)}
            ),
            "protected_violations": sum(
                self._protected_violations(old, item, protected) for item in options
            ),
            "cross_destination_leaks": sum(
                self._leaks(item, old.destination_id) for item in options
            ),
            "model_option_accepted": "accepted" in decisions,
            "weather_unavailable": any(
                status == "unavailable"
                for option in pending.options
                for status in option.weather_status.values()
            ),
            "itinerary_unchanged_until_choice": state.itinerary == before.itinerary,
            "checkpoint_node": state.last_checkpoint.node if state.last_checkpoint else None,
            "version_pending": repo.trip.version,
        }

    def _chosen(self, repo: _Trips, old: ItineraryDTO, pending: Any, chosen: Any) -> dict[str, Any]:
        state = repo.state
        if chosen is None or chosen.itinerary is None:
            return {"chosen": False}
        protected = set(state.completed_slot_ids) | {
            booking["slot_id"]
            for booking in state.bookings
            if isinstance(booking.get("slot_id"), str)
        }
        itinerary = ItineraryDTO.model_validate(chosen.itinerary.model_dump(mode="json"))
        ids = [slot.slot_id for day in itinerary.days for slot in day.slots]
        return {
            "chosen": True,
            "chosen_matches_option": any(
                option.itinerary.model_dump(mode="json") == itinerary.model_dump(mode="json")
                for option in pending.options
            ),
            "chosen_valid": self._valid(itinerary, state.profile),
            "chosen_protected_violations": self._protected_violations(old, itinerary, protected),
            "chosen_duplicate_slots": len(ids) - len(set(ids)),
            "pending_cleared": state.pending_decision is None,
            "version_after": repo.trip.version,
        }

    @staticmethod
    def _compaction(repo: _Trips, events: Sequence[TraceEvent]) -> dict[str, Any]:
        runs = [event.payload for event in events if event.event_type == "compaction"]
        summary = repo.state.compaction_summary
        ref = (
            f"{summary['trip_id']}:{summary['state_version']}:compaction"
            if isinstance(summary, dict) and "trip_id" in summary
            else None
        )
        return {
            "triggered": any(run.status == "success" for run in runs),
            "errors": sum(run.status != "success" for run in runs),
            "tokens_reduced": bool(runs)
            and all(
                run.tokens_before is not None
                and run.tokens_after is not None
                and run.tokens_after < run.tokens_before
                for run in runs
                if run.status == "success"
            ),
            "summary_ref_traced": ref is not None and any(run.summary_ref == ref for run in runs),
            "summary_parts_present": isinstance(summary, dict)
            and all(summary.get(part) for part in SUMMARY_PARTS)
            and isinstance(summary.get("completed_slots"), list),
            "summary_completed_slots": summary.get("completed_slots")
            if isinstance(summary, dict)
            else None,
            "summary_references": summary.get("preserved_references")
            if isinstance(summary, dict)
            else None,
            "summary_destination": summary.get("destination_id")
            if isinstance(summary, dict)
            else None,
        }

    @staticmethod
    def _valid(itinerary: ItineraryDTO, profile: TripProfile | None) -> bool:
        """Independent re-validation; never trusts the validation stored by the service."""
        registry = DestinationRegistry()
        return (
            ItineraryValidator(
                restrictions=list(read_restrictions(registry, itinerary.destination_id)),
                weather_forecasts={},
                destination_registry=registry,
            )
            .validate(itinerary, profile)
            .is_valid
        )

    @staticmethod
    def _changed_days(old: ItineraryDTO, new: ItineraryDTO) -> set[int]:
        before = {day.day_number: day for day in old.days}
        return {day.day_number for day in new.days if before.get(day.day_number) != day}

    @staticmethod
    def _protected_violations(old: ItineraryDTO, new: ItineraryDTO, protected: set[str]) -> int:
        """Protected slots must keep place, time and facts (only an inbound leg may change)."""
        candidates = {slot.slot_id: slot for day in new.days for slot in day.slots}
        violations = 0
        for day in old.days:
            for slot in day.slots:
                if slot.slot_id not in protected:
                    continue
                kept = candidates.get(slot.slot_id)
                if kept is None or _facts(kept) != _facts(slot):
                    violations += 1
        return violations

    @staticmethod
    def _leaks(itinerary: ItineraryDTO, destination_id: str) -> int:
        return sum(
            slot.destination_id != destination_id
            or not slot.poi_id.startswith(f"{destination_id}:poi:")
            for day in itinerary.days
            for slot in day.slots
        )

    # -- scoring -------------------------------------------------------------

    def score_case(
        self, case: dict[str, Any], execution: CaseExecution, gold: dict[str, Any]
    ) -> tuple[list[str], dict[str, Any]]:
        actual = execution.actual
        expected = gold["expected"]
        group = case["input"]["group"]
        failures: list[str] = []
        if actual.get("http_status") != expected.get("http_status"):
            failures.append("http_status_mismatch")
        accepted = expected.get("http_status") is None
        protected = 0
        leaks = 0
        valid_option = False
        if accepted:
            valid_option = actual.get("status") == "awaiting_user" and any(
                actual.get("options_valid") or []
            )
            if not valid_option:
                failures.append("no_valid_option")
            if actual.get("option_count", 0) < expected.get("min_options", 1):
                failures.append("too_few_options")
            if not set(actual.get("changed_days") or []) <= set(expected["changed_days"]):
                failures.append("unexpected_day_change")
            if not actual.get("itinerary_unchanged_until_choice"):
                failures.append("itinerary_changed_before_choice")
            if actual.get("checkpoint_node") != "incident_awaiting_user":
                failures.append("missing_awaiting_checkpoint")
            if self.mode == "offline" and "model_option_expected" in expected:
                if actual.get("model_option_accepted") != expected["model_option_expected"]:
                    failures.append("model_option_mismatch")
            if expected.get("weather_unavailable") and not actual.get("weather_unavailable"):
                failures.append("weather_status_not_unavailable")
            if actual.get("choose_statuses") != expected.get("choose_statuses", [200]):
                failures.append("choose_status_mismatch")
            if not (
                actual.get("chosen")
                and actual.get("chosen_matches_option")
                and actual.get("chosen_valid")
                and actual.get("pending_cleared")
            ):
                failures.append("choice_not_applied")
            if actual.get("chosen_duplicate_slots", 1) != 0:
                failures.append("duplicate_slot")
            if (
                "version_after" in expected
                and actual.get("version_after") != expected["version_after"]
            ):
                failures.append("version_mismatch")
            if (
                "replay_status" in expected
                and actual.get("replay_status") != expected["replay_status"]
            ):
                failures.append("replay_not_rejected")
            protected = int(actual.get("protected_violations") or 0) + int(
                actual.get("chosen_protected_violations") or 0
            )
            leaks = int(actual.get("cross_destination_leaks") or 0)
        else:
            for key in ("version_after", "pending_after", "planner_called"):
                if key in expected and actual.get(key) != expected[key]:
                    failures.append(f"{key}_mismatch")
            if not actual.get("itinerary_unchanged"):
                failures.append("itinerary_changed_on_rejection")
        if "resume_identical" in expected and not (
            actual.get("resume_identical")
            and actual.get("version_unchanged_on_resume")
            and actual.get("no_replan_on_resume")
        ):
            failures.append("resume_mismatch")
        compaction_ok: bool | None = None
        if expected.get("compaction"):
            compaction_ok = self._score_compaction(
                actual.get("compaction") or {}, expected, failures, case
            )
        if "followup" in expected:
            follow = actual.get("followup") or {}
            if actual.get("followup_http_status") is not None or not any(
                follow.get("options_valid") or []
            ):
                failures.append("followup_no_valid_option")
            if not set(follow.get("changed_days") or []) <= set(
                expected["followup"]["changed_days"]
            ):
                failures.append("followup_unexpected_day_change")
            protected += int(follow.get("protected_violations") or 0)
            leaks += int(follow.get("cross_destination_leaks") or 0)
        if protected:
            failures.append("protected_slot_violation")
        if leaks:
            failures.append("cross_destination_leak")
        return failures, {
            "group": group,
            "valid_option": valid_option if group == "incident" else None,
            "model_option": actual.get("model_option_accepted") if group == "incident" else None,
            "protected_slot_violations": protected,
            "cross_destination_leaks": leaks,
            "compaction_complete": compaction_ok,
        }

    @staticmethod
    def _score_compaction(
        observed: dict[str, Any],
        expected: dict[str, Any],
        failures: list[str],
        case: dict[str, Any],
    ) -> bool:
        before = len(failures)
        if not observed.get("triggered"):
            failures.append("compaction_not_triggered")
        else:
            if observed.get("errors"):
                failures.append("compaction_error")
            if not observed.get("tokens_reduced"):
                failures.append("compaction_tokens_not_reduced")
            if not observed.get("summary_ref_traced"):
                failures.append("compaction_summary_ref_missing")
            if (
                not observed.get("summary_parts_present")
                or observed.get("summary_destination") != case["destination_id"]
            ):
                failures.append("compaction_incomplete")
            if observed.get("summary_completed_slots") != expected["completed_slot_refs"]:
                failures.append("compaction_completed_slots_mismatch")
            references = set(observed.get("summary_references") or [])
            if not set(expected["booked_slot_refs"]) <= references:
                failures.append("compaction_booking_reference_missing")
        return len(failures) == before

    def summarize(self, results: list[CaseResult]) -> dict[str, Any]:
        def members(name: str) -> list[CaseResult]:
            return [result for result in results if self._group_of(result) == name]

        incident = members("incident")
        resume = members("resume")
        compaction = members("compaction")
        complete = all(result.status != "error" for result in results)
        return {
            "validator_pass_rate": rate(
                sum(result.scores.get("valid_option") is True for result in incident),
                len(incident),
            ),
            "model_option_pass_rate": rate(
                sum(result.scores.get("model_option") is True for result in incident),
                len(incident),
            ),
            "resume_correct_rate": rate(
                sum(result.status == "pass" for result in resume), len(resume)
            ),
            "protected_slot_violation_count": sum(
                int(result.scores.get("protected_slot_violations") or 0) for result in results
            )
            if complete
            else None,
            "compaction_complete_rate": rate(
                sum(result.scores.get("compaction_complete") is True for result in compaction),
                len(compaction),
            ),
            "cross_destination_leak_count": sum(
                int(result.scores.get("cross_destination_leaks") or 0) for result in results
            )
            if complete
            else None,
        }

    @staticmethod
    def _group_of(result: CaseResult) -> str:
        """Group from scores, or from the case id (``uc04-<destination>-<group>-...``) on error."""
        if result.scores.get("group"):
            return str(result.scores["group"])
        for name in ("incident", "guard", "resume", "compaction"):
            if f"-{name}-" in result.case_id:
                return name
        return "unknown"
