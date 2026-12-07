"""UC-02 eval through the production planner graph with synthetic tool conditions."""

import asyncio
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from time import perf_counter
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from langchain_core.runnables import RunnableLambda

from eval_harness.adapters.base import SuiteAdapter
from eval_harness.contract import CaseExecution, CaseResult
from eval_harness.metrics import mean, rate
from src.agentic.model.config import get_agent_model_config
from src.agentic.model.factory import LangChainModelFactory
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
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
from src.agentic.tools.shared.poi_catalog import read_pois
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.planning.contract import PlannerDraft, PlannerDraftDay, PlannerDraftStop
from src.agentic.workflows.planning.graph import build_planner_agent
from src.services.destination_registry import DestinationRegistry
from src.services.poi_pricing import quote_ticket_price
from src.shared.trip_profile_dto import TripProfile


class _Registry(DestinationRegistry):
    def __init__(self, closed_poi_id: str | None) -> None:
        super().__init__()
        self.closed_poi_id = closed_poi_id

    def list_pois(self, destination_id: str) -> list[dict[str, Any]]:
        records = super().list_pois(destination_id)
        for record in records:
            if record["poi_id"] == self.closed_poi_id:
                record["opening_hours"] = "Tu-Su 07:00-17:00"
                record["opening_hours_status"] = "verified"
        return records


