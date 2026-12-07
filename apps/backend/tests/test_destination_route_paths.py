import copy
import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from src.agentic.tools.get_travel_time.contract import TravelTimeRequest
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.app import app
from src.modules.guide.destination_router import get_destination_registry
from src.services.destination_registry import DestinationRegistry


def _encode_polyline5(points: list[tuple[float, float]]) -> str:
    """Encode (lat, lon) points using Google/ORS precision-5 polyline algorithm."""
    encoded: list[str] = []
    prev_lat = 0
    prev_lon = 0
    for lat, lon in points:
        lat_e5 = round(lat * 1e5)
        lon_e5 = round(lon * 1e5)
        for delta in (lat_e5 - prev_lat, lon_e5 - prev_lon):
            value = ~(delta << 1) if delta < 0 else (delta << 1)
            while value >= 0x20:
                encoded.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            encoded.append(chr(value + 63))
        prev_lat = lat_e5
        prev_lon = lon_e5
    return "".join(encoded)


SAMPLE_DALAT_POLYLINE_POINTS: list[tuple[float, float]] = [
    (11.9028, 108.4489),
    (11.9154, 108.4508),
    (11.9287, 108.4531),
    (11.9417, 108.4549),
]
SAMPLE_DALAT_ENCODED = _encode_polyline5(SAMPLE_DALAT_POLYLINE_POINTS)


def _registry_with_matrix(
    directory: str, destination_id: str, routes: list[dict[str, Any]]
) -> tuple[DestinationRegistry, Path]:
    registry = DestinationRegistry()
    original_data_path = registry.data_path
    matrix_path = Path(directory) / f"{destination_id}_travel_matrix.json"
    matrix_path.write_text(
        json.dumps(
            {
                "destination_id": destination_id,
                "data_version": registry.get(destination_id).data_version,
                "generated_at": datetime.now(UTC).isoformat(),
                "routes": routes,
            }
        ),
        encoding="utf-8",
    )

    def _data_path(dest_id: str, field: str) -> Path:
        if dest_id == destination_id and field == "travel_matrix_path":
            return matrix_path
        return original_data_path(dest_id, field)

    registry.data_path = _data_path  # type: ignore[method-assign]
    return registry, matrix_path


