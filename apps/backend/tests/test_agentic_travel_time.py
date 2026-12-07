# Bổ sung cho tests.test_tool_gateway_p2: registry chỉ cấp get_travel_time khi được cấu hình,
# và thiếu key + matrix hết hạn thì không bịa thời gian di chuyển.
import unittest
from datetime import UTC, datetime

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.get_travel_time.contract import TravelTimeRequest
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.services.destination_registry import DestinationRegistry


class TravelTimeWithoutKeyTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_key_and_expired_matrix_is_unavailable(self) -> None:
        tool = TravelTimeTool(
            DestinationRegistry(),
            ProviderHttpClient(),
            key_provider=lambda: None,
            google_key_provider=lambda: None,
            clock=lambda: datetime(2099, 1, 1, tzinfo=UTC),
        )

        with self.assertRaises(ToolError) as caught:
            await tool(
                TravelTimeRequest(
                    destination_id="da-lat",
                    from_poi_id="da-lat:poi:001",
                    to_poi_id="da-lat:poi:003",
                    mode="driving",
                )
            )

        self.assertEqual(caught.exception.code, "unavailable")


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
        travel = TravelTimeTool(DestinationRegistry(), ProviderHttpClient())
        with_tool = {tool.name for tool in self._registry(travel).for_context(context)}

        self.assertNotIn("get_travel_time", without)
        self.assertIn("get_travel_time", with_tool)


if __name__ == "__main__":
    unittest.main()
