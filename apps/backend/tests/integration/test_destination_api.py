"""Release API checks with the real catalog, isolated database and controlled provider responses."""

import tempfile
import unittest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import httpx

from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.app import app
from src.modules.guide.destination_router import get_destination_registry
from src.services.destination_registry import DestinationRegistry
from tests.integration.base import IsolatedSupabaseIntegrationTestCase
from tests.test_destination_route_paths import (
    SAMPLE_DALAT_ENCODED,
    SAMPLE_DALAT_POLYLINE_POINTS,
    _registry_with_matrix,
)
from tests.test_weather_day_dto import _open_meteo_payload


class DestinationApiIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def test_catalog_and_pois_are_destination_scoped(self) -> None:
        registry = DestinationRegistry()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/api/destinations")
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(
                response.json()["items"],
                [item.model_dump(mode="json") for item in registry.catalog()],
            )
            for city in ("da-lat", "nha-trang"):
                with self.subTest(destination=city):
                    response = await client.get(f"/api/destinations/{city}/pois")
                    self.assertEqual(response.status_code, 200, response.text)
                    body = response.json()
                    self.assertEqual(body["destination_id"], city)
                    self.assertEqual(body["bounds"], registry.get(city).bounds.model_dump())
                    self.assertTrue(body["items"])
                    self.assertEqual(
                        {item["poi_id"] for item in body["items"]},
                        {item["poi_id"] for item in registry.list_pois(city)},
                    )
                    self.assertTrue(all(item["destination_id"] == city for item in body["items"]))
            for city, status in (("unknown-city", 404), ("INVALID", 422)):
                response = await client.get(f"/api/destinations/{city}/pois")
                self.assertEqual(response.status_code, status)
                self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})


class DestinationProviderApiIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_weather_summary_and_provider_failure(self) -> None:
        target = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date() + timedelta(days=1)
        provider = AsyncMock(return_value=_open_meteo_payload(target))
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            with patch.object(ProviderHttpClient, "request", new=provider):
                for city in ("da-lat", "nha-trang"):
                    path = f"/api/destinations/{city}/weather"
                    response = await client.get(path, params={"target_date": target.isoformat()})
                    self.assertEqual(response.status_code, 200, response.text)
                    body = response.json()
                    self.assertEqual(body["destination_id"], city)
                    weather = body["weather"]
                    self.assertEqual(weather["date"], target.isoformat())
                    self.assertEqual(weather["status"], "available")
                    self.assertEqual(weather["source"], "open-meteo")
                    self.assertAlmostEqual(weather["temp_min_c"], 14.5)
                    self.assertAlmostEqual(weather["temp_max_c"], 24.8)
                    self.assertAlmostEqual(weather["precipitation_mm"], 4.0)
                self.assertEqual(provider.await_count, 2)
                provider.side_effect = ToolError("timeout", "open-meteo")
                response = await client.get(path, params={"target_date": target.isoformat()})
                self.assertEqual(response.status_code, 200)
                weather = response.json()["weather"]
                self.assertEqual(weather["status"], "unavailable")
                for field in ("temp_min_c", "temp_max_c", "precipitation_mm", "weather_code"):
                    self.assertIsNone(weather[field])
                response = await client.get(
                    path, params={"target_date": (target + timedelta(days=30)).isoformat()}
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["weather"]["status"], "out_of_window")
                self.assertEqual(provider.await_count, 3)

    async def test_route_geometry_failure_and_cross_destination_rejection(self) -> None:
        provider = AsyncMock(
            return_value={
                "routes": [
                    {
                        "summary": {"duration": 540.0, "distance": 3210.0},
                        "geometry": SAMPLE_DALAT_ENCODED,
                    }
                ]
            }
        )
        path = "/api/destinations/da-lat/route-paths"
        leg = {"from_poi_id": "da-lat:poi:001", "to_poi_id": "da-lat:poi:002", "mode": "walking"}
        with tempfile.TemporaryDirectory() as directory:
            registry, _ = _registry_with_matrix(directory, "da-lat", [])
            with (
                patch.dict(app.dependency_overrides, {get_destination_registry: lambda: registry}),
                patch("src.core.setting.GOOGLE_MAPS_API_KEY", None),
                patch("src.core.setting.ORS_API_KEY", "synthetic-test-key"),
                patch("src.agentic.tools.get_travel_time.tool.ORS_API_KEY", "synthetic-test-key"),
                patch.object(ProviderHttpClient, "request", new=provider),
            ):
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://test"
                ) as client:
                    response = await client.post(path, json={"legs": [leg]})
                    self.assertEqual(response.status_code, 200, response.text)
                    body = response.json()
                    self.assertEqual(body["destination_id"], "da-lat")
                    item = body["items"][0]
                    self.assertEqual(item["path_status"], "verified")
                    self.assertEqual(item["source"], "openrouteservice")
                    self.assertEqual(item["distance_m"], 3210.0)
                    self.assertEqual(item["travel_minutes"], 9)
                    self.assertEqual(
                        item["route_coordinates"], [list(p) for p in SAMPLE_DALAT_POLYLINE_POINTS]
                    )
                    provider.assert_awaited_once()
                    foreign = registry.list_pois("nha-trang")[0]["poi_id"]
                    response = await client.post(
                        path, json={"legs": [{**leg, "to_poi_id": foreign}]}
                    )
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})
                    provider.assert_awaited_once()
                    provider.side_effect = ToolError("timeout", "openrouteservice")
                    response = await client.post(path, json={"legs": [leg]})
                    self.assertEqual(response.status_code, 200)
                    item = response.json()["items"][0]
                    self.assertEqual(item["path_status"], "unavailable")
                    self.assertIsNone(item["route_coordinates"])
                    self.assertIsNone(item["distance_m"])
                    self.assertEqual(provider.await_count, 2)
