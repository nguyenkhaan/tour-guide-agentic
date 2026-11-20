"""Blind spec-first tests for Google Routes API, ORS fallback, and SlotDTO.travel_distance_m_from_prev."""

import copy
import json
import os
import tempfile
import unittest
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda
from pydantic import ValidationError

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.get_travel_time.contract import TravelTimeOutput, TravelTimeRequest
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastOutput,
    WeatherForecastRequest,
    WeatherHour,
)
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.planning.contract import (
    PlannerDraft,
    PlannerDraftDay,
    PlannerDraftStop,
)
from src.agentic.workflows.planning.graph import build_planner_agent
from src.app import app
from src.core import setting
from src.modules.guide.destination_router import get_destination_registry
from src.services.destination_registry import REPOSITORY_ROOT, DestinationRegistry
from src.shared.itinerary_dto import SlotDTO
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile

SYNTHETIC_GOOGLE_CREDENTIAL = "synthetic-google-routes-credential"
SYNTHETIC_ORS_CREDENTIAL = "synthetic-ors-routing-credential"
GOOGLE_ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"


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
    (11.9154, 108.4508),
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


class GoogleRoutesSettingsAndAllowlistTests(unittest.IsolatedAsyncioTestCase):
    def test_env_example_and_settings_declare_google_maps_api_key(self) -> None:
        env_example = (REPOSITORY_ROOT / "apps" / "backend" / ".env.example").read_text(
            encoding="utf-8"
        )
        self.assertIn("GOOGLE_MAPS_API_KEY=", env_example)
        self.assertTrue(hasattr(setting, "GOOGLE_MAPS_API_KEY"))

    async def test_provider_http_client_allows_google_routes_compute_routes(self) -> None:
        seen_urls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen_urls.append(str(request.url))
            return httpx.Response(200, json={"routes": []})

        client = ProviderHttpClient(httpx.MockTransport(handler))
        response = await client.request(
            "POST",
            GOOGLE_ROUTES_URL,
            source="google-routes",
            json={"origin": {}, "destination": {}},
        )
        self.assertEqual(response, {"routes": []})
        self.assertEqual(seen_urls, [GOOGLE_ROUTES_URL])


