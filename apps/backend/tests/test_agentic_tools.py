# Kiểm tra trực tiếp HTTP, POI và weather implementations mới trong agentic package.
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import httpx
import yaml

from src.agentic.tools.get_weather_forecast.contract import WeatherForecastRequest
from src.agentic.tools.get_weather_forecast.tool import WEATHER_URL, WeatherForecastTool
from src.agentic.tools.search_poi.contract import SearchPoiRequest
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.services.destination_registry import REPOSITORY_ROOT, DestinationRegistry


def _forecast_date():
    return datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()


def _weather_payload(day=None):
    day = day or _forecast_date()
    return {
        "timezone": "Asia/Ho_Chi_Minh",
        "hourly_units": {
            "temperature_2m": "°C",
            "precipitation": "mm",
            "weather_code": "wmo code",
        },
        "hourly": {
            "time": [f"{day.isoformat()}T{hour:02}:00" for hour in range(24)],
            "temperature_2m": [22.0] * 24,
            "precipitation": [0.0] * 24,
            "weather_code": [1] * 24,
        },
    }


class AgenticPoiTests(unittest.IsolatedAsyncioTestCase):
    async def test_ps125_demo_pois_resolve_to_reviewed_sources(self) -> None:
        # Chuyển từ tests/test_harness.py (PR #76) sang API search_poi của agentic package.
        data = REPOSITORY_ROOT / "data"
        seed = yaml.safe_load((data / "ps1.2.5-seed.yaml").read_text(encoding="utf-8"))
        inventory = yaml.safe_load((data / "sources/inventory.yaml").read_text(encoding="utf-8"))
        sources = {source["source_id"]: source for source in inventory["sources"]}
        search = PoiSearchTool(DestinationRegistry())

        self.assertEqual(set(seed["destinations"]), {"da-lat", "nha-trang"})
        for destination_id, selection in seed["destinations"].items():
            with self.subTest(destination=destination_id):
                result = await search(SearchPoiRequest(destination_id=destination_id, limit=30))
                pois = {poi.poi_id: poi for poi in result.items}
                self.assertGreaterEqual(len(selection["pois"]), 5)
                reviewed = [sources[source_id] for source_id in selection["reviewed_source_ids"]]
                self.assertGreaterEqual(len({source["url"] for source in reviewed}), 10)
                for source in reviewed:
                    self.assertEqual(source["destination_id"], destination_id)
                    self.assertEqual(source["status"], "approved")
                    self.assertTrue(source["reviewer"])

                for poi_id, source_id in selection["pois"].items():
                    poi, source = pois[poi_id], sources[source_id]
                    self.assertEqual(poi.destination_id, destination_id)
                    self.assertEqual(source["destination_id"], destination_id)
                    self.assertEqual(source["status"], "approved")
                    self.assertTrue(source["reviewer"])
                    self.assertEqual(str(poi.source_url), source["url"])
                    self.assertEqual(poi.license, source["license"])
                    if poi.ticket_price_vnd is not None:
                        self.assertIn("ticket_price_vnd", source["extracted_fields"])
                    if poi.opening_hours is not None:
                        self.assertIn("opening_hours", source["extracted_fields"])

    async def test_search_preserves_nulls_sources_and_destination(self) -> None:
        search = PoiSearchTool(DestinationRegistry())
        result = await search(SearchPoiRequest(destination_id="da-lat", query="railway"))
        self.assertEqual([item.poi_id for item in result.items], ["da-lat:poi:002"])
        self.assertIsNone(result.items[0].ticket_price_vnd)
        self.assertEqual(result.items[0].price_status, "unverified")
        for destination_id in ("da-lat", "nha-trang"):
            bounded = await search(SearchPoiRequest(destination_id=destination_id, limit=2))
            self.assertTrue(
                all(item.poi_id.startswith(destination_id + ":poi:") for item in bounded.items)
            )

    async def test_cross_destination_seed_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "data"
            shutil.copytree(REPOSITORY_ROOT / "data", root)
            path = root / "destinations/da-lat/pois.yaml"
            document = yaml.safe_load(path.read_text(encoding="utf-8"))
            document["pois"][0]["destination_id"] = "nha-trang"
            path.write_text(yaml.safe_dump(document, allow_unicode=True), encoding="utf-8")
            with self.assertRaises(ToolError) as raised:
                await PoiSearchTool(DestinationRegistry(root))(
                    SearchPoiRequest(destination_id="da-lat")
                )
        self.assertEqual(raised.exception.code, "invalid_data")


class AgenticHttpTests(unittest.IsolatedAsyncioTestCase):
    async def test_timeout_retries_once_and_url_allowlist_fails_closed(self) -> None:
        attempts = []

        def timeout(request):
            attempts.append(request)
            raise httpx.ReadTimeout("private upstream error", request=request)

        with self.assertRaises(ToolError) as raised:
            await ProviderHttpClient(httpx.MockTransport(timeout)).request(
                "GET", WEATHER_URL, source="open-meteo"
            )
        self.assertEqual(raised.exception.code, "timeout")
        self.assertEqual(len(attempts), 2)

        handler = unittest.mock.Mock()
        with self.assertRaises(ToolError) as denied:
            await ProviderHttpClient(httpx.MockTransport(handler)).request(
                "GET", "https://localhost/private", source="weather"
            )
        self.assertEqual(denied.exception.code, "permission_denied")
        handler.assert_not_called()

    async def test_rate_limit_retries_once(self) -> None:
        calls = []
        sleep = AsyncMock()

        def handler(request):
            calls.append(request)
            return httpx.Response(
                429 if len(calls) == 1 else 200,
                json={},
                headers={"Retry-After": "2"},
            )

        result = await ProviderHttpClient(httpx.MockTransport(handler), sleep).request(
            "GET", WEATHER_URL, source="weather"
        )
        self.assertEqual(result, {})
        self.assertEqual(len(calls), 2)
        sleep.assert_awaited_once_with(2)


class AgenticWeatherTests(unittest.IsolatedAsyncioTestCase):
    async def test_cache_is_isolated_by_destination_and_expires(self) -> None:
        calls = []
        clock = [0.0]

        def handler(request):
            calls.append(request)
            return httpx.Response(200, json=_weather_payload())

        weather = WeatherForecastTool(
            DestinationRegistry(),
            ProviderHttpClient(httpx.MockTransport(handler)),
            lambda: clock[0],
        )
        request = WeatherForecastRequest(destination_id="da-lat", date=_forecast_date())
        first = await weather(request)
        cached = await weather(request)
        self.assertEqual(len(first.hours), 24)
        self.assertIsNotNone(cached.cache_at)
        self.assertEqual(len(calls), 1)
        await weather(WeatherForecastRequest(destination_id="nha-trang", date=_forecast_date()))
        self.assertEqual(len(calls), 2)
        clock[0] = 1800
        await weather(request)
        self.assertEqual(len(calls), 3)

    async def test_out_of_horizon_does_not_call_http(self) -> None:
        handler = unittest.mock.Mock()
        weather = WeatherForecastTool(
            DestinationRegistry(), ProviderHttpClient(httpx.MockTransport(handler))
        )
        with self.assertRaises(ToolError):
            await weather(
                WeatherForecastRequest(
                    destination_id="da-lat",
                    date=_forecast_date() + timedelta(days=16),
                )
            )
        handler.assert_not_called()


## Kết quả: new agentic tools giữ nguyên retry, validation, cache và destination isolation của harness.
