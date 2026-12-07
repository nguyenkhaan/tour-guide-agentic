# Kiểm tra harness LangGraph chạy chuỗi skill, tools và structured model trong đúng context.
import unittest
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from langchain_core.runnables import RunnableLambda

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastOutput,
    WeatherForecastRequest,
    WeatherHour,
)
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.contract import SearchPoiOutput, SearchPoiRequest
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.harness.contract import HarnessModelDecision
from src.agentic.workflows.harness.graph import build_harness_workflow
from src.services.destination_registry import DestinationRegistry


class _Model:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.inputs: list[Any] = []

    def structured(self, schema: type[HarnessModelDecision]) -> RunnableLambda:
        async def invoke(value: Any) -> HarnessModelDecision:
            self.inputs.append(value)
            if self.error is not None:
                raise self.error
            return schema(ready_for_validation=True)

        return RunnableLambda(invoke)


class _Poi:
    async def __call__(self, request: SearchPoiRequest) -> SearchPoiOutput:
        return SearchPoiOutput(destination_id=request.destination_id, items=())


class _Weather:
    def __init__(self, error: ToolError | None = None) -> None:
        self.error = error

    async def __call__(self, request: WeatherForecastRequest) -> WeatherForecastOutput:
        if self.error is not None:
            raise self.error
        hour = WeatherHour(
            time=datetime.combine(request.date, datetime.min.time(), tzinfo=UTC),
            temperature_c=20.0,
            precipitation_mm=0.0,
            weather_code=0,
        )
        return WeatherForecastOutput(
            destination_id=request.destination_id,
            date=request.date,
            fetched_at=datetime.now(UTC),
            hours=(hour,) * 24,
        )


def _workflow(
    destination_id: str,
    *,
    actor: str = "planner",
    weather_error: ToolError | None = None,
    model_error: Exception | None = None,
) -> tuple[Any, list[TraceEvent], _Model, AuthenticatedRunContext]:
    context = AuthenticatedRunContext(
        user_id="user-a",
        trip_id=uuid4(),
        destination_id=destination_id,
        actor=actor,
    )
    events: list[TraceEvent] = []

    async def sink(event: TraceEvent) -> None:
        events.append(event)

    model = _Model(model_error)
    runtime = AgentRuntime(
        context=context,
        model=model,
        trace=TraceRecorder(context, sink),
        model_provider="test-provider",
        model_name="test-model",
    )
    destinations = DestinationRegistry()
    tools = AgentToolRegistry(destinations, _Poi(), _Weather(weather_error))
    workflow = build_harness_workflow(runtime, tools, SkillRegistry())
    return workflow, events, model, context