class TravelTimeToolGoogleRoutesTests(unittest.IsolatedAsyncioTestCase):
    async def test_uses_google_routes_when_key_configured_and_decodes_polyline(self) -> None:
        now = datetime(2026, 11, 13, 10, 0, tzinfo=UTC)
        captured_requests: list[httpx.Request] = []

        with tempfile.TemporaryDirectory() as directory:
            registry = _registry_with_matrix(directory, "da-lat", [])

            def handler(request: httpx.Request) -> httpx.Response:
                captured_requests.append(request)
                return httpx.Response(
                    200,
                    json={
                        "routes": [
                            {
                                "distanceMeters": 4520,
                                "duration": "720s",
                                "polyline": {"encodedPolyline": SAMPLE_ENCODED},
                            }
                        ]
                    },
                )

            tool = TravelTimeTool(
                registry,
                ProviderHttpClient(httpx.MockTransport(handler)),
                key_provider=lambda: None,
                google_key_provider=lambda: SYNTHETIC_GOOGLE_CREDENTIAL,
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

        self.assertEqual(len(captured_requests), 1)
        req = captured_requests[0]
        self.assertEqual(req.method, "POST")
        self.assertEqual(str(req.url), GOOGLE_ROUTES_URL)
        self.assertEqual(req.headers.get("X-Goog-Api-Key"), SYNTHETIC_GOOGLE_CREDENTIAL)
        self.assertIn("encodedPolyline", req.headers.get("X-Goog-FieldMask", ""))

        self.assertEqual(result.source, "google-routes")
        self.assertEqual(result.minutes, 12)
        self.assertEqual(result.distance_meters, 4520.0)
        self.assertIsNotNone(result.route_coordinates)
        assert result.route_coordinates is not None
        self.assertEqual(len(result.route_coordinates), len(SAMPLE_POINTS))
        for (actual_lat, actual_lon), (expected_lat, expected_lon) in zip(
            result.route_coordinates, SAMPLE_POINTS, strict=True
        ):
            self.assertAlmostEqual(actual_lat, expected_lat, places=5)
            self.assertAlmostEqual(actual_lon, expected_lon, places=5)

    async def test_falls_back_to_ors_when_google_fails_or_key_absent(self) -> None:
        now = datetime(2026, 11, 13, 10, 0, tzinfo=UTC)
        called_hosts: list[str] = []

        with tempfile.TemporaryDirectory() as directory:
            registry = _registry_with_matrix(directory, "da-lat", [])

            def handler(request: httpx.Request) -> httpx.Response:
                called_hosts.append(request.url.host)
                if request.url.host == "routes.googleapis.com":
                    return httpx.Response(503, json={"error": "upstream unavailable"})
                return httpx.Response(
                    200,
                    json={
                        "routes": [
                            {
                                "summary": {"duration": 540.0, "distance": 3210.0},
                                "geometry": SAMPLE_ENCODED,
                            }
                        ]
                    },
                )

            tool = TravelTimeTool(
                registry,
                ProviderHttpClient(httpx.MockTransport(handler)),
                key_provider=lambda: SYNTHETIC_ORS_CREDENTIAL,
                google_key_provider=lambda: SYNTHETIC_GOOGLE_CREDENTIAL,
                clock=lambda: now,
            )
            result = await tool(
                TravelTimeRequest(
                    destination_id="da-lat",
                    from_poi_id="da-lat:poi:001",
                    to_poi_id="da-lat:poi:002",
                    mode="walking",
                )
            )

        self.assertIn("routes.googleapis.com", called_hosts)
        self.assertIn("api.heigit.org", called_hosts)
        self.assertEqual(result.source, "openrouteservice")
        self.assertEqual(result.minutes, 9)
        self.assertEqual(result.distance_meters, 3210.0)
        self.assertIsNotNone(result.route_coordinates)

    async def test_raises_unavailable_when_google_and_ors_both_fail_without_fabricating(
        self,
    ) -> None:
        now = datetime(2026, 11, 13, 10, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as directory:
            registry = _registry_with_matrix(directory, "da-lat", [])

            def handler(_request: httpx.Request) -> httpx.Response:
                return httpx.Response(503)

            tool = TravelTimeTool(
                registry,
                ProviderHttpClient(httpx.MockTransport(handler)),
                key_provider=lambda: SYNTHETIC_ORS_CREDENTIAL,
                google_key_provider=lambda: SYNTHETIC_GOOGLE_CREDENTIAL,
                clock=lambda: now,
            )
            with self.assertRaises(ToolError) as caught:
                await tool(
                    TravelTimeRequest(
                        destination_id="da-lat",
                        from_poi_id="da-lat:poi:001",
                        to_poi_id="da-lat:poi:002",
                        mode="driving",
                    )
                )

        self.assertEqual(caught.exception.code, "unavailable")

    async def test_google_response_without_polyline_is_not_treated_as_valid_route(self) -> None:
        now = datetime(2026, 11, 13, 10, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as directory:
            registry = _registry_with_matrix(directory, "da-lat", [])

            def handler(_request: httpx.Request) -> httpx.Response:
                return httpx.Response(
                    200,
                    json={"routes": [{"distanceMeters": 2000, "duration": "300s"}]},
                )

            tool = TravelTimeTool(
                registry,
                ProviderHttpClient(httpx.MockTransport(handler)),
                key_provider=lambda: None,
                google_key_provider=lambda: SYNTHETIC_GOOGLE_CREDENTIAL,
                clock=lambda: now,
            )
            # Without geometry and without ORS fallback, route_coordinates must never be fabricated.
            try:
                result = await tool(
                    TravelTimeRequest(
                        destination_id="da-lat",
                        from_poi_id="da-lat:poi:001",
                        to_poi_id="da-lat:poi:002",
                        mode="driving",
                    )
                )
            except ToolError as err:
                self.assertIn(err.code, ("unavailable", "invalid_data"))
            else:
                self.assertIsNone(result.route_coordinates)


class RoutePathsEndpointGoogleRoutesTests(unittest.TestCase):
    def setUp(self) -> None:
        self._saved_overrides = copy.copy(app.dependency_overrides)
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides = self._saved_overrides

    def test_route_paths_serves_google_routes_and_falls_back_to_ors_or_unavailable(self) -> None:
        payload = {
            "legs": [
                {
                    "from_poi_id": "da-lat:poi:001",
                    "to_poi_id": "da-lat:poi:002",
                    "mode": "driving",
                }
            ]
        }

        with self.subTest("Google Routes primary success"):
            with tempfile.TemporaryDirectory() as directory:
                registry = _registry_with_matrix(directory, "da-lat", [])
                app.dependency_overrides[get_destination_registry] = lambda: registry

                async def fake_request(
                    _self: ProviderHttpClient, method: str, url: str, **kwargs: Any
                ) -> dict[str, Any]:
                    self.assertEqual(method, "POST")
                    self.assertIn("routes.googleapis.com", url)
                    return {
                        "routes": [
                            {
                                "distanceMeters": 4520,
                                "duration": "720s",
                                "polyline": {"encodedPolyline": SAMPLE_ENCODED},
                            }
                        ]
                    }

                with (
                    patch.dict(os.environ, {"GOOGLE_MAPS_API_KEY": SYNTHETIC_GOOGLE_CREDENTIAL}),
                    patch("src.core.setting.GOOGLE_MAPS_API_KEY", SYNTHETIC_GOOGLE_CREDENTIAL),
                    patch("src.core.setting.ORS_API_KEY", None),
                    patch.object(ProviderHttpClient, "request", new=fake_request),
                ):
                    response = self.client.post(
                        "/api/destinations/da-lat/route-paths", json=payload
                    )

            self.assertEqual(response.status_code, 200)
            item = response.json()["items"][0]
            self.assertEqual(item["path_status"], "verified")
            self.assertEqual(item["source"], "google-routes")
            self.assertEqual(item["distance_m"], 4520.0)
            self.assertEqual(item["travel_minutes"], 12)
            self.assertEqual(len(item["route_coordinates"]), len(SAMPLE_POINTS))

        with self.subTest("Both providers fail -> unavailable with null coordinates"):
            with tempfile.TemporaryDirectory() as directory:
                registry = _registry_with_matrix(directory, "da-lat", [])
                app.dependency_overrides[get_destination_registry] = lambda: registry
                failing = AsyncMock(side_effect=ToolError("unavailable", "google-routes"))
                with (
                    patch.dict(os.environ, {"GOOGLE_MAPS_API_KEY": SYNTHETIC_GOOGLE_CREDENTIAL}),
                    patch("src.core.setting.GOOGLE_MAPS_API_KEY", SYNTHETIC_GOOGLE_CREDENTIAL),
                    patch("src.core.setting.ORS_API_KEY", SYNTHETIC_ORS_CREDENTIAL),
                    patch.object(ProviderHttpClient, "request", new=failing),
                ):
                    response = self.client.post(
                        "/api/destinations/da-lat/route-paths", json=payload
                    )

            self.assertEqual(response.status_code, 200)
            item = response.json()["items"][0]
            self.assertEqual(item["path_status"], "unavailable")
            self.assertIsNone(item["route_coordinates"])
            self.assertIsNone(item["distance_m"])
            self.assertIsNone(item["travel_minutes"])


class SlotTravelDistanceAllModesTests(unittest.IsolatedAsyncioTestCase):
    def test_slot_dto_accepts_travel_distance_m_from_prev_and_rejects_negative(self) -> None:
        slot = SlotDTO(
            slot_id="slot-2",
            poi_id="da-lat:poi:003",
            destination_id="da-lat",
            start_time=time(10, 30),
            end_time=time(12, 0),
            travel_minutes_from_prev=15,
            travel_status="verified",
            travel_mode="driving-car",
            walking_distance_m_from_prev=None,
            travel_distance_m_from_prev=4000,
        )
        self.assertEqual(slot.travel_distance_m_from_prev, 4000)
        self.assertIsNone(slot.walking_distance_m_from_prev)

        with self.assertRaises(ValidationError):
            SlotDTO(
                slot_id="slot-2",
                poi_id="da-lat:poi:003",
                destination_id="da-lat",
                start_time=time(10, 30),
                end_time=time(12, 0),
                travel_distance_m_from_prev=-10,
            )

    async def _run_planner(self, *, transport: str, travel_error: ToolError | None = None) -> Any:
        start = date(2026, 12, 20)
        profile = TripProfile(
            destination_id="da-lat",
            start_date=start,
            end_date=start,
            travelers=Travelers(adults=2, children=[]),
            budget_vnd=BudgetVnd(total=3_000_000),
            interests=["nature"],
            pace="relaxed",
            transport=transport,  # type: ignore[arg-type]
            missing_info=[],
            route="plan",
        )
        draft = PlannerDraft(
            days=[
                PlannerDraftDay(
                    day_number=1,
                    stops=[
                        PlannerDraftStop(
                            poi_id="da-lat:poi:001",
                            start_time=time(8, 30),
                            end_time=time(10, 0),
                        ),
                        PlannerDraftStop(
                            poi_id="da-lat:poi:003",
                            start_time=time(10, 30),
                            end_time=time(12, 0),
                        ),
                    ],
                )
            ]
        )

        class _Model:
            def structured(self, schema: type[PlannerDraft]) -> RunnableLambda:
                async def invoke(_val: Any) -> PlannerDraft:
                    return draft

                return RunnableLambda(invoke)

        class _Weather:
            async def __call__(self, req: WeatherForecastRequest) -> WeatherForecastOutput:
                hour = WeatherHour(
                    time=datetime.combine(req.date, datetime.min.time(), tzinfo=UTC),
                    temperature_c=20.0,
                    precipitation_mm=0.0,
                    weather_code=0,
                )
                return WeatherForecastOutput(
                    destination_id=req.destination_id,
                    date=req.date,
                    fetched_at=datetime.now(UTC),
                    hours=tuple(
                        hour.model_copy(update={"time": hour.time + timedelta(hours=i)})
                        for i in range(24)
                    ),
                )

        class _Travel:
            async def __call__(self, req: TravelTimeRequest) -> TravelTimeOutput:
                if travel_error is not None:
                    raise travel_error
                return TravelTimeOutput(
                    destination_id=req.destination_id,
                    from_poi_id=req.from_poi_id,
                    to_poi_id=req.to_poi_id,
                    mode=req.mode,
                    minutes=15,
                    distance_meters=4250.0,
                    source="google-routes",
                    source_url=None,
                    calculated_at=datetime.now(UTC),
                )

        context = AuthenticatedRunContext(
            user_id="user-a", trip_id=uuid4(), destination_id="da-lat"
        )
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        runtime = AgentRuntime(
            context=context,
            model=_Model(),  # type: ignore[arg-type]
            trace=TraceRecorder(context, sink),
            model_provider="fake",
            model_name="fake-planner",
        )
        destinations = DestinationRegistry()
        tools = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            _Weather(),
            travel=_Travel(),  # type: ignore[arg-type]
        )
        agent = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
        return await agent.plan(profile, trip_id=uuid4())

    async def test_enrich_slots_populates_travel_distance_for_driving_and_walking(self) -> None:
        driving_result = await self._run_planner(transport="motorbike")
        driving_slot = driving_result.itinerary.days[0].slots[1]
        self.assertEqual(driving_slot.travel_mode, "driving-car")
        self.assertEqual(driving_slot.travel_status, "verified")
        self.assertEqual(driving_slot.travel_minutes_from_prev, 15)
        self.assertEqual(driving_slot.travel_distance_m_from_prev, 4250)
        self.assertIsNone(driving_slot.walking_distance_m_from_prev)

        walking_result = await self._run_planner(transport="walking")
        walking_slot = walking_result.itinerary.days[0].slots[1]
        self.assertEqual(walking_slot.travel_mode, "foot-walking")
        self.assertEqual(walking_slot.travel_status, "verified")
        self.assertEqual(walking_slot.travel_minutes_from_prev, 15)
        self.assertEqual(walking_slot.travel_distance_m_from_prev, 4250)
        self.assertEqual(walking_slot.walking_distance_m_from_prev, 4250)

    async def test_enrich_slots_leaves_travel_distance_none_when_routing_fails(self) -> None:
        failed_result = await self._run_planner(
            transport="motorbike", travel_error=ToolError("unavailable", "google-routes")
        )
        slot = failed_result.itinerary.days[0].slots[1]
        self.assertEqual(slot.travel_status, "unverified")
        self.assertIsNone(slot.travel_minutes_from_prev)
        self.assertIsNone(slot.travel_distance_m_from_prev)
        self.assertIsNone(slot.walking_distance_m_from_prev)


if __name__ == "__main__":
    unittest.main()
