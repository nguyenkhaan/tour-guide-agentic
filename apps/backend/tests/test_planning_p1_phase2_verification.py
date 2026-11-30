"""Phase 2 independent verification tests for planning-refactor-p1-backend."""

import asyncio
import copy
import json
import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
from fastapi.testclient import TestClient

from src.agentic.tools.get_travel_time.contract import TravelTimeRequest
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.workflows.intake.contract import TripProfileExtraction
from src.agentic.workflows.intake.nodes.validate_profile import build_trip_profile
from src.agentic.workflows.planning.contract import PlanningResult
from src.app import app
from src.modules.trip.trip_dependency import get_trip_planning_service
from src.modules.trip.trip_planning_service import ItineraryRunStore, TripPlanningService
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import (
    DayPlanDTO,
    DayWeatherDTO,
    ItineraryDTO,
    ItineraryProgressEvent,
    SlotDTO,
    ValidationResult,
    ValidationSummary,
)
from src.shared.trip_profile_dto import TripProfile
from tests.auth_helpers import bearer_headers, use_synthetic_auth
from tests.test_itinerary_run_polling import approved_review
from tests.test_trip_workflow_service import FakeSession, FakeTripService

SERVICE = "src.modules.trip.trip_planning_service"
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _encode_polyline5(points: list[tuple[float, float]]) -> str:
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


SAMPLE_POINTS: list[tuple[float, float]] = [
    (11.9028, 108.4489),
    (11.9287, 108.4531),
    (11.9417, 108.4549),
]
SAMPLE_ENCODED = _encode_polyline5(SAMPLE_POINTS)


def _registry_with_matrix(
    directory: str, destination_id: str, routes: list[dict[str, Any]]
) -> DestinationRegistry:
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
    return registry


