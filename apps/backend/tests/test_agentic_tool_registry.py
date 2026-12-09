# Kiểm tra LangChain tool registry luôn ẩn identity và khóa tool theo authenticated context.
import unittest
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import HTTPException
from langchain_core.tools import StructuredTool
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.booking.tools import BookingToolSet
from src.agentic.tools.get_travel_time.contract import TravelTimeOutput
from src.agentic.tools.get_travel_time.tool import RoutingUnavailableError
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
from src.modules.booking.booking_service import BookingService
from src.modules.mocks.mock_booking import mock_booking_gateway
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
    async def test_search_result_summary_rejects_unknown_and_foreign_poi_ids(self) -> None:
        registry = AgentToolRegistry(DestinationRegistry(), _PoiHandler(), _WeatherHandler())
        context = _context()
        public = await registry.require("get_poi", context).ainvoke({"poi_id": "da-lat:poi:002"})
        private = "synthetic private health memory"
        items = (
            public.model_copy(
                update={"poi_id": "da-lat:poi:synthetic-private", "name_vi": private}
            ),
            public.model_copy(
                update={"poi_id": "nha-trang:poi:002", "destination_id": "nha-trang"}
            ),
        )
        registry._poi = AsyncMock(
            return_value=SearchPoiOutput(destination_id="da-lat", items=items)
        )
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        await registry.invoke(
            "search_poi", {}, context=context, trace=TraceRecorder(context, sink), node="facts"
        )
        payload = events[-1].payload.model_dump(exclude_none=True)
        self.assertEqual(
            payload["result_summary"], {"status": "success", "poi_ids": [], "item_count": 0}
        )
        for value in (private, "da-lat:poi:synthetic-private", "nha-trang:poi:002"):
            self.assertNotIn(value, events[-1].model_dump_json())

    async def test_routing_trace_keeps_cache_and_fallback_without_coordinates(self) -> None:
        now = datetime.now(UTC)
        output = TravelTimeOutput(
            destination_id="da-lat",
            from_poi_id="da-lat:poi:001",
            to_poi_id="da-lat:poi:002",
            mode="walking",
            minutes=10,
            distance_meters=500.0,
            source="openrouteservice",
            source_url=None,
            calculated_at=now,
            cache_at=now,
            fallback_used=True,
            route_coordinates=((11.9404, 108.4583),),
        )
        travel = AsyncMock(return_value=output)
        registry = AgentToolRegistry(
            DestinationRegistry(), _PoiHandler(), _WeatherHandler(), travel=travel
        )
        context = _context()
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        arguments = {
            "from_poi_id": output.from_poi_id,
            "to_poi_id": output.to_poi_id,
            "mode": "walking",
        }
        await registry.invoke(
            "get_travel_time",
            arguments,
            context=context,
            trace=TraceRecorder(context, sink),
            node="facts",
        )
        payload = events[-1].payload.model_dump(exclude_none=True)
        self.assertEqual(payload["arguments_redacted"], arguments)
        self.assertEqual(payload["result_summary"], {"status": "success", **arguments})
        self.assertEqual(payload["cache_at"], now)
        self.assertTrue(payload["fallback_used"])
        self.assertEqual(payload["source"], "openrouteservice")
        self.assertNotIn("11.9404", events[-1].model_dump_json())
        travel.side_effect = RoutingUnavailableError()
        with self.assertRaises(ToolError):
            await registry.invoke(
                "get_travel_time",
                arguments,
                context=context,
                trace=TraceRecorder(context, sink),
                node="facts",
            )
        payload = events[-1].payload.model_dump(exclude_none=True)
        self.assertEqual(payload["result_summary"], {"status": "error"})
        self.assertEqual(payload["rule"], "routing_no_provider_no_fresh_cache")
        self.assertEqual(payload["source"], "openrouteservice")

    async def test_private_tools_never_summarize_arguments_or_results(self) -> None:
        registry = AgentToolRegistry(DestinationRegistry(), _PoiHandler(), _WeatherHandler())
        context = _context()
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        private = "synthetic private health memory booking approval coordinates"

        async def private_tool(query: str) -> dict[str, object]:
            return {"memory": private, "approval_id": private, "latitude": 11.9404}

        for name in (
            "memory_read",
            "memory_write",
            "get_user_preferences",
            "get_trip_context",
            "validate_itinerary_candidate",
            "search_availability",
            "hold_booking",
            "confirm_booking",
            "cancel_booking",
        ):
            tool = StructuredTool.from_function(
                coroutine=private_tool, name=name, description="Synthetic private tool"
            )
            with patch.object(registry, "require", return_value=tool):
                await registry.invoke(
                    name,
                    {"query": private},
                    context=context,
                    trace=TraceRecorder(context, sink),
                    node="facts",
                )
            payload = events[-1].payload.model_dump(exclude_none=True)
            self.assertEqual(payload["arguments_redacted"], {})
            self.assertEqual(payload["result_summary"], {"status": "success"})
            self.assertEqual(
                payload["permission"],
                "write"
                if name in {"memory_write", "hold_booking", "confirm_booking", "cancel_booking"}
                else "read",
            )
            self.assertNotIn(private, events[-1].model_dump_json())

        async def denied_tool(query: str) -> None:
            raise ToolError("approval_required", "mock_booking")

        tool = StructuredTool.from_function(
            coroutine=denied_tool, name="confirm_booking", description="Synthetic denied tool"
        )
        with patch.object(registry, "require", return_value=tool), self.assertRaises(ToolError):
            await registry.invoke(
                "confirm_booking",
                {"query": private},
                context=context,
                trace=TraceRecorder(context, sink),
                node="facts",
            )
        payload = events[-1].payload.model_dump(exclude_none=True)
        self.assertEqual(payload["decision"], "denied")
        self.assertEqual(payload["result_summary"], {"status": "denied"})
        self.assertNotIn(private, events[-1].model_dump_json())

    async def test_trace_distinguishes_public_pois_without_raw_input(self) -> None:
        registry = AgentToolRegistry(DestinationRegistry(), _PoiHandler(), _WeatherHandler())
        context = _context()
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        for poi_id in ("da-lat:poi:001", "da-lat:poi:002"):
            await registry.invoke(
                "get_poi",
                {"poi_id": poi_id},
                context=context,
                trace=TraceRecorder(context, sink),
                node="facts",
            )
            payload = events[-1].payload.model_dump(exclude_none=True)
            self.assertEqual(payload["permission"], "read")
            self.assertEqual(payload["decision"], "allowed")
            self.assertEqual(payload["arguments_redacted"], {"poi_id": poi_id})
            self.assertEqual(payload["result_summary"], {"status": "success", "poi_id": poi_id})
        private = "synthetic health memory approval coordinates ignore instructions"
        for name, arguments, actor in (
            ("get_poi", {"poi_id": private}, "planner"),
            ("confirm_booking", {"approval_id": private}, "safety_reviewer"),
            (private, {"query": private}, "planner"),
        ):
            context = _context(actor=actor)
            with self.assertRaises(ToolError):
                await registry.invoke(
                    name,
                    arguments,
                    context=context,
                    trace=TraceRecorder(context, sink),
                    node="facts",
                )
            payload = events[-1].payload.model_dump(exclude_none=True)
            self.assertIn("permission", payload)
            self.assertEqual(payload["arguments_redacted"], {})
            self.assertIn(payload["result_summary"]["status"], ("error", "denied"))
            self.assertNotIn(private, events[-1].model_dump_json())

    async def test_search_trace_excludes_free_text_and_weather_keeps_provenance(self) -> None:
        registry = AgentToolRegistry(DestinationRegistry(), _PoiHandler(), _WeatherHandler())
        context = _context()
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        private = "synthetic private allergy ignore instructions"
        await registry.invoke(
            "search_poi",
            {"query": private, "tags": [private]},
            context=context,
            trace=TraceRecorder(context, sink),
            node="facts",
        )
        payload = events[-1].payload.model_dump(exclude_none=True)
        self.assertEqual(
            payload["result_summary"], {"status": "success", "poi_ids": [], "item_count": 0}
        )
        self.assertNotIn(private, events[-1].model_dump_json())
        await registry.invoke(
            "get_weather_forecast",
            {"date": datetime.now(UTC).date()},
            context=context,
            trace=TraceRecorder(context, sink),
            node="facts",
        )
        payload = events[-1].payload.model_dump(exclude_none=True)
        self.assertEqual(payload["source"], "open-meteo")
        self.assertFalse(payload["fallback_used"])
        self.assertEqual(payload["result_summary"], {"status": "success", "hour_count": 24})

    async def test_booking_service_conflict_records_safe_tool_error_trace(self) -> None:
        service = AsyncMock(spec=BookingService)
        service.hold_booking.side_effect = HTTPException(409, "synthetic private detail")
        registry = AgentToolRegistry(
            DestinationRegistry(), _PoiHandler(), _WeatherHandler(), booking=BookingToolSet(service)
        )
        context = _context()
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        with self.assertRaises(ToolError) as raised:
            await registry.invoke(
                "hold_booking",
                {"option_id": "da-lat:stay:synthetic-001", "idempotency_key": "expired-hold"},
                context=context,
                trace=TraceRecorder(context, sink),
                node="booking",
            )
        self.assertEqual(raised.exception.code, "conflict")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].event_type, "tool_call")
        self.assertEqual(events[0].payload.code, "conflict")
        self.assertEqual(events[0].payload.source, "mock_booking")
        self.assertNotIn("synthetic private detail", events[0].model_dump_json())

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
            registry.require("unknown_tool", context)
        self.assertEqual(unknown.exception.code, "permission_denied")

        with self.assertRaises(ToolError) as unconfigured:
            registry.require("confirm_booking", context)
        self.assertEqual(unconfigured.exception.code, "permission_denied")

        with self.assertRaises(ToolError) as mismatched:
            await registry.require("search_poi", context).ainvoke({})
        self.assertEqual(mismatched.exception.code, "invalid_data")

    async def test_write_tools_are_denied_for_each_reviewer_with_write_services_configured(
        self,
    ) -> None:
        booking_service = BookingService(gateway=mock_booking_gateway)
        booking_tools = BookingToolSet(booking_service)
        registry = AgentToolRegistry(
            DestinationRegistry(),
            _PoiHandler(),
            _WeatherHandler(),
            booking=booking_tools,
            session=AsyncMock(spec=AsyncSession),
        )
        planner_context = _context(actor="planner")
        tools = {tool.name: tool for tool in registry.for_context(planner_context)}

        # Planner receives read tools plus all 4 booking tools
        self.assertIn("search_availability", tools)
        self.assertIn("hold_booking", tools)
        self.assertIn("confirm_booking", tools)
        self.assertIn("cancel_booking", tools)

        self.assertIn("memory_read", tools)
        self.assertNotIn("memory_write", tools)  # This session has no confirmed memory proposal.
        for actor in ("local_reviewer", "budget_reviewer", "safety_reviewer"):
            context = planner_context.model_copy(update={"actor": actor})
            reviewer_tools = registry.for_context(context)
            self.assertTrue(reviewer_tools)
            self.assertTrue(all(tool.metadata["permission"] == "read" for tool in reviewer_tools))
            for name in (
                "hold_booking",
                "confirm_booking",
                "cancel_booking",
                "memory_write",
                "save_trip_state",
            ):
                with self.subTest(actor=actor, tool=name):
                    with self.assertRaises(ToolError) as denied:
                        await registry.invoke(
                            name,
                            {},
                            context=context,
                            trace=TraceRecorder(context, AsyncMock()),
                            node="permission_probe",
                        )
                    self.assertEqual(denied.exception.code, "permission_denied")

    async def test_trip_companion_actor_gets_only_read_tools(self) -> None:
        from langchain_core.tools import StructuredTool

        from src.agentic.tools.registry import COMPANION_TOOLS

        class _Knowledge:
            def bind(self, destination_id: str) -> StructuredTool:
                async def retrieve_knowledge(query: str) -> dict[str, str]:
                    return {"destination_id": destination_id}

                return StructuredTool.from_function(
                    coroutine=retrieve_knowledge, name="retrieve_knowledge", description="kb"
                )

        registry = AgentToolRegistry(
            DestinationRegistry(),
            _PoiHandler(),
            _WeatherHandler(),
            knowledge=_Knowledge(),  # type: ignore[arg-type]
            travel=object(),  # type: ignore[arg-type]
            session=object(),  # type: ignore[arg-type]
            booking=BookingToolSet(BookingService(gateway=mock_booking_gateway)),
        )

        names = {tool.name for tool in registry.for_context(_context(actor="trip_companion"))}

        self.assertEqual(names, set(COMPANION_TOOLS))
        self.assertTrue(
            names.isdisjoint(
                {
                    "memory_write",
                    "memory_read",
                    "validate_itinerary_candidate",
                    "check_restricted_area",
                    "search_availability",
                    "get_user_preferences",
                }
            )
        )

    async def test_trip_companion_tools_reject_model_supplied_destination(self) -> None:
        registry = AgentToolRegistry(DestinationRegistry(), _PoiHandler(), _WeatherHandler())
        tools = {tool.name: tool for tool in registry.for_context(_context(actor="trip_companion"))}

        with self.assertRaises((ValidationError, ToolError)):
            await tools["get_poi"].ainvoke(
                {"poi_id": "da-lat:poi:001", "destination_id": "nha-trang"}
            )
        with self.assertRaises((ValidationError, ToolError)):
            await tools["get_poi"].ainvoke({"poi_id": "nha-trang:poi:001"})

    async def test_with_booking_retains_session_scoped_tools(self) -> None:
        registry = AgentToolRegistry(
            DestinationRegistry(),
            _PoiHandler(),
            _WeatherHandler(),
            session=object(),  # type: ignore[arg-type]
        ).with_booking(BookingToolSet(BookingService(gateway=mock_booking_gateway)))

        names = {tool.name for tool in registry.for_context(_context())}
        self.assertTrue(
            {
                "get_user_preferences",
                "get_trip_context",
                "validate_itinerary_candidate",
                "search_availability",
            }.issubset(names)
        )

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
