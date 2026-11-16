# Kiểm tra LangChain tool registry luôn ẩn identity và khóa tool theo authenticated context.
import unittest
from datetime import UTC, datetime
from uuid import uuid4

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastOutput,
    WeatherForecastRequest,
    WeatherHour,
)
from src.agentic.tools.registry import ACTOR_TOOL_ALLOWLIST, AgentToolRegistry
from src.agentic.tools.search_poi.contract import SearchPoiOutput, SearchPoiRequest
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.services.destination_registry import DestinationRegistry


class _PoiHandler:
    def __init__(self, output_destination: str | None = None) -> None:
        self.request: SearchPoiRequest | None = None
        self._output_destination = output_destination

    async def __call__(self, request: SearchPoiRequest) -> SearchPoiOutput:
        self.request = request
        return SearchPoiOutput(
            destination_id=self._output_destination or request.destination_id,
            items=(),
        )


class _WeatherHandler:
    def __init__(self, error: ToolError | None = None) -> None:
        self.request: WeatherForecastRequest | None = None
        self._error = error

    async def __call__(self, request: WeatherForecastRequest) -> WeatherForecastOutput:
        self.request = request
        if self._error is not None:
            raise self._error
        timestamp = datetime.combine(request.date, datetime.min.time(), tzinfo=UTC)
        hour = WeatherHour(
            time=timestamp,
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


def _context(*, actor: str = "planner") -> AuthenticatedRunContext:
    return AuthenticatedRunContext(
        user_id="user-a",
        trip_id=uuid4(),
        destination_id="da-lat",
        actor=actor,
    )


class AgentToolRegistryTests(unittest.IsolatedAsyncioTestCase):
    async def test_schema_hides_server_context_and_injects_destination(self) -> None:
        poi = _PoiHandler()
        registry = AgentToolRegistry(DestinationRegistry(), poi, _WeatherHandler())
        tools = {tool.name: tool for tool in registry.for_context(_context())}

        self.assertEqual(
            set(tools),
            {
                "search_poi",
                "get_weather_forecast",
                "get_poi",
                "get_opening_hours",
                "check_restricted_area",
            },
        )
        forbidden = {"destination_id", "user_id", "trip_id", "actor", "approval_id"}
        for tool in tools.values():
            self.assertFalse(forbidden & set(tool.args))

        result = await tools["search_poi"].ainvoke({"query": "railway"})
        self.assertEqual(result.destination_id, "da-lat")
        self.assertIsNotNone(poi.request)
        self.assertEqual(poi.request.destination_id, "da-lat")
        detail = await tools["get_poi"].ainvoke({"poi_id": "da-lat:poi:002"})
        self.assertEqual(detail.poi_id, "da-lat:poi:002")
        self.assertNotIn("lat", detail.model_dump())
        hours = await tools["get_opening_hours"].ainvoke(
            {"poi_id": "da-lat:poi:002", "date": datetime.now(UTC).date()}
        )
        self.assertEqual(hours.opening_hours, detail.opening_hours)
        self.assertEqual(hours.status, detail.opening_hours_status)
        restriction = await tools["check_restricted_area"].ainvoke({"poi_id": "da-lat:poi:002"})
        self.assertEqual(restriction.status, "unknown")
        with self.assertRaises(ToolError) as wrong_poi:
            await tools["get_poi"].ainvoke({"poi_id": "nha-trang:poi:002"})
        self.assertEqual(wrong_poi.exception.code, "not_found")

    async def test_unknown_tool_and_cross_destination_output_are_denied(self) -> None:
        context = _context()
        registry = AgentToolRegistry(
            DestinationRegistry(),
            _PoiHandler(output_destination="nha-trang"),
            _WeatherHandler(),
        )

        with self.assertRaises(ToolError) as unknown:
            registry.require("confirm_booking", context)
        self.assertEqual(unknown.exception.code, "permission_denied")

        with self.assertRaises(ToolError) as mismatched:
            await registry.require("search_poi", context).ainvoke({})
        self.assertEqual(mismatched.exception.code, "invalid_data")

    async def test_reviewers_receive_read_only_tools_and_weather_errors_propagate(self) -> None:
        weather = _WeatherHandler(ToolError("timeout", "open-meteo", True))
        registry = AgentToolRegistry(DestinationRegistry(), _PoiHandler(), weather)
        context = _context(actor="safety_reviewer")
        tools = registry.for_context(context)

        self.assertTrue(tools)
        self.assertTrue(all(tool.metadata == {"permission": "read"} for tool in tools))
        with self.assertRaises(ToolError) as raised:
            await registry.require("get_weather_forecast", context).ainvoke(
                {"date": datetime.now(UTC).date()}
            )
        self.assertEqual(raised.exception.code, "timeout")
        self.assertTrue(raised.exception.retryable)

    async def test_reviewer_toolsets_are_role_scoped_and_deny_escalation(self) -> None:
        registry = AgentToolRegistry(DestinationRegistry(), _PoiHandler(), _WeatherHandler())
        local = _context(actor="local_reviewer")
        budget = _context(actor="budget_reviewer")
        safety = _context(actor="safety_reviewer")

        self.assertEqual(
            {tool.name for tool in registry.for_context(local)}, {"search_poi", "get_poi"}
        )
        self.assertEqual(
            ACTOR_TOOL_ALLOWLIST["local_reviewer"],
            {"search_poi", "get_poi", "get_travel_time", "retrieve_knowledge"},
        )
        self.assertEqual({tool.name for tool in registry.for_context(budget)}, {"get_poi"})
        self.assertEqual(
            {tool.name for tool in registry.for_context(safety)},
            {"get_poi", "get_weather_forecast", "check_restricted_area"},
        )

        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        with self.assertRaises(ToolError) as denied:
            await registry.invoke(
                "check_restricted_area",
                {"poi_id": "da-lat:poi:002"},
                context=local,
                trace=TraceRecorder(local, sink),
                node="local_expert",
            )
        self.assertEqual(denied.exception.code, "permission_denied")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].event_type, "guardrail")
        self.assertEqual(events[0].payload.rule, "tool_allowlist")

    async def test_reviewer_poi_and_restriction_tools_reject_another_destination(self) -> None:
        registry = AgentToolRegistry(DestinationRegistry(), _PoiHandler(), _WeatherHandler())
        tools = {
            tool.name: tool for tool in registry.for_context(_context(actor="safety_reviewer"))
        }

        for name in ("get_poi", "check_restricted_area"):
            with self.subTest(tool=name), self.assertRaises(ToolError) as denied:
                await tools[name].ainvoke({"poi_id": "nha-trang:poi:001"})
            self.assertEqual(denied.exception.code, "not_found")


## Kết quả: chứng minh model không thể chọn destination/quyền và chỉ gọi được hai read tools.