class TravelTimeCacheAndFallbackPhase2Tests(unittest.IsolatedAsyncioTestCase):
    async def test_absent_google_key_skips_google_and_uses_ors_directly(self) -> None:
        now = datetime(2026, 11, 13, 10, 0, tzinfo=UTC)
        called_hosts: list[str] = []

        with tempfile.TemporaryDirectory() as directory:
            registry = _registry_with_matrix(directory, "da-lat", [])

            def handler(request: httpx.Request) -> httpx.Response:
                called_hosts.append(request.url.host)
                return httpx.Response(
                    200,
                    json={
                        "routes": [
                            {
                                "summary": {"duration": 420.0, "distance": 2800.0},
                                "geometry": SAMPLE_ENCODED,
                            }
                        ]
                    },
                )

            tool = TravelTimeTool(
                registry,
                ProviderHttpClient(httpx.MockTransport(handler)),
                key_provider=lambda: "synthetic-ors-key",
                google_key_provider=lambda: None,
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

        self.assertEqual(called_hosts, ["api.heigit.org"])
        self.assertEqual(result.source, "openrouteservice")
        self.assertEqual(result.minutes, 7)
        self.assertEqual(result.distance_meters, 2800.0)
        self.assertEqual(len(result.route_coordinates or ()), len(SAMPLE_POINTS))

    async def test_in_memory_7day_cache_and_matrix_fallback_avoid_redundant_http_calls(
        self,
    ) -> None:
        now = [datetime(2026, 11, 13, 10, 0, tzinfo=UTC)]
        cached_route = {
            "destination_id": "da-lat",
            "from_poi_id": "da-lat:poi:001",
            "to_poi_id": "da-lat:poi:002",
            "mode": "driving",
            "travel_minutes": 11,
            "distance_m": 3950.0,
            "route_coordinates": [[lat, lon] for lat, lon in SAMPLE_POINTS],
            "source": "openrouteservice",
            "source_url": "https://api.heigit.org/openrouteservice/v2/directions/driving-car",
            "calculated_at": (now[0] - timedelta(days=2)).isoformat(),
        }

        with tempfile.TemporaryDirectory() as directory:
            registry = _registry_with_matrix(directory, "da-lat", [cached_route])
            http_calls: list[str] = []

            def handler(request: httpx.Request) -> httpx.Response:
                http_calls.append(str(request.url))
                return httpx.Response(
                    200,
                    json={
                        "routes": [
                            {
                                "distanceMeters": 4100,
                                "duration": "660s",
                                "polyline": {"encodedPolyline": SAMPLE_ENCODED},
                            }
                        ]
                    },
                )

            tool = TravelTimeTool(
                registry,
                ProviderHttpClient(httpx.MockTransport(handler)),
                key_provider=lambda: None,
                google_key_provider=lambda: "synthetic-google-key",
                clock=lambda: now[0],
            )
            req = TravelTimeRequest(
                destination_id="da-lat",
                from_poi_id="da-lat:poi:001",
                to_poi_id="da-lat:poi:002",
                mode="driving",
            )
            first = await tool(req)
            self.assertEqual(len(http_calls), 1)
            self.assertEqual(first.source, "google-routes")

            # Second call within 7 days hits in-memory 7-day cache without external HTTP call.
            now[0] += timedelta(days=2)
            second = await tool(req)
            self.assertEqual(len(http_calls), 1)
            self.assertIsNotNone(second.cache_at)
            self.assertEqual(second.distance_meters, 4100.0)
            self.assertEqual(len(second.route_coordinates or ()), len(SAMPLE_POINTS))

            # Separate tool without keys falls back cleanly to fresh 7-day travel_matrix.json.
            matrix_tool = TravelTimeTool(
                registry,
                ProviderHttpClient(httpx.MockTransport(handler)),
                key_provider=lambda: None,
                google_key_provider=lambda: None,
                clock=lambda: now[0],
            )
            from_matrix = await matrix_tool(req)
            self.assertEqual(len(http_calls), 1)
            self.assertEqual(from_matrix.minutes, 11)
            self.assertEqual(from_matrix.distance_meters, 3950.0)
            self.assertEqual(len(from_matrix.route_coordinates or ()), len(SAMPLE_POINTS))


class AsyncRunsAndValidationHttpPhase2Tests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self._saved_overrides = copy.copy(app.dependency_overrides)
        self.client = self.enterContext(TestClient(app, raise_server_exceptions=False))

    def tearDown(self) -> None:
        app.dependency_overrides = self._saved_overrides

    def test_end_to_end_http_run_lifecycle_and_foreign_404_envelope(self) -> None:
        start_day = date(2026, 12, 20)
        extraction = TripProfileExtraction.model_validate(
            {
                "destination_id": "da-lat",
                "start_date": start_day,
                "end_date": start_day,
                "travelers": {"adults": 2},
                "budget_vnd": {"total": 4_000_000},
            }
        )
        profile_dict = build_trip_profile(extraction)[0].model_dump(mode="json")
        log: list[str] = []
        trips = FakeTripService(log, {"profile": profile_dict})
        run_store = ItineraryRunStore()
        service = TripPlanningService(FakeSession(log), trips, run_store=run_store)  # type: ignore[arg-type]
        app.dependency_overrides[get_trip_planning_service] = lambda: service

        weather = DayWeatherDTO(
            date=start_day,
            status="available",
            temp_min_c=15.0,
            temp_max_c=23.5,
            precipitation_mm=1.2,
            weather_code=2,
            condition_vi="Có mây",
            condition_en="Partly cloudy",
            source="open-meteo",
            fetched_at=datetime.now(UTC),
        )

        class _Planner:
            async def plan(
                self,
                profile: TripProfile,
                *,
                trip_id: UUID,
                progress_callback: Any = None,
            ) -> PlanningResult:
                if progress_callback is not None:
                    maybe = progress_callback(
                        ItineraryProgressEvent(
                            stage="gather_facts",
                            round=0,
                            status="completed",
                            destination_id=profile.destination_id,
                        )
                    )
                    if asyncio.iscoroutine(maybe):
                        await maybe
                slot = SlotDTO(
                    slot_id="slot-1",
                    poi_id="da-lat:poi:001",
                    destination_id="da-lat",
                    start_time=datetime(2026, 12, 20, 8, 30, tzinfo=UTC).time(),
                    end_time=datetime(2026, 12, 20, 10, 0, tzinfo=UTC).time(),
                    travel_minutes_from_prev=10,
                    travel_status="verified",
                    travel_mode="driving-car",
                    walking_distance_m_from_prev=None,
                    travel_distance_m_from_prev=2400,
                )
                return PlanningResult(
                    itinerary=ItineraryDTO(
                        trip_id=str(trip_id),
                        destination_id="da-lat",
                        days=(
                            DayPlanDTO(
                                day_number=1,
                                date=start_day,
                                slots=(slot,),
                                weather=weather,
                            ),
                        ),
                    ),
                    validation=ValidationResult(
                        is_valid=True,
                        status="valid",
                        violations=(),
                        summary=ValidationSummary(
                            total_cost_vnd=120_000,
                            has_incomplete_budget=False,
                            total_activity_minutes={1: 90},
                            total_walking_distance_m={1: 0},
                            unverified_walking_legs=0,
                        ),
                    ),
                    planner_rounds=1,
                    weather_status={start_day: "available"},
                    daily_weather={start_day: weather},
                    skill_version="1.1.0",
                )

        with (
            patch(f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{SERVICE}.create_planner_agent", return_value=_Planner()),
            patch(
                f"{SERVICE}.create_planning_review_agent",
                return_value=SimpleNamespace(coordinate=AsyncMock(side_effect=approved_review)),
            ),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            start_resp = self.client.post(
                f"/api/trips/{trips.row.trip_id}/itinerary/runs",
                json={"expected_version": 5},
                headers=bearer_headers("user-a"),
            )
            self.assertEqual(start_resp.status_code, 202)
            run_id = start_resp.json()["run_id"]

            # Foreign user cannot poll or cancel via HTTP (404 envelope).
            foreign_poll = self.client.get(
                f"/api/trips/{trips.row.trip_id}/itinerary/runs/{run_id}",
                headers=bearer_headers("user-b"),
            )
            self.assertEqual(foreign_poll.status_code, 404)
            self.assertEqual(set(foreign_poll.json()), {"path", "timestamp", "detail"})

            foreign_cancel = self.client.post(
                f"/api/trips/{trips.row.trip_id}/itinerary/runs/{run_id}/cancel",
                headers=bearer_headers("user-b"),
            )
            self.assertEqual(foreign_cancel.status_code, 404)
            self.assertEqual(set(foreign_cancel.json()), {"path", "timestamp", "detail"})

            # Owner polls until completed.
            final_body = start_resp.json()
            for _ in range(40):
                poll = self.client.get(
                    f"/api/trips/{trips.row.trip_id}/itinerary/runs/{run_id}",
                    headers=bearer_headers("user-a"),
                )
                self.assertEqual(poll.status_code, 200)
                final_body = poll.json()
                if final_body["status"] != "running":
                    break

        self.assertEqual(final_body["status"], "completed", msg=f"Unexpected body: {final_body}")
        result = final_body["result"]
        self.assertIsNotNone(result)
        self.assertIn(start_day.isoformat(), result["daily_weather"])
        self.assertEqual(
            result["itinerary"]["days"][0]["slots"][0]["travel_distance_m_from_prev"], 2400
        )

    def test_negative_validation_for_route_paths_and_malformed_weather_payload(self) -> None:
        empty_legs = self.client.post(
            "/api/destinations/da-lat/route-paths",
            json={"legs": []},
        )
        self.assertEqual(empty_legs.status_code, 422)

        invalid_mode = self.client.post(
            "/api/destinations/da-lat/route-paths",
            json={
                "legs": [
                    {
                        "from_poi_id": "da-lat:poi:001",
                        "to_poi_id": "da-lat:poi:002",
                        "mode": "teleport",
                    }
                ]
            },
        )
        self.assertEqual(invalid_mode.status_code, 422)

        target = datetime.now(VN_TZ).date() + timedelta(days=1)
        malformed_http = AsyncMock(return_value={"unexpected": "shape"})
        with patch.object(ProviderHttpClient, "request", new=malformed_http):
            weather_resp = self.client.get(
                f"/api/destinations/da-lat/weather?target_date={target.isoformat()}"
            )

        self.assertEqual(weather_resp.status_code, 200)
        weather = weather_resp.json()["weather"]
        self.assertEqual(weather["status"], "unavailable")
        self.assertIsNone(weather["temp_min_c"])
        self.assertIsNone(weather["temp_max_c"])
        self.assertIsNone(weather["precipitation_mm"])
        self.assertIsNone(weather["weather_code"])


if __name__ == "__main__":
    unittest.main()