class TravelTimeToolPolylineTests(unittest.IsolatedAsyncioTestCase):
    async def test_indexes_matrix_once_for_multiple_route_lookups(self) -> None:
        now = datetime(2026, 11, 13, 10, 0, tzinfo=UTC)
        route = {
            "destination_id": "da-lat",
            "from_poi_id": "da-lat:poi:001",
            "to_poi_id": "da-lat:poi:002",
            "mode": "walking",
            "travel_minutes": 18,
            "distance_m": 1200.0,
            "source": "openrouteservice",
            "source_url": "https://api.heigit.org/openrouteservice/v2/directions/foot-walking",
            "calculated_at": (now - timedelta(days=1)).isoformat(),
        }
        request = TravelTimeRequest(
            destination_id="da-lat",
            from_poi_id="da-lat:poi:001",
            to_poi_id="da-lat:poi:002",
            mode="walking",
        )
        with tempfile.TemporaryDirectory() as directory:
            registry, _ = _registry_with_matrix(directory, "da-lat", [route])
            tool = TravelTimeTool(
                registry,
                ProviderHttpClient(),
                key_provider=lambda: None,
                clock=lambda: now,
            )
            with patch.object(Path, "read_text", autospec=True, wraps=Path.read_text) as read_text:
                first = await tool(request)
                second = await tool(request)

            self.assertEqual(first.calculated_at, second.calculated_at)
            matrix_reads = [
                call
                for call in read_text.call_args_list
                if call.args[0].name.endswith("_travel_matrix.json")
            ]
            self.assertEqual(len(matrix_reads), 1)

    async def test_decodes_ors_precision5_geometry_into_ordered_route_coordinates(self) -> None:
        now = datetime(2026, 11, 13, 10, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as directory:
            registry, _ = _registry_with_matrix(directory, "da-lat", [])

            def handler(_: httpx.Request) -> httpx.Response:
                return httpx.Response(
                    200,
                    json={
                        "routes": [
                            {
                                "summary": {"duration": 720.0, "distance": 4520.0},
                                "geometry": SAMPLE_DALAT_ENCODED,
                            }
                        ]
                    },
                )

            tool = TravelTimeTool(
                registry,
                ProviderHttpClient(httpx.MockTransport(handler)),
                key_provider=lambda: "synthetic-test-key",
                clock=lambda: now,
            )
            result = await tool(
                TravelTimeRequest(
                    destination_id="da-lat",
                    from_poi_id="da-lat:poi:001",
                    to_poi_id="da-lat:poi:002",
                    mode="driving",
                )
            )

            self.assertEqual(result.source, "openrouteservice")
            self.assertIsNotNone(result.route_coordinates)
            assert result.route_coordinates is not None
            self.assertGreaterEqual(len(result.route_coordinates), 3)
            self.assertEqual(len(result.route_coordinates), len(SAMPLE_DALAT_POLYLINE_POINTS))
            for (actual_lat, actual_lon), (expected_lat, expected_lon) in zip(
                result.route_coordinates, SAMPLE_DALAT_POLYLINE_POINTS, strict=True
            ):
                self.assertAlmostEqual(actual_lat, expected_lat, places=5)
                self.assertAlmostEqual(actual_lon, expected_lon, places=5)


class DestinationRoutePathsEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self._saved_overrides = copy.copy(app.dependency_overrides)
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides = self._saved_overrides

    def test_ors_encoded_geometry_returns_verified_decoded_coordinates(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            registry, _ = _registry_with_matrix(directory, "da-lat", [])
            app.dependency_overrides[get_destination_registry] = lambda: registry

            fake_request = AsyncMock(
                return_value={
                    "routes": [
                        {
                            "summary": {"duration": 540.0, "distance": 3210.0},
                            "geometry": SAMPLE_DALAT_ENCODED,
                        }
                    ]
                }
            )
            with (
                patch("src.agentic.tools.get_travel_time.tool.ORS_API_KEY", "synthetic-test-key"),
                patch("src.core.setting.ORS_API_KEY", "synthetic-test-key"),
                patch.object(ProviderHttpClient, "request", new=fake_request),
            ):
                response = self.client.post(
                    "/api/destinations/da-lat/route-paths",
                    json={
                        "legs": [
                            {
                                "from_poi_id": "da-lat:poi:001",
                                "to_poi_id": "da-lat:poi:002",
                                "mode": "walking",
                            }
                        ]
                    },
                )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["destination_id"], "da-lat")
        self.assertEqual(len(body["items"]), 1)
        item = body["items"][0]
        self.assertEqual(item["path_status"], "verified")
        self.assertIsNotNone(item["route_coordinates"])
        self.assertGreaterEqual(len(item["route_coordinates"]), 3)
        for actual_pair, expected_pair in zip(
            item["route_coordinates"], SAMPLE_DALAT_POLYLINE_POINTS, strict=True
        ):
            self.assertAlmostEqual(actual_pair[0], expected_pair[0], places=5)
            self.assertAlmostEqual(actual_pair[1], expected_pair[1], places=5)
        self.assertEqual(item["distance_m"], 3210.0)
        self.assertGreaterEqual(item["travel_minutes"], 1)
        self.assertEqual(item["source"], "openrouteservice")
        self.assertIn("openrouteservice", item["source_url"])
        self.assertTrue(item["calculated_at"])
        self.assertGreaterEqual(fake_request.await_count, 1)

    def test_fresh_matrix_cache_with_route_coordinates_serves_without_calling_ors(self) -> None:
        now = datetime.now(UTC)
        cached_coords = [
            [11.9028, 108.4489],
            [11.9201, 108.4514],
            [11.9417, 108.4549],
        ]
        cached_route = {
            "destination_id": "da-lat",
            "from_poi_id": "da-lat:poi:001",
            "to_poi_id": "da-lat:poi:002",
            "mode": "walking",
            "travel_minutes": 54,
            "distance_m": 4520.0,
            "source": "openrouteservice",
            "source_url": "https://api.heigit.org/openrouteservice/v2/directions/foot-walking",
            "calculated_at": (now - timedelta(days=2)).isoformat(),
            "route_coordinates": cached_coords,
        }
        with tempfile.TemporaryDirectory() as directory:
            registry, _ = _registry_with_matrix(directory, "da-lat", [cached_route])
            app.dependency_overrides[get_destination_registry] = lambda: registry

            ors_spy = AsyncMock(
                side_effect=AssertionError(
                    "ORS should not be called when 7-day cache has route_coordinates"
                )
            )
            with (
                patch("src.agentic.tools.get_travel_time.tool.ORS_API_KEY", None),
                patch("src.core.setting.ORS_API_KEY", None),
                patch.object(ProviderHttpClient, "request", new=ors_spy),
            ):
                response = self.client.post(
                    "/api/destinations/da-lat/route-paths",
                    json={
                        "legs": [
                            {
                                "from_poi_id": "da-lat:poi:001",
                                "to_poi_id": "da-lat:poi:002",
                                "mode": "walking",
                            }
                        ]
                    },
                )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(len(body["items"]), 1)
        item = body["items"][0]
        self.assertEqual(item["path_status"], "verified")
        self.assertEqual(item["route_coordinates"], cached_coords)
        self.assertEqual(item["distance_m"], 4520.0)
        self.assertEqual(item["travel_minutes"], 54)
        self.assertEqual(item["source"], "openrouteservice")
        ors_spy.assert_not_awaited()

    def test_returns_unavailable_without_fake_geometry_when_ors_unavailable_or_missing_geometry(
        self,
    ) -> None:
        payload = {
            "legs": [
                {
                    "from_poi_id": "da-lat:poi:001",
                    "to_poi_id": "da-lat:poi:002",
                    "mode": "driving",
                }
            ]
        }

        with self.subTest("missing ORS_API_KEY and empty matrix"):
            with tempfile.TemporaryDirectory() as directory:
                registry, _ = _registry_with_matrix(directory, "da-lat", [])
                app.dependency_overrides[get_destination_registry] = lambda: registry
                with (
                    patch("src.agentic.tools.get_travel_time.tool.ORS_API_KEY", None),
                    patch("src.core.setting.ORS_API_KEY", None),
                ):
                    response = self.client.post(
                        "/api/destinations/da-lat/route-paths", json=payload
                    )

            self.assertEqual(response.status_code, 200)
            item = response.json()["items"][0]
            self.assertEqual(item["path_status"], "unavailable")
            self.assertIsNone(item["route_coordinates"])

        with self.subTest("ORS response without geometry field"):
            with tempfile.TemporaryDirectory() as directory:
                registry, _ = _registry_with_matrix(directory, "da-lat", [])
                app.dependency_overrides[get_destination_registry] = lambda: registry
                no_geom_request = AsyncMock(
                    return_value={"routes": [{"summary": {"duration": 540.0, "distance": 3210.0}}]}
                )
                with (
                    patch(
                        "src.agentic.tools.get_travel_time.tool.ORS_API_KEY", "synthetic-test-key"
                    ),
                    patch("src.core.setting.ORS_API_KEY", "synthetic-test-key"),
                    patch.object(ProviderHttpClient, "request", new=no_geom_request),
                ):
                    response = self.client.post(
                        "/api/destinations/da-lat/route-paths", json=payload
                    )

            self.assertEqual(response.status_code, 200)
            item = response.json()["items"][0]
            self.assertEqual(item["path_status"], "unavailable")
            self.assertIsNone(item["route_coordinates"])

        with self.subTest("ORS provider error"):
            with tempfile.TemporaryDirectory() as directory:
                registry, _ = _registry_with_matrix(directory, "da-lat", [])
                app.dependency_overrides[get_destination_registry] = lambda: registry
                failing_request = AsyncMock(
                    side_effect=ToolError("unavailable", "openrouteservice")
                )
                with (
                    patch(
                        "src.agentic.tools.get_travel_time.tool.ORS_API_KEY", "synthetic-test-key"
                    ),
                    patch("src.core.setting.ORS_API_KEY", "synthetic-test-key"),
                    patch.object(ProviderHttpClient, "request", new=failing_request),
                ):
                    response = self.client.post(
                        "/api/destinations/da-lat/route-paths", json=payload
                    )

            self.assertEqual(response.status_code, 200)
            item = response.json()["items"][0]
            self.assertEqual(item["path_status"], "unavailable")
            self.assertIsNone(item["route_coordinates"])

        with self.subTest("expired matrix entry beyond 7-day TTL without ORS_API_KEY"):
            expired_route = {
                "destination_id": "da-lat",
                "from_poi_id": "da-lat:poi:001",
                "to_poi_id": "da-lat:poi:002",
                "mode": "driving",
                "travel_minutes": 15,
                "distance_m": 4520.0,
                "source": "openrouteservice",
                "source_url": "https://api.heigit.org/openrouteservice/v2/directions/driving-car",
                "calculated_at": (datetime.now(UTC) - timedelta(days=10)).isoformat(),
                "route_coordinates": [[11.9028, 108.4489], [11.92, 108.451], [11.9417, 108.4549]],
            }
            with tempfile.TemporaryDirectory() as directory:
                registry, _ = _registry_with_matrix(directory, "da-lat", [expired_route])
                app.dependency_overrides[get_destination_registry] = lambda: registry
                with (
                    patch("src.agentic.tools.get_travel_time.tool.ORS_API_KEY", None),
                    patch("src.core.setting.ORS_API_KEY", None),
                ):
                    response = self.client.post(
                        "/api/destinations/da-lat/route-paths", json=payload
                    )

            self.assertEqual(response.status_code, 200)
            item = response.json()["items"][0]
            self.assertEqual(item["path_status"], "unavailable")
            self.assertIsNone(item["route_coordinates"])

    def test_enforces_destination_isolation_and_poi_catalog_membership(self) -> None:
        unknown_dest = self.client.post(
            "/api/destinations/unknown-city/route-paths",
            json={
                "legs": [
                    {
                        "from_poi_id": "da-lat:poi:001",
                        "to_poi_id": "da-lat:poi:002",
                        "mode": "walking",
                    }
                ]
            },
        )
        self.assertEqual(unknown_dest.status_code, 404)
        self.assertIn("detail", unknown_dest.json())
        self.assertIn("path", unknown_dest.json())
        self.assertIn("timestamp", unknown_dest.json())

        cross_dest_poi = self.client.post(
            "/api/destinations/da-lat/route-paths",
            json={
                "legs": [
                    {
                        "from_poi_id": "nha-trang:poi:001",
                        "to_poi_id": "da-lat:poi:002",
                        "mode": "walking",
                    }
                ]
            },
        )
        self.assertEqual(cross_dest_poi.status_code, 422)
        self.assertIn("detail", cross_dest_poi.json())

        unknown_poi = self.client.post(
            "/api/destinations/da-lat/route-paths",
            json={
                "legs": [
                    {
                        "from_poi_id": "da-lat:poi:999",
                        "to_poi_id": "da-lat:poi:002",
                        "mode": "walking",
                    }
                ]
            },
        )
        self.assertEqual(unknown_poi.status_code, 422)
        self.assertIn("detail", unknown_poi.json())

        empty_legs = self.client.post(
            "/api/destinations/da-lat/route-paths",
            json={"legs": []},
        )
        self.assertEqual(empty_legs.status_code, 422)


if __name__ == "__main__":
    unittest.main()