class HarnessGraphTests(unittest.IsolatedAsyncioTestCase):
    async def test_demo_uses_real_poi_fixtures_and_isolated_weather_cache(self) -> None:
        destinations = DestinationRegistry()

        class FixtureWeatherHttp:
            def __init__(self) -> None:
                self.calls: list[dict] = []

            async def request(self, _method, _url, *, source, params):
                self.calls.append(params)
                day = params["start_date"]
                return {
                    "timezone": params["timezone"],
                    "hourly_units": {
                        "temperature_2m": "°C",
                        "precipitation": "mm",
                        "weather_code": "wmo code",
                    },
                    "hourly": {
                        "time": [f"{day}T{hour:02}:00" for hour in range(24)],
                        "temperature_2m": [22.0] * 24,
                        "precipitation": [0.0] * 24,
                        "weather_code": [1] * 24,
                    },
                }

        http = FixtureWeatherHttp()
        tools = AgentToolRegistry(
            destinations, PoiSearchTool(destinations), WeatherForecastTool(destinations, http)
        )
        for destination_id in ("da-lat", "nha-trang", "da-lat"):
            context = AuthenticatedRunContext(
                user_id="synthetic-user",
                trip_id=uuid4(),
                destination_id=destination_id,
            )
            events: list[TraceEvent] = []

            async def sink(event: TraceEvent) -> None:
                events.append(event)

            runtime = AgentRuntime(
                context=context,
                model=_Model(),
                trace=TraceRecorder(context, sink),
                model_provider="test-provider",
                model_name="test-model",
            )
            workflow = build_harness_workflow(runtime, tools, SkillRegistry())
            today = datetime.now(ZoneInfo(destinations.get(destination_id).timezone)).date()
            result = await workflow.run(today)
            self.assertEqual(result.status, "requires_planner_validation")
            self.assertEqual(result.weather_status, "available")
            self.assertTrue(result.poi_ids)
            self.assertTrue(all(poi.startswith(destination_id + ":poi:") for poi in result.poi_ids))
            self.assertTrue(all(event.destination_id == destination_id for event in events))
            skill = next(event for event in events if event.event_type == "skill_call")
            self.assertEqual(skill.payload.skill_name, "itinerary-planning")
            self.assertTrue(skill.payload.skill_version)
            weather_event = next(
                event
                for event in events
                if event.event_type == "tool_call"
                and event.payload.tool_name == "get_weather_forecast"
            )
            self.assertEqual(weather_event.payload.source, "open-meteo")
            self.assertIsNotNone(weather_event.payload.fetched_at)
            self.assertEqual(
                weather_event.payload.cache_at is not None,
                destination_id == "da-lat" and len(http.calls) == 2,
            )
            self.assertFalse(weather_event.payload.fallback_used)
        self.assertEqual(len(http.calls), 2)
        self.assertNotEqual(http.calls[0]["latitude"], http.calls[1]["latitude"])

    async def test_bounded_graph_runs_for_both_destinations(self) -> None:
        for destination_id in ("da-lat", "nha-trang"):
            with self.subTest(destination_id=destination_id):
                workflow, events, model, context = _workflow(destination_id)
                result = await workflow.run(datetime.now(UTC).date())

                self.assertEqual(result.destination_id, destination_id)
                self.assertEqual(result.status, "requires_planner_validation")
                self.assertTrue(result.ready_for_validation)
                self.assertEqual(result.weather_status, "available")
                self.assertEqual(len(model.inputs), 1)
                ordered = sorted(events, key=lambda event: event.timestamp)
                self.assertEqual(ordered[-1].node, "harness_result")
                self.assertEqual(ordered[-1].payload.data_status, "requires_planner_validation")
                steps = [event for event in events if event.event_type == "workflow_step"]
                self.assertEqual(
                    [
                        (event.node, event.payload.action)
                        for event in steps
                        if event.payload.action == "edge"
                    ],
                    [
                        ("load_skill", "edge"),
                        ("prepare_facts", "edge"),
                        ("generate_result", "edge"),
                    ],
                )
                self.assertEqual(
                    [event.event_type for event in ordered if event.event_type != "workflow_step"],
                    ["skill_call", "tool_call", "tool_call", "model_call"],
                )
                skill_event = next(event for event in ordered if event.event_type == "skill_call")
                self.assertEqual(
                    [
                        event.payload.tool_name
                        for event in ordered
                        if event.event_type == "tool_call"
                    ],
                    ["search_poi", "get_weather_forecast"],
                )
                self.assertTrue(
                    all(
                        event.parent_event_id == skill_event.event_id
                        for event in ordered
                        if event.event_type == "tool_call"
                    )
                )
                self.assertTrue(all(event.run_id == context.run_id for event in events))
                self.assertTrue(all(event.destination_id == destination_id for event in events))

    async def test_weather_failure_is_explicit_and_reviewer_is_denied(self) -> None:
        workflow, events, _, _ = _workflow(
            "da-lat",
            weather_error=ToolError("timeout", "open-meteo", True),
        )
        result = await workflow.run(datetime.now(UTC).date())
        self.assertEqual(result.weather_status, "unavailable")
        self.assertTrue(
            any(
                event.event_type == "tool_call" and event.payload.code == "timeout"
                for event in events
            )
        )

        reviewer, reviewer_events, _, _ = _workflow(
            "da-lat",
            actor="safety_reviewer",
        )
        with self.assertRaises(ToolError) as denied:
            await reviewer.run(datetime.now(UTC).date())
        self.assertEqual(denied.exception.code, "permission_denied")
        guardrail = next(event for event in reviewer_events if event.event_type == "guardrail")
        self.assertEqual(guardrail.node, "load_skill")
        self.assertEqual(guardrail.payload.rule, "skill_actor_permission")

    async def test_model_failure_is_traced_without_raw_input(self) -> None:
        workflow, events, _, _ = _workflow(
            "da-lat",
            model_error=TimeoutError("private prompt and coordinates 11.123456"),
        )
        with self.assertRaises(ToolError) as raised:
            await workflow.run(datetime.now(UTC).date())
        self.assertEqual(raised.exception.code, "timeout")
        model_event = next(event for event in events if event.event_type == "model_call")
        self.assertEqual(model_event.payload.code, "timeout")
        result_event = next(event for event in events if event.node == "harness_result")
        self.assertEqual(result_event.payload.code, "timeout")
        serialized = "".join(event.model_dump_json() for event in events)
        self.assertNotIn("private prompt", serialized)
        self.assertNotIn("11.123456", serialized)


## Kết quả: chứng minh graph bị giới hạn, destination-safe và luôn trace model/tool/skill an toàn.
