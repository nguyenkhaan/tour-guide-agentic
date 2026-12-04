import json
import unittest
from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import yaml

from scripts import build_travel_matrix as matrix_builder
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.check_restricted_area.tool import CheckRestrictedAreaTool
from src.agentic.tools.get_opening_hours.tool import GetOpeningHoursTool
from src.agentic.tools.get_poi.tool import GetPoiTool
from src.agentic.tools.get_travel_time.contract import TravelTimeRequest
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.contract import WeatherForecastRequest
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.trace.event_recorder import TraceRecorder
from src.services.destination_registry import DestinationRegistry


def checked_in_matrix_registry():
    destinations = DestinationRegistry()
    manifests = {}
    for summary in destinations.catalog():
        destination_id = summary.destination_id
        matrix = json.loads(
            destinations.data_path(destination_id, "travel_matrix_path").read_text(encoding="utf-8")
        )
        manifests[destination_id] = destinations.get(destination_id).model_copy(
            update={"data_version": matrix["data_version"]}
        )
    destinations.get = unittest.mock.Mock(side_effect=manifests.__getitem__)
    return destinations


class GatewayTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # These ORS/matrix fixtures must not pick up the developer's Google credential.
        google = patch("src.agentic.tools.get_travel_time.tool.setting.GOOGLE_MAPS_API_KEY", None)
        google.start()
        self.addCleanup(google.stop)

    def test_matrix_builder_uses_all_current_destination_pois(self) -> None:
        destinations = DestinationRegistry()

        for destination_id in ("da-lat", "nha-trang"):
            with self.subTest(destination=destination_id):
                try:
                    poi_ids = matrix_builder._matrix_poi_ids(destinations, destination_id)
                except AttributeError as error:
                    self.fail(f"matrix builder has no current-catalog selector: {error}")
                self.assertEqual(len(poi_ids), 42)
                self.assertEqual({poi_id.split(":", 2)[0] for poi_id in poi_ids}, {destination_id})

    async def test_every_checked_in_matrix_route_is_readable_and_sourced(self):
        destinations = checked_in_matrix_registry()
        for destination_id in ("da-lat", "nha-trang"):
            document = json.loads(
                destinations.data_path(destination_id, "travel_matrix_path").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(
                document["data_version"], destinations.get(destination_id).data_version
            )
            at = datetime.fromisoformat(document["routes"][0]["calculated_at"])
            tool = TravelTimeTool(
                destinations,
                ProviderHttpClient(),
                key_provider=lambda: None,
                clock=lambda: at + timedelta(days=1),
            )
            for route in document["routes"]:
                with self.subTest(
                    destination=destination_id, route=route["from_poi_id"], mode=route["mode"]
                ):
                    at = datetime.fromisoformat(route["calculated_at"])
                    result = await tool(
                        TravelTimeRequest(
                            destination_id=destination_id,
                            from_poi_id=route["from_poi_id"],
                            to_poi_id=route["to_poi_id"],
                            mode=route["mode"],
                        )
                    )
                    self.assertEqual(result.source, "openrouteservice")
                    self.assertEqual(result.calculated_at, at)
                    self.assertTrue(result.fallback_used)

    async def test_matrix_rejects_unverified_duplicate_and_malformed_routes(self):
        destinations = DestinationRegistry()
        original_path = destinations.data_path
        sample = json.loads(
            original_path("da-lat", "travel_matrix_path").read_text(encoding="utf-8")
        )
        route = sample["routes"][0]
        calculated = datetime.fromisoformat(route["calculated_at"])
        request = TravelTimeRequest(
            destination_id="da-lat",
            from_poi_id=route["from_poi_id"],
            to_poi_id=route["to_poi_id"],
            mode=route["mode"],
        )
        variants = {
            "unverified source": {"source": "manual"},
            "wrong source URL": {"source_url": "https://example.com/directions"},
            "wrong destination": {"destination_id": "nha-trang"},
            "wrong POI namespace": {"to_poi_id": "nha-trang:poi:001"},
            "bad timestamp": {"calculated_at": "invalid"},
            "naive timestamp": {"calculated_at": calculated.replace(tzinfo=None).isoformat()},
            "nonfinite distance": {"distance_m": float("inf")},
        }
        with TemporaryDirectory() as directory:
            matrix_path = Path(directory) / "matrix.json"

            def path_for(destination_id, field):
                if field == "travel_matrix_path":
                    return matrix_path
                return original_path(destination_id, field)

            with patch.object(destinations, "data_path", side_effect=path_for):
                tool = TravelTimeTool(
                    destinations,
                    ProviderHttpClient(),
                    key_provider=lambda: None,
                    clock=lambda: calculated + timedelta(days=1),
                )
                for label, edits in variants.items():
                    with self.subTest(case=label):
                        changed = dict(route, **edits)
                        document = {
                            "destination_id": "da-lat",
                            "data_version": destinations.get("da-lat").data_version,
                            "routes": [changed],
                        }
                        matrix_path.write_text(json.dumps(document), encoding="utf-8")
                        with self.assertRaises(ToolError) as error:
                            await tool(request)
                        self.assertEqual(error.exception.code, "invalid_data")

                document["routes"] = [deepcopy(route), deepcopy(route)]
                matrix_path.write_text(json.dumps(document), encoding="utf-8")
                with self.assertRaises(ToolError) as duplicate:
                    await tool(request)
                self.assertEqual(duplicate.exception.code, "invalid_data")

                document["routes"] = []
                matrix_path.write_text(json.dumps(document), encoding="utf-8")
                with self.assertRaises(ToolError) as missing:
                    await tool(request)
                self.assertEqual(missing.exception.code, "unavailable")

    async def test_matrix_fallback_accepts_openrouteservice_matrix_source(self):
        destinations = DestinationRegistry()
        original_path = destinations.data_path
        route = json.loads(
            original_path("da-lat", "travel_matrix_path").read_text(encoding="utf-8")
        )["routes"][0]
        calculated = datetime.fromisoformat(route["calculated_at"])
        route = dict(
            route,
            source_url="https://api.heigit.org/openrouteservice/v2/matrix/foot-walking",
        )

        with TemporaryDirectory() as directory:
            matrix_path = Path(directory) / "matrix.json"
            matrix_path.write_text(
                json.dumps(
                    {
                        "destination_id": "da-lat",
                        "data_version": destinations.get("da-lat").data_version,
                        "routes": [route],
                    }
                ),
                encoding="utf-8",
            )

            def path_for(destination_id, field):
                if field == "travel_matrix_path":
                    return matrix_path
                return original_path(destination_id, field)

            with patch.object(destinations, "data_path", side_effect=path_for):
                tool = TravelTimeTool(
                    destinations,
                    ProviderHttpClient(),
                    key_provider=lambda: None,
                    clock=lambda: calculated + timedelta(days=1),
                )
                result = await tool(
                    TravelTimeRequest(
                        destination_id="da-lat",
                        from_poi_id=route["from_poi_id"],
                        to_poi_id=route["to_poi_id"],
                        mode=route["mode"],
                    )
                )

        self.assertEqual(
            str(result.source_url),
            "https://api.heigit.org/openrouteservice/v2/matrix/foot-walking",
        )

    async def test_matrix_ttl_is_exclusive_at_exactly_seven_days(self):
        destinations = checked_in_matrix_registry()
        route = json.loads(
            destinations.data_path("da-lat", "travel_matrix_path").read_text(encoding="utf-8")
        )["routes"][0]
        timestamp = datetime.fromisoformat(route["calculated_at"])
        now = [timestamp + timedelta(days=7) - timedelta(microseconds=1)]
        tool = TravelTimeTool(
            destinations, ProviderHttpClient(), key_provider=lambda: None, clock=lambda: now[0]
        )
        request = TravelTimeRequest(
            destination_id="da-lat",
            from_poi_id=route["from_poi_id"],
            to_poi_id=route["to_poi_id"],
            mode=route["mode"],
        )
        self.assertTrue((await tool(request)).fallback_used)
        now[0] = timestamp + timedelta(days=7)
        with self.assertRaises(ToolError) as expired:
            await tool(request)
        self.assertEqual(expired.exception.code, "unavailable")

    async def test_partial_refresh_preserves_valid_old_routes_and_failed_refresh_keeps_file(self):
        destinations = DestinationRegistry()
        original_path = destinations.data_path
        timestamp = datetime.now(UTC)
        from_id, to_id = "da-lat:poi:001", "da-lat:poi:002"
        source_url = "https://api.heigit.org/openrouteservice/v2/directions/foot-walking"
        retained = {
            "destination_id": "da-lat",
            "from_poi_id": to_id,
            "to_poi_id": from_id,
            "mode": "walking",
            "travel_minutes": 12,
            "distance_m": 1000.0,
            "source": "openrouteservice",
            "source_url": source_url,
            "calculated_at": (timestamp - timedelta(days=1)).isoformat(),
        }
        expired = dict(
            retained,
            mode="driving",
            calculated_at=(timestamp - timedelta(days=8)).isoformat(),
            source_url="https://api.heigit.org/openrouteservice/v2/directions/driving-car",
        )
        successes = [True]

        async def synthetic_matrix_request(_self, method, url, *, source, **kwargs):
            self.assertEqual(method, "POST")
            self.assertEqual(source, "openrouteservice")
            self.assertIn("/openrouteservice/v2/matrix/", url)
            payload = kwargs["json"]
            source_indexes = tuple(payload["sources"])
            if not successes[0] or source_indexes != (0,):
                raise ToolError("unavailable", "openrouteservice")
            location_count = len(payload["locations"])
            return {
                "durations": [
                    [
                        0 if source_index == target_index else 18 * 60
                        for target_index in range(location_count)
                    ]
                    for source_index in source_indexes
                ],
                "distances": [
                    [
                        0 if source_index == target_index else 2000.0
                        for target_index in range(location_count)
                    ]
                    for source_index in source_indexes
                ],
            }

        with TemporaryDirectory() as directory:
            matrix_path = Path(directory) / "matrix.json"
            matrix_path.write_text(
                json.dumps(
                    {
                        "destination_id": "da-lat",
                        "data_version": destinations.get("da-lat").data_version,
                        "routes": [retained, expired],
                    }
                ),
                encoding="utf-8",
            )

            def path_for(destination_id, field):
                if field == "travel_matrix_path":
                    return matrix_path
                return original_path(destination_id, field)

            with (
                patch.object(destinations, "data_path", side_effect=path_for),
                patch.object(matrix_builder, "DestinationRegistry", return_value=destinations),
                patch.object(matrix_builder, "_matrix_poi_ids", return_value=(from_id, to_id)),
                patch.object(matrix_builder, "_matrix_source_batches", return_value=((0,), (1,))),
                patch.object(matrix_builder, "ORS_API_KEY", "synthetic-test-key"),
                patch.object(matrix_builder.asyncio, "sleep", new=unittest.mock.AsyncMock()),
                patch.object(ProviderHttpClient, "request", new=synthetic_matrix_request),
            ):
                saved, failed = await matrix_builder.build_matrix("da-lat")
                self.assertEqual((saved, failed), (3, 2))
                document = json.loads(matrix_path.read_text(encoding="utf-8"))
                self.assertEqual(len(document["routes"]), 3)
                self.assertIn(retained, document["routes"])
                self.assertNotIn(expired, document["routes"])

                before_failure = matrix_path.read_bytes()
                successes[0] = False
                with self.assertRaises(RuntimeError):
                    await matrix_builder.build_matrix("da-lat")
                self.assertEqual(matrix_path.read_bytes(), before_failure)

    async def test_checked_in_matrix_falls_back_after_restart_for_each_destination(self):
        destinations = checked_in_matrix_registry()
        for destination_id in ("da-lat", "nha-trang"):
            matrix = json.loads(
                destinations.data_path(destination_id, "travel_matrix_path").read_text(
                    encoding="utf-8"
                )
            )
            route = matrix["routes"][0]
            cache_time = datetime.fromisoformat(route["calculated_at"]) + timedelta(days=1)
            tool = TravelTimeTool(
                destinations,
                ProviderHttpClient(httpx.MockTransport(lambda _: httpx.Response(503))),
                key_provider=lambda: None,
                clock=lambda: cache_time,
            )
            result = await tool(
                TravelTimeRequest(
                    destination_id=destination_id,
                    from_poi_id=route["from_poi_id"],
                    to_poi_id=route["to_poi_id"],
                    mode=route["mode"],
                )
            )
            self.assertTrue(result.fallback_used)
            self.assertEqual(result.minutes, route["travel_minutes"])
            self.assertIsNotNone(result.cache_at)

    async def test_expanded_catalog_does_not_use_previous_version_matrix(self):
        destinations = DestinationRegistry()
        expanded = {
            item.destination_id: destinations.get(item.destination_id).model_copy(
                update={
                    "data_version": destinations.get(item.destination_id).data_version + "-expanded"
                }
            )
            for item in destinations.catalog()
        }
        destinations.get = unittest.mock.Mock(side_effect=expanded.__getitem__)
        for destination_id in ("da-lat", "nha-trang"):
            matrix = json.loads(
                destinations.data_path(destination_id, "travel_matrix_path").read_text(
                    encoding="utf-8"
                )
            )
            self.assertNotEqual(
                matrix["data_version"], destinations.get(destination_id).data_version
            )
            route = matrix["routes"][0]
            tool = TravelTimeTool(
                destinations,
                ProviderHttpClient(),
                key_provider=lambda: None,
                clock=lambda: datetime.fromisoformat(route["calculated_at"]) + timedelta(days=1),
            )
            with self.assertRaises(ToolError) as error:
                await tool(
                    TravelTimeRequest(
                        destination_id=destination_id,
                        from_poi_id=route["from_poi_id"],
                        to_poi_id=route["to_poi_id"],
                        mode=route["mode"],
                    )
                )
            self.assertEqual(error.exception.code, "unavailable")

    async def test_registry_invocation_traces_routing_source_and_cache(self):
        destinations = DestinationRegistry()
        http = ProviderHttpClient(
            httpx.MockTransport(
                lambda _: httpx.Response(
                    200, json={"routes": [{"summary": {"duration": 601.0, "distance": 1234.0}}]}
                )
            )
        )
        travel = TravelTimeTool(destinations, http, key_provider=lambda: "synthetic-test-key")
        registry = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            WeatherForecastTool(destinations, http),
            travel=travel,
        )
        context = AuthenticatedRunContext(
            user_id="synthetic-user", trip_id=uuid4(), destination_id="da-lat"
        )
        events = []

        async def sink(event):
            events.append(event)

        trace = TraceRecorder(context, sink)
        args = {"from_poi_id": "da-lat:poi:001", "to_poi_id": "da-lat:poi:002", "mode": "walking"}
        first = await registry.invoke(
            "get_travel_time", args, context=context, trace=trace, node="test"
        )
        cached = await registry.invoke(
            "get_travel_time", args, context=context, trace=trace, node="test"
        )
        self.assertEqual((first.minutes, cached.minutes), (11, 11))
        self.assertEqual([event.payload.source for event in events], ["openrouteservice"] * 2)
        self.assertIsNotNone(events[0].payload.fetched_at)
        self.assertIsNone(events[0].payload.cache_at)
        self.assertIsNotNone(events[1].payload.cache_at)
        self.assertFalse(events[1].payload.fallback_used)
        with self.assertRaises(ToolError) as invalid:
            await registry.invoke(
                "get_poi",
                {"poi_id": "da-lat:poi:001", "destination_id": "nha-trang"},
                context=context,
                trace=trace,
                node="test",
            )
        self.assertEqual(invalid.exception.code, "invalid_data")
        self.assertEqual(events[-1].payload.code, "invalid_data")

    async def test_repo_poi_hours_and_destination_rejection(self):
        destinations = DestinationRegistry()
        poi = await GetPoiTool(destinations)("da-lat", "da-lat:poi:002")
        self.assertEqual(poi.poi_id, "da-lat:poi:002")
        self.assertEqual((poi.ticket_price_vnd, poi.price_status), (0, "verified"))
        hours = await GetOpeningHoursTool(destinations)("da-lat", poi.poi_id, date(2026, 11, 12))
        self.assertEqual((hours.opening_hours, hours.status), ("Mo-Su 07:00-17:30", "verified"))
        for tool in (GetPoiTool(destinations), GetOpeningHoursTool(destinations)):
            with self.assertRaises(ToolError) as error:
                if isinstance(tool, GetOpeningHoursTool):
                    await tool("da-lat", "nha-trang:poi:002", date(2026, 11, 12))
                else:
                    await tool("da-lat", "nha-trang:poi:002")
            self.assertEqual(error.exception.code, "not_found")

    async def test_poi_and_hours_reject_invalid_repo_data(self):
        destinations = DestinationRegistry()
        real_data_path = destinations.data_path
        original = yaml.safe_load(real_data_path("da-lat", "poi_path").read_text(encoding="utf-8"))
        original["pois"][0]["lat"] = 100
        with TemporaryDirectory() as directory:
            fixture = Path(directory) / "pois.yaml"
            fixture.write_text(yaml.safe_dump(original), encoding="utf-8")

            def path_for(destination_id, field):
                if field == "poi_path":
                    return fixture
                return real_data_path(destination_id, field)

            with patch.object(destinations, "data_path", side_effect=path_for):
                with self.assertRaises(ToolError) as poi_error:
                    await GetPoiTool(destinations)("da-lat", "da-lat:poi:001")
                self.assertEqual(poi_error.exception.code, "invalid_data")
                with self.assertRaises(ToolError) as hours_error:
                    await GetOpeningHoursTool(destinations)(
                        "da-lat", "da-lat:poi:001", date(2026, 11, 12)
                    )
                self.assertEqual(hours_error.exception.code, "invalid_data")

    async def test_active_restrictions_detect_nearby_and_reject_cross_destination(self):
        tool = CheckRestrictedAreaTool(DestinationRegistry())
        nearby_da_lat = tool.list_nearby_active_areas("da-lat", "da-lat:poi:001", radius_m=50.0)
        self.assertEqual(
            {area.area_id for area, _ in nearby_da_lat},
            {"da-lat:hazard:deo-prenn", "da-lat:hazard:thac-datanla"},
        )
        self.assertTrue(all(distance <= 50.0 for _, distance in nearby_da_lat))
        outside_da_lat = tool.list_nearby_active_areas("da-lat", "da-lat:poi:002", radius_m=50.0)
        self.assertEqual(outside_da_lat, ())
        with self.assertRaises(ToolError) as error:
            await tool("da-lat", "nha-trang:poi:001")
        self.assertEqual(error.exception.code, "not_found")

    async def test_each_destination_has_five_active_restrictions_with_real_geometry(self):
        destinations = DestinationRegistry()
        restriction = CheckRestrictedAreaTool(destinations)
        expected_nearby_50m = {
            "da-lat": {
                "da-lat:poi:001": "da-lat:hazard:deo-prenn",
                "da-lat:poi:009": "da-lat:hazard:ho-xuan-huong",
            },
            "nha-trang": {
                "nha-trang:poi:005": "nha-trang:hazard:hon-chong",
                "nha-trang:poi:008": "nha-trang:hazard:hon-mun",
                "nha-trang:poi:011": "nha-trang:hazard:vinh-nha-trang",
            },
        }
        expected_clear = {
            "da-lat": ("da-lat:poi:002", "da-lat:poi:028"),
            "nha-trang": ("nha-trang:poi:001", "nha-trang:poi:033"),
        }
        for destination_id, poi_expectations in expected_nearby_50m.items():
            active_areas = restriction.list_active_areas(destination_id)
            self.assertGreaterEqual(len(active_areas), 5)
            self.assertTrue(all(a.geometry_type in {"circle", "polygon"} for a in active_areas))
            for poi_id, expected_area_id in poi_expectations.items():
                nearby = restriction.list_nearby_active_areas(destination_id, poi_id, radius_m=50.0)
                self.assertIn(
                    expected_area_id,
                    [area.area_id for area, _ in nearby],
                    poi_id,
                )
            for safe_poi_id in expected_clear[destination_id]:
                safe_result = await restriction(destination_id, safe_poi_id)
                self.assertEqual(safe_result.status, "unknown", safe_poi_id)
                self.assertEqual(
                    restriction.list_nearby_active_areas(
                        destination_id, safe_poi_id, radius_m=50.0
                    ),
                    (),
                    safe_poi_id,
                )

    async def test_landmark_pin_cannot_be_promoted_to_active_or_cross_destination(self):
        destinations = DestinationRegistry()
        real_data_path = destinations.data_path
        original = yaml.safe_load(
            real_data_path("da-lat", "restrictions_path").read_text(encoding="utf-8")
        )
        with TemporaryDirectory() as directory:
            fixture = Path(directory) / "restrictions.yaml"

            def path_for(destination_id, field):
                if field == "restrictions_path":
                    return fixture
                return real_data_path(destination_id, field)

            with patch.object(destinations, "data_path", side_effect=path_for):
                pin_only = dict(original["restrictions"][0])
                pin_only["geometry_type"] = "point"
                pin_only["geometry_scope"] = "landmark_pin"
                pin_only["radius_meters"] = None
                pin_only["status"] = "active"
                fixture.write_text(yaml.safe_dump({"restrictions": [pin_only]}), encoding="utf-8")
                result = await CheckRestrictedAreaTool(destinations)("da-lat", "da-lat:poi:001")
                self.assertEqual(result.status, "unknown")
                pin_only["destination_id"] = "nha-trang"
                fixture.write_text(yaml.safe_dump({"restrictions": [pin_only]}), encoding="utf-8")
                with self.assertRaises(ToolError) as error:
                    await CheckRestrictedAreaTool(destinations)("da-lat", "da-lat:poi:001")
                self.assertEqual(error.exception.code, "invalid_data")

    async def test_restriction_checks_reuse_yaml_across_dalat_pois(self):
        destinations = DestinationRegistry()
        destination_id = "da-lat"
        pois = destinations.list_pois(destination_id)
        self.assertGreater(len(pois), 1)
        restrictions = CheckRestrictedAreaTool(destinations)
        restrictions.list_active_areas(destination_id)

        with patch.object(yaml, "safe_load", wraps=yaml.safe_load) as read_yaml:
            started = perf_counter()
            for poi in pois:
                await restrictions(destination_id, poi["poi_id"])
            elapsed = perf_counter() - started

        read_yaml.assert_not_called()
        self.assertLess(elapsed, 1, f"{len(pois)} restriction checks took {elapsed:.3f}s")

    async def test_approved_official_circle_only_blocks_while_effective(self):
        now = datetime(2026, 11, 12, tzinfo=UTC)
        destinations = DestinationRegistry()
        original_path = destinations.data_path
        alert_url = "https://example.org/official-alert"
        area = {
            "area_id": "da-lat:hazard:verified",
            "destination_id": "da-lat",
            "area_kind": "active_restriction",
            "status": "active",
            "warning_level": "high",
            "published_at": (now - timedelta(days=2)).isoformat(),
            "effective_from": (now - timedelta(days=1)).isoformat(),
            "effective_until": (now + timedelta(days=1)).isoformat(),
            "geometry_type": "circle",
            "geometry_scope": "hazard_boundary",
            "center": {"lat": 11.9028, "lon": 108.4489},
            "radius_meters": 100,
            "geometry_source": alert_url,
            "source_url": alert_url,
            "source_evidence_type": "official_warning",
            "source_review_status": "approved",
        }
        inventory = {
            "sources": [
                *yaml.safe_load(
                    original_path("da-lat", "sources_path").read_text(encoding="utf-8")
                )["sources"],
                {
                    "destination_id": "da-lat",
                    "url": alert_url,
                    "status": "approved",
                    "reviewer": "synthetic-reviewer",
                },
            ]
        }
        with TemporaryDirectory() as directory:
            restriction_path = Path(directory) / "restrictions.yaml"
            inventory_path = Path(directory) / "inventory.yaml"
            inventory_path.write_text(yaml.safe_dump(inventory), encoding="utf-8")

            def path_for(destination_id, field):
                if field == "restrictions_path":
                    return restriction_path
                if field == "sources_path":
                    return inventory_path
                return original_path(destination_id, field)

            with patch.object(destinations, "data_path", side_effect=path_for):
                restriction_path.write_text(
                    yaml.safe_dump({"restrictions": [area]}), encoding="utf-8"
                )
                current = now
                restrictions = CheckRestrictedAreaTool(destinations, clock=lambda: current)
                result = await restrictions("da-lat", "da-lat:poi:001")
                self.assertEqual(result.status, "active")
                self.assertEqual(result.matched_areas[0].area_id, area["area_id"])
                current = now + timedelta(days=2)
                expired = await restrictions("da-lat", "da-lat:poi:001")
                self.assertEqual(expired.status, "unknown")
                current = now
                area["geometry_scope"] = "landmark_pin"
                restriction_path.write_text(
                    yaml.safe_dump({"restrictions": [area]}), encoding="utf-8"
                )
                pin = await restrictions("da-lat", "da-lat:poi:001")
                self.assertEqual(pin.status, "unknown")
                area["geometry_scope"] = "hazard_boundary"
                area["geometry_type"] = "polygon"
                area["center"] = None
                area["radius_meters"] = None
                area["polygon"] = [
                    {"lat": 11.902, "lon": 108.448},
                    {"lat": 11.902, "lon": 108.450},
                    {"lat": 11.904, "lon": 108.450},
                    {"lat": 11.904, "lon": 108.448},
                ]
                restriction_path.write_text(
                    yaml.safe_dump({"restrictions": [area]}), encoding="utf-8"
                )
                polygon = await restrictions("da-lat", "da-lat:poi:001")
                self.assertEqual(polygon.status, "active")
                inventory["sources"][-1]["status"] = "needs_review"
                inventory_path.write_text(yaml.safe_dump(inventory), encoding="utf-8")
                unreviewed = await restrictions("da-lat", "da-lat:poi:001")
                self.assertEqual(unreviewed.status, "unknown")

    async def test_routing_success_cache_stale_and_cross_destination(self):
        calls = []
        now = [datetime(2099, 1, 1, tzinfo=UTC)]

        def response(request):
            calls.append(request)
            if len(calls) > 1:
                return httpx.Response(429)
            return httpx.Response(
                200, json={"routes": [{"summary": {"duration": 601.0, "distance": 1234.0}}]}
            )

        tool = TravelTimeTool(
            DestinationRegistry(),
            ProviderHttpClient(httpx.MockTransport(response), sleep=unittest.mock.AsyncMock()),
            key_provider=lambda: "synthetic-test-key",
            clock=lambda: now[0],
        )
        tool._matrix_entry = unittest.mock.Mock(return_value=None)
        request = TravelTimeRequest(
            destination_id="da-lat",
            from_poi_id="da-lat:poi:001",
            to_poi_id="da-lat:poi:002",
            mode="walking",
        )
        first = await tool(request)
        self.assertEqual(
            (first.minutes, first.distance_meters, first.fallback_used), (11, 1234.0, False)
        )
        self.assertEqual(calls[0].url.path, "/openrouteservice/v2/directions/foot-walking")
        self.assertEqual(calls[0].headers["Authorization"], "synthetic-test-key")
        now[0] += timedelta(minutes=1)
        cached = await tool(request)
        self.assertIsNotNone(cached.cache_at)
        self.assertEqual(len(calls), 1)
        with self.assertRaises(ToolError) as cross:
            await tool(
                TravelTimeRequest(
                    destination_id="nha-trang",
                    from_poi_id="da-lat:poi:001",
                    to_poi_id="nha-trang:poi:002",
                    mode="walking",
                )
            )
        self.assertEqual(cross.exception.code, "not_found")
        now[0] += timedelta(days=1)
        self.assertIsNotNone((await tool(request)).cache_at)
        self.assertEqual(len(calls), 1)
        now[0] += timedelta(days=8)
        with self.assertRaises(ToolError) as stale:
            await tool(request)
        self.assertEqual(stale.exception.code, "unavailable")

    async def test_routing_uses_only_fresh_destination_matrix_on_quota_error(self):
        now = datetime(2026, 11, 12, tzinfo=UTC)
        destinations = DestinationRegistry()
        real_data_path = destinations.data_path
        with TemporaryDirectory() as directory:
            matrix_path = Path(directory) / "matrix.json"
            matrix_path.write_text(
                json.dumps(
                    {
                        "destination_id": "da-lat",
                        "data_version": destinations.get("da-lat").data_version,
                        "routes": [
                            {
                                "destination_id": "da-lat",
                                "from_poi_id": "da-lat:poi:001",
                                "to_poi_id": "da-lat:poi:002",
                                "mode": "walking",
                                "travel_minutes": 19,
                                "distance_m": 2300,
                                "source": "openrouteservice",
                                "source_url": "https://api.heigit.org/openrouteservice/v2/directions/foot-walking",
                                "calculated_at": now.isoformat(),
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            def path_for(destination_id, field):
                if field == "travel_matrix_path":
                    return matrix_path
                return real_data_path(destination_id, field)

            with patch.object(destinations, "data_path", side_effect=path_for):
                http = ProviderHttpClient(
                    httpx.MockTransport(lambda _: httpx.Response(429)),
                    sleep=unittest.mock.AsyncMock(),
                )
                tool = TravelTimeTool(
                    destinations, http, key_provider=lambda: "synthetic-test-key", clock=lambda: now
                )
                request = TravelTimeRequest(
                    destination_id="da-lat",
                    from_poi_id="da-lat:poi:001",
                    to_poi_id="da-lat:poi:002",
                    mode="walking",
                )
                result = await tool(request)
                self.assertEqual(
                    (result.minutes, result.fallback_used, result.cache_at), (19, True, now)
                )
                stale_document = json.loads(matrix_path.read_text(encoding="utf-8"))
                stale_document["data_version"] = "outdated"
                matrix_path.write_text(json.dumps(stale_document), encoding="utf-8")
                fresh_tool = TravelTimeTool(
                    destinations, http, key_provider=lambda: None, clock=lambda: now
                )
                with self.assertRaises(ToolError) as stale:
                    await fresh_tool(request)
                self.assertEqual(stale.exception.code, "unavailable")

    async def test_routing_invalid_response_does_not_fill_cache(self):
        http = ProviderHttpClient(
            httpx.MockTransport(
                lambda _: httpx.Response(
                    200, json={"routes": [{"summary": {"duration": -1, "distance": 3}}]}
                )
            )
        )
        tool = TravelTimeTool(
            DestinationRegistry(), http, key_provider=lambda: "synthetic-test-key"
        )
        request = TravelTimeRequest(
            destination_id="da-lat",
            from_poi_id="da-lat:poi:001",
            to_poi_id="da-lat:poi:002",
            mode="walking",
        )
        with self.assertRaises(ToolError) as error:
            await tool(request)
        self.assertEqual(error.exception.code, "invalid_data")

    async def test_routing_timeout_retries_once_then_is_unavailable(self):
        attempts = []

        def timeout(http_request):
            attempts.append(http_request)
            raise httpx.ReadTimeout("synthetic timeout", request=http_request)

        tool = TravelTimeTool(
            DestinationRegistry(),
            ProviderHttpClient(httpx.MockTransport(timeout)),
            key_provider=lambda: "synthetic-test-key",
        )
        request = TravelTimeRequest(
            destination_id="da-lat",
            from_poi_id="da-lat:poi:001",
            to_poi_id="da-lat:poi:002",
            mode="walking",
        )
        with self.assertRaises(ToolError) as error:
            await tool(request)
        self.assertEqual(error.exception.code, "unavailable")
        self.assertEqual(len(attempts), 2)

    async def test_weather_timeout_without_cache_is_unavailable(self):
        attempts = []

        def timeout(request):
            attempts.append(request)
            raise httpx.ReadTimeout("synthetic timeout", request=request)

        weather = WeatherForecastTool(
            DestinationRegistry(), ProviderHttpClient(httpx.MockTransport(timeout))
        )
        with self.assertRaises(ToolError) as error:
            await weather(
                WeatherForecastRequest(
                    destination_id="da-lat",
                    date=datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date(),
                )
            )
        self.assertEqual(error.exception.code, "unavailable")
        self.assertEqual(len(attempts), 2)

    async def test_weather_quota_and_anomalous_temperature(self):
        today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
        request = WeatherForecastRequest(destination_id="da-lat", date=today)
        attempts = []

        def quota(http_request):
            attempts.append(http_request)
            return httpx.Response(429)

        weather = WeatherForecastTool(
            DestinationRegistry(),
            ProviderHttpClient(httpx.MockTransport(quota), sleep=unittest.mock.AsyncMock()),
        )
        with self.assertRaises(ToolError) as unavailable:
            await weather(request)
        self.assertEqual(unavailable.exception.code, "unavailable")
        self.assertEqual(len(attempts), 2)

        local_time = today
        payload = {
            "timezone": "Asia/Ho_Chi_Minh",
            "hourly_units": {"temperature_2m": "°C", "precipitation": "mm"},
            "hourly": {
                "time": [f"{local_time.isoformat()}T{hour:02}:00" for hour in range(24)],
                "temperature_2m": [48.0] * 24,
                "precipitation": [0.0] * 24,
                "weather_code": [1] * 24,
            },
        }
        anomaly = WeatherForecastTool(
            DestinationRegistry(),
            ProviderHttpClient(httpx.MockTransport(lambda _: httpx.Response(200, json=payload))),
        )
        with self.assertRaises(ToolError) as invalid:
            await anomaly(WeatherForecastRequest(destination_id="da-lat", date=local_time))
        self.assertEqual(invalid.exception.code, "invalid_data")