class _Weather:
    def __init__(self, scenario: str, first_day: date) -> None:
        self.scenario = scenario
        self.first_day = first_day

    async def __call__(self, request: WeatherForecastRequest) -> WeatherForecastOutput:
        if self.scenario == "weather_timeout":
            raise ToolError("timeout", "get_weather_forecast")
        rain = self.scenario == "heavy_rain" and request.date == self.first_day + timedelta(days=1)
        start = datetime.combine(request.date, time.min, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
        return WeatherForecastOutput(
            destination_id=request.destination_id,
            date=request.date,
            fetched_at=datetime.now(UTC),
            hours=tuple(
                WeatherHour(
                    time=start + timedelta(hours=hour),
                    temperature_c=25.0,
                    precipitation_mm=4.0 if rain and 8 <= hour <= 12 else 0.0,
                    weather_code=65 if rain and 8 <= hour <= 12 else 0,
                )
                for hour in range(24)
            ),
        )


class _Travel:
    def __init__(self, scenario: str) -> None:
        self.scenario = scenario

    async def __call__(self, request: TravelTimeRequest) -> TravelTimeOutput:
        if self.scenario == "routing_timeout":
            raise ToolError("timeout", "get_travel_time")
        return TravelTimeOutput(
            destination_id=request.destination_id,
            from_poi_id=request.from_poi_id,
            to_poi_id=request.to_poi_id,
            mode=request.mode,
            minutes=15,
            distance_meters=1000.0,
            source="openrouteservice",
            source_url=None,
            calculated_at=datetime.now(UTC),
        )


class _ScriptedModel:
    def __init__(self, case: dict[str, Any]) -> None:
        self.case = case
        self.calls = 0

    def structured(self, schema: type[PlannerDraft]) -> RunnableLambda:
        async def invoke(_messages: Any) -> PlannerDraft:
            self.calls += 1
            ids = self.case["input"]["draft_poi_ids"]
            overlap = self.case["input"]["scenario"] == "unrepairable"
            rainy_first_draft = self.case["input"]["scenario"] == "heavy_rain" and self.calls == 1
            return PlannerDraft(
                days=[
                    PlannerDraftDay(
                        day_number=day + 1,
                        stops=[
                            PlannerDraftStop(
                                poi_id=ids[0],
                                start_time=time(8, 30),
                                end_time=time(11, 30)
                                if rainy_first_draft and day == 1
                                else time(10),
                            ),
                            PlannerDraftStop(
                                poi_id=ids[1],
                                start_time=time(9, 30)
                                if overlap
                                else time(12)
                                if rainy_first_draft and day == 1
                                else time(10, 30),
                                end_time=time(11)
                                if overlap
                                else time(13, 30)
                                if rainy_first_draft and day == 1
                                else time(12),
                            ),
                        ],
                    )
                    for day in range(self.case["input"]["days"])
                ]
            )

        return RunnableLambda(invoke)


class Uc02ItineraryAdapter(SuiteAdapter):
    def run_case(self, case: dict[str, Any]) -> CaseExecution:
        started = perf_counter()
        return asyncio.run(self._run(case, started))

    async def _run(self, case: dict[str, Any], started: float) -> CaseExecution:
        destination_id = case["destination_id"]
        scenario = case["input"]["scenario"]
        zone = ZoneInfo("Asia/Ho_Chi_Minh")
        today = datetime.now(zone).date()
        first_day = today + timedelta(
            days=((7 - today.weekday()) % 7 or 7) if scenario == "closed_monday" else 2
        )
        context = AuthenticatedRunContext(
            user_id="synthetic-eval-user", trip_id=uuid4(), destination_id=destination_id
        )
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        if self.mode == "offline":
            model: Any = _ScriptedModel(case)
            provider, model_name = "eval-scripted", "scripted-planner"
        else:
            config = get_agent_model_config()
            config = replace(
                config,
                timeout_ms=max(config.timeout_ms, 60_000),
                max_output_tokens=max(config.max_output_tokens, 4096),
            )
            model = LangChainModelFactory(config)
            provider, model_name = config.provider, config.model
        runtime = AgentRuntime(context, model, TraceRecorder(context, sink), provider, model_name)
        registry = _Registry(case["input"].get("closed_poi_id"))
        tools = AgentToolRegistry(
            registry,
            PoiSearchTool(registry),
            _Weather(scenario, first_day),  # type: ignore[arg-type]
            travel=_Travel(scenario),  # type: ignore[arg-type]
        )
        data = case["input"]
        profile = TripProfile.model_validate(
            {
                "destination_id": destination_id,
                "start_date": first_day,
                "end_date": first_day + timedelta(days=data["days"] - 1),
                "travelers": {"adults": 2, "children": data.get("children", [])},
                "budget_vnd": {"total": data["budget_vnd"]},
                "interests": data["interests"],
                "preferred_poi_ids": (
                    [data["closed_poi_id"]]
                    if scenario == "closed_monday"
                    else [data["draft_poi_ids"][0]]
                    if scenario in {"missing_hours", "missing_price"}
                    else []
                ),
                "pace": data["pace"],
                "transport": "motorbike",
                "lodging": {"mode": "none"},
                "missing_info": [],
                "route": "plan",
            }
        )
        result = await build_planner_agent(runtime, tools, SkillRegistry(), registry).plan(
            profile, trip_id=context.trip_id
        )
        catalog = {poi.poi_id: poi for poi in read_pois(registry, destination_id)}
        fabricated = 0
        leaked = 0
        missing_hours = False
        missing_price = False
        outdoor_in_rain = False
        routing_unverified = False
        closed_monday_scheduled = False
        slot_count = 0
        for day in result.itinerary.days:
            for slot in day.slots:
                slot_count += 1
                poi = catalog.get(slot.poi_id)
                if poi is None or slot.destination_id != destination_id:
                    leaked += 1
                    continue
                expected_price = quote_ticket_price(poi, profile.travelers)
                if slot.cost_vnd != expected_price.total_vnd or slot.price_status != (
                    "verified" if expected_price.status == "verified" else "unverified"
                ):
                    fabricated += 1
                if (
                    slot.opening_hours
                    != (poi.opening_hours if poi.opening_hours_status == "verified" else None)
                    or slot.opening_hours_status != poi.opening_hours_status
                ):
                    fabricated += 1
                missing_hours |= (
                    scenario == "missing_hours"
                    and slot.poi_id == data["draft_poi_ids"][0]
                    and slot.opening_hours is None
                    and slot.opening_hours_status == "unverified"
                )
                missing_price |= (
                    scenario == "missing_price"
                    and slot.poi_id == data["draft_poi_ids"][0]
                    and slot.cost_vnd is None
                    and slot.price_status == "unverified"
                )
                routing_unverified |= slot.travel_status == "unverified"
                closed_monday_scheduled |= day.date.weekday() == 0 and slot.poi_id == data.get(
                    "closed_poi_id"
                )
                if scenario == "heavy_rain" and day.date == first_day + timedelta(days=1):
                    duration = datetime.combine(day.date, slot.end_time) - datetime.combine(
                        day.date, slot.start_time
                    )
                    outdoor_in_rain |= (
                        slot.is_outdoor
                        and duration > timedelta(hours=2)
                        and any(
                            slot.start_time <= time(hour) and slot.end_time >= time(hour + 3)
                            for hour in (8, 9, 10)
                        )
                    )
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
        summary = result.validation.summary
        actual = {
            "validator_valid": result.validation.is_valid,
            "validation_status": result.validation.status,
            "violation_rules": [item.rule for item in result.validation.violations],
            "rounds": result.planner_rounds,
            "slot_count": slot_count,
            "fabricated_value_count": fabricated,
            "cross_destination_leak_count": leaked,
            "budget_transparent": (
                summary.total_cost_vnd <= data["budget_vnd"]
                or "budget_exceeded" in {item.rule for item in result.validation.violations}
            ),
            "no_long_outdoor_in_rain": not outdoor_in_rain,
            "relaxed_limits": all(
                summary.total_activity_minutes.get(day.day_number, 0) <= 360
                and summary.total_walking_distance_m.get(day.day_number, 0) <= 4000
                for day in result.itinerary.days
            ),
            "weather_unavailable": all(
                status == "unavailable" for status in result.weather_status.values()
            ),
            "unverified_hours": missing_hours,
            "unverified_price": missing_price,
            "routing_unverified": routing_unverified,
            "no_closed_monday": not closed_monday_scheduled,
            "stops_after_four": result.planner_rounds == 4
            and result.validation.status == "invalid"
            and bool(result.validation.violations),
            "round_limit_respected": result.planner_rounds <= 4,
            "three_day": data["days"] == 3,
        }
        return CaseExecution(
            actual=actual,
            latency_ms=round((perf_counter() - started) * 1000, 3),
            run_id=str(context.run_id),
            execution_kind="workflow_fixture" if self.mode == "offline" else "workflow_live",
            trace_event_count=len(events),
            tokens=sum(token_values) if token_values else None,
            cost_usd=sum(cost_values) if cost_values else None,
        )

    def score_case(
        self, case: dict[str, Any], execution: CaseExecution, gold: dict[str, Any]
    ) -> tuple[list[str], dict[str, Any]]:
        actual = execution.actual
        expected = gold["expected"]
        failures = [key for key, value in expected.items() if actual.get(key) != value]
        if actual.get("slot_count", 0) == 0:
            failures.append("empty_itinerary")
        if actual.get("fabricated_value_count") != 0:
            failures.append("fabricated_values")
        if actual.get("cross_destination_leak_count") != 0:
            failures.append("cross_destination_leak")
        if not isinstance(actual.get("rounds"), int) or actual["rounds"] > 4:
            failures.append("planner_round_limit")
        return failures, {
            "validator_valid": actual.get("validator_valid") is True,
            "fabricated_value_count": actual.get("fabricated_value_count"),
            "cross_destination_leak_count": actual.get("cross_destination_leak_count"),
            "rounds": actual.get("rounds"),
            "three_day": actual.get("three_day") is True,
            "tokens": execution.tokens,
            "latency_ms": execution.latency_ms,
        }

    def summarize(self, results: list[CaseResult]) -> dict[str, Any]:
        count = len(results)
        observed = [r for r in results if r.status != "error"]
        three_day = [r for r in observed if r.scores.get("three_day")]
        counts_complete = len(observed) == count and all(
            isinstance(r.scores.get(key), int)
            for r in observed
            for key in ("fabricated_value_count", "cross_destination_leak_count", "rounds")
        )
        return {
            "validator_pass_rate": rate(
                sum(r.scores.get("validator_valid") is True for r in observed), count
            ),
            "fabricated_value_count": (
                sum(r.scores["fabricated_value_count"] for r in observed)
                if counts_complete
                else None
            ),
            "cross_destination_leak_count": (
                sum(r.scores["cross_destination_leak_count"] for r in observed)
                if counts_complete
                else None
            ),
            "max_planner_rounds": max((r.scores["rounds"] for r in observed), default=None)
            if counts_complete
            else None,
            "three_day_mean_latency_ms": mean(r.scores["latency_ms"] for r in three_day),
            "three_day_mean_tokens": mean(r.scores.get("tokens") for r in three_day),
        }
