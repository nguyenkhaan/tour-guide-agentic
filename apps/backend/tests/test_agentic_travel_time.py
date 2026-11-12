import json
import unittest

import httpx

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.get_travel_time.contract import TravelTimeRequest
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.services.destination_registry import DestinationRegistry

ROUTE_BODY = {"routes": [{"summary": {"duration": 725.0, "distance": 4210.4}}]}


def _request(to_poi_id: str = "da-lat:poi:003") -> TravelTimeRequest:
    return TravelTimeRequest(
        destination_id="da-lat",
        from_poi_id="da-lat:poi:001",
        to_poi_id=to_poi_id,
        mode="driving-car",
    )


class TravelTimeToolTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.captured: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            self.captured.append(request)
            return httpx.Response(200, json=ROUTE_BODY)

        self.tool = TravelTimeTool(
            DestinationRegistry(),
            ProviderHttpClient(httpx.MockTransport(handler)),
            "test-key",
        )

    async def test_returns_minutes_and_meters_from_ors_summary(self) -> None:
        out = await self.tool(_request())

        self.assertEqual((out.duration_minutes, out.distance_m), (13, 4210))
        self.assertEqual(out.source, "openrouteservice")
        captured = self.captured[0]
        self.assertEqual(captured.url.host, "api.heigit.org")
        self.assertEqual(captured.url.path, "/openrouteservice/v2/directions/driving-car")
        self.assertEqual(captured.headers["Authorization"], "test-key")
        self.assertEqual(
            json.loads(captured.content)["coordinates"],
            [[108.4489, 11.9028], [108.4294, 11.9304]],
        )
        self.assertNotIn("11.9028", out.model_dump_json())

    async def test_poi_coordinates_are_loaded_once_per_data_version(self) -> None:
        registry = DestinationRegistry()
        reads: list[str] = []
        original = registry.data_path

        def counting(destination_id: str, field: str):  # type: ignore[no-untyped-def]
            reads.append(field)
            return original(destination_id, field)

        registry.data_path = counting  # type: ignore[method-assign]
        tool = TravelTimeTool(
            registry,
            ProviderHttpClient(
                httpx.MockTransport(lambda request: httpx.Response(200, json=ROUTE_BODY))
            ),
            "test-key",
        )

        await tool(_request())
        await tool(_request(to_poi_id="da-lat:poi:002"))
        await tool(_request())

        self.assertEqual(reads.count("poi_path"), 1)

    async def test_missing_key_raises_unavailable(self) -> None:
        tool = TravelTimeTool(
            DestinationRegistry(),
            ProviderHttpClient(httpx.MockTransport(lambda request: httpx.Response(500))),
            None,
        )

        with self.assertRaises(ToolError) as caught:
            await tool(_request())

        self.assertEqual(caught.exception.code, "unavailable")

    async def test_poi_from_other_destination_is_not_found(self) -> None:
        with self.assertRaises(ToolError) as caught:
            await self.tool(_request(to_poi_id="nha-trang:poi:001"))

        self.assertEqual(caught.exception.code, "not_found")
        self.assertEqual(self.captured, [])

    async def test_cache_hit_within_seven_days(self) -> None:
        first = await self.tool(_request())
        second = await self.tool(_request())

        self.assertEqual(len(self.captured), 1)
        self.assertIsNone(first.cache_at)
        self.assertIsNotNone(second.cache_at)

    async def test_timeout_and_429_map_to_tool_errors(self) -> None:
        def timeout(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("slow", request=request)

        async def no_sleep(delay: float) -> None:
            del delay

        for handler, code in (
            (timeout, "timeout"),
            (lambda request: httpx.Response(429), "unavailable"),
            (lambda request: httpx.Response(200, json={"routes": []}), "invalid_data"),
        ):
            tool = TravelTimeTool(
                DestinationRegistry(),
                ProviderHttpClient(httpx.MockTransport(handler), no_sleep),
                "test-key",
            )
            with self.subTest(code=code), self.assertRaises(ToolError) as caught:
                await tool(_request())
            self.assertEqual(caught.exception.code, code)


class TravelToolRegistryTests(unittest.TestCase):
    def _registry(self, travel: TravelTimeTool | None) -> AgentToolRegistry:
        destinations = DestinationRegistry()
        http = ProviderHttpClient()
        return AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            WeatherForecastTool(destinations, http),
            travel=travel,
        )

    def test_registry_exposes_travel_tool_only_when_configured(self) -> None:
        context = AuthenticatedRunContext(
            user_id="user-a",
            trip_id="00000000-0000-0000-0000-000000000001",
            destination_id="da-lat",
        )
        without = {tool.name for tool in self._registry(None).for_context(context)}
        travel = TravelTimeTool(DestinationRegistry(), ProviderHttpClient(), None)
        with_tool = {tool.name for tool in self._registry(travel).for_context(context)}

        self.assertNotIn("get_travel_time", without)
        self.assertIn("get_travel_time", with_tool)

    def test_skill_contract_allows_travel_tool(self) -> None:
        contract = SkillRegistry().load("itinerary-planning")

        self.assertEqual(contract.version, "1.1.0")
        self.assertIn("get_travel_time", contract.allowed_tools)


if __name__ == "__main__":
    unittest.main()
