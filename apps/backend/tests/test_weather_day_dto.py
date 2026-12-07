"""Blind spec-first tests for DayWeatherDTO, Open-Meteo daily summary, and destination weather endpoint."""

import copy
import unittest
from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import httpx
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda
from pydantic import ValidationError

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.get_travel_time.contract import TravelTimeOutput, TravelTimeRequest
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastOutput,
    WeatherForecastRequest,
    WeatherHour,
)
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.intake.contract import TripProfileExtraction
from src.agentic.workflows.intake.nodes.validate_profile import build_trip_profile
from src.agentic.workflows.planning.contract import (
    PlannerDraft,
    PlannerDraftDay,
    PlannerDraftStop,
    PlanningResult,
)
from src.agentic.workflows.planning.graph import build_planner_agent
from src.app import app
from src.modules.trip.trip_dto import TripResponse
from src.modules.trip.trip_planning_service import TripPlanningService
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import (
    CreateItineraryRequest,
    DayPlanDTO,
    ItineraryDTO,
    ItineraryResponse,
    ValidationResult,
    ValidationSummary,
)
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile
from tests.test_trip_workflow_service import FakeSession, FakeTripService

SERVICE = "src.modules.trip.trip_planning_service"
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _open_meteo_payload(target: date, *, codes: list[int] | None = None) -> dict[str, Any]:
    temps = [14.5 + (idx * 0.4) for idx in range(23)] + [24.8]
    temps[12] = 24.8
    temps[23] = 15.0
    precip = [0.0] * 20 + [1.2, 2.3, 0.5, 0.0]
    wmo_codes = codes if codes is not None else ([1] * 20 + [63, 63, 61, 1])
    return {
        "timezone": "Asia/Ho_Chi_Minh",
        "hourly_units": {
            "temperature_2m": "°C",
            "precipitation": "mm",
            "weather_code": "wmo code",
        },
        "hourly": {
            "time": [f"{target.isoformat()}T{hour:02}:00" for hour in range(24)],
            "temperature_2m": temps,
            "precipitation": precip,
            "weather_code": wmo_codes,
        },
    }


def _profile_dict(start: date) -> dict[str, Any]:
    extraction = TripProfileExtraction.model_validate(
        {
            "destination_id": "da-lat",
            "start_date": start,
            "end_date": start + timedelta(days=1),
            "travelers": {"adults": 2},
            "budget_vnd": {"total": 4_000_000},
        }
    )
    return build_trip_profile(extraction)[0].model_dump(mode="json")


class DayWeatherDtoContractTests(unittest.TestCase):
    def test_day_weather_and_destination_weather_dtos_validate_strictly(self) -> None:
        from src.shared.destination_dto import DestinationWeatherResponse
        from src.shared.itinerary_dto import DayWeatherDTO

        today = date(2026, 11, 15)
        weather = DayWeatherDTO(
            date=today,
            status="available",
            temp_min_c=14.5,
            temp_max_c=24.8,
            precipitation_mm=4.0,
            weather_code=63,
            condition_vi="Mưa vừa",
            condition_en="Moderate rain",
            source="open-meteo",
            fetched_at=datetime.now(UTC),
        )
        day = DayPlanDTO(day_number=1, date=today, slots=(), weather=weather)
        self.assertEqual(day.weather, weather)

        itinerary_resp = ItineraryResponse(
            trip_id=uuid4(),
            run_id=uuid4(),
            destination_id="da-lat",
            version=2,
            status="planned",
            validation_status="valid",
            planner_rounds=1,
            weather_status={today: "available"},
            daily_weather={today: weather},
            itinerary=ItineraryDTO(trip_id=str(uuid4()), destination_id="da-lat", days=(day,)),
            validation=ValidationResult(
                is_valid=True,
                status="valid",
                violations=(),
                summary=ValidationSummary(
                    total_cost_vnd=0,
                    has_incomplete_budget=False,
                    total_activity_minutes={},
                    total_walking_distance_m={},
                    unverified_walking_legs=0,
                ),
            ),
        )
        self.assertEqual(itinerary_resp.daily_weather[today].temp_max_c, 24.8)

        dest_weather = DestinationWeatherResponse(destination_id="da-lat", weather=weather)
        self.assertEqual(dest_weather.destination_id, "da-lat")

        with self.assertRaises(ValidationError):
            DayWeatherDTO(
                date=today,
                status="available",
                precipitation_mm=-0.5,
            )

        with self.assertRaises(ValidationError):
            DayWeatherDTO(
                date=today,
                status="available",
                user_id="user-a",  # type: ignore[call-arg]
            )


class DestinationWeatherEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self._saved_overrides = copy.copy(app.dependency_overrides)
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides = self._saved_overrides

    def test_get_destination_weather_returns_aggregated_daily_summary(self) -> None:
        target = datetime.now(VN_TZ).date() + timedelta(days=1)
        payload = _open_meteo_payload(target, codes=[1] * 20 + [95, 95, 63, 1])

        with patch.object(
            ProviderHttpClient, "request", new=AsyncMock(return_value=payload)
        ) as http_mock:
            response = self.client.get(
                f"/api/destinations/da-lat/weather?target_date={target.isoformat()}"
            )

        self.assertEqual(response.status_code, 200)
        http_mock.assert_awaited_once()
        body = response.json()
        self.assertEqual(body["destination_id"], "da-lat")
        weather = body["weather"]
        self.assertEqual(weather["date"], target.isoformat())
        self.assertEqual(weather["status"], "available")
        self.assertEqual(weather["source"], "open-meteo")
        self.assertTrue(weather["fetched_at"])
        self.assertAlmostEqual(weather["temp_min_c"], 14.5, places=2)
        self.assertAlmostEqual(weather["temp_max_c"], 24.8, places=2)
        self.assertAlmostEqual(weather["precipitation_mm"], 4.0, places=2)
        self.assertIsInstance(weather["weather_code"], int)
        self.assertTrue(weather["condition_vi"])
        self.assertTrue(weather["condition_en"])

    def test_out_of_window_date_returns_null_numbers_without_http_call(self) -> None:
        far_date = datetime.now(VN_TZ).date() + timedelta(days=30)
        http_spy = AsyncMock(side_effect=AssertionError("Must not call Open-Meteo beyond 15 days"))
        with patch.object(ProviderHttpClient, "request", new=http_spy):
            response = self.client.get(
                f"/api/destinations/nha-trang/weather?target_date={far_date.isoformat()}"
            )

        self.assertEqual(response.status_code, 200)
        http_spy.assert_not_awaited()
        weather = response.json()["weather"]
        self.assertEqual(weather["status"], "out_of_window")
        self.assertIsNone(weather["temp_min_c"])
        self.assertIsNone(weather["temp_max_c"])
        self.assertIsNone(weather["precipitation_mm"])
        self.assertIsNone(weather["weather_code"])

    def test_provider_failure_returns_unavailable_with_null_numbers(self) -> None:
        target = datetime.now(VN_TZ).date() + timedelta(days=1)
        failing = AsyncMock(side_effect=ToolError("unavailable", "open-meteo"))
        with patch.object(ProviderHttpClient, "request", new=failing):
            response = self.client.get(
                f"/api/destinations/da-lat/weather?target_date={target.isoformat()}"
            )

        self.assertEqual(response.status_code, 200)
        weather = response.json()["weather"]
        self.assertEqual(weather["status"], "unavailable")
        self.assertIsNone(weather["temp_min_c"])
        self.assertIsNone(weather["temp_max_c"])
        self.assertIsNone(weather["precipitation_mm"])
        self.assertIsNone(weather["weather_code"])

    def test_unknown_destination_returns_404_envelope_and_bad_date_returns_422(self) -> None:
        target = datetime.now(VN_TZ).date() + timedelta(days=1)
        unknown = self.client.get(
            f"/api/destinations/unknown-city/weather?target_date={target.isoformat()}"
        )
        self.assertEqual(unknown.status_code, 404)
        self.assertEqual(set(unknown.json()), {"path", "timestamp", "detail"})

        bad_date = self.client.get("/api/destinations/da-lat/weather?target_date=not-a-date")
        self.assertEqual(bad_date.status_code, 422)

    def test_openapi_exposes_destination_weather_endpoint_and_dtos(self) -> None:
        schema = app.openapi()
        self.assertIn("/api/destinations/{destination_id}/weather", schema["paths"])
        self.assertIn("DayWeatherDTO", schema["components"]["schemas"])
        self.assertIn("DestinationWeatherResponse", schema["components"]["schemas"])


class PlannerAndItineraryWeatherIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def _run_planner(self, *, start: date, fail_weather: bool = False) -> PlanningResult:
        profile = TripProfile(
            destination_id="da-lat",
            start_date=start,
            end_date=start + timedelta(days=1),
            travelers=Travelers(adults=2, children=[]),
            budget_vnd=BudgetVnd(total=4_000_000),
            interests=["nature"],
            pace="relaxed",
            transport="motorbike",
            missing_info=[],
            route="plan",
        )
        day_stops = [
            PlannerDraftStop(poi_id="da-lat:poi:001", start_time=time(8, 30), end_time=time(10, 0)),
            PlannerDraftStop(
                poi_id="da-lat:poi:003", start_time=time(10, 30), end_time=time(12, 0)
            ),
        ]
        draft = PlannerDraft(
            days=[
                PlannerDraftDay(day_number=1, stops=day_stops),
                PlannerDraftDay(day_number=2, stops=day_stops),
            ]
        )

        class _Model:
            def structured(self, schema: type[PlannerDraft]) -> RunnableLambda:
                async def invoke(_val: Any) -> PlannerDraft:
                    return draft

                return RunnableLambda(invoke)

        class _Travel:
            async def __call__(self, req: TravelTimeRequest) -> TravelTimeOutput:
                return TravelTimeOutput(
                    destination_id=req.destination_id,
                    from_poi_id=req.from_poi_id,
                    to_poi_id=req.to_poi_id,
                    mode=req.mode,
                    minutes=12,
                    distance_meters=3000.0,
                    source="google-routes",
                    source_url=None,
                    calculated_at=datetime.now(UTC),
                )

        class _AvailableWeather:
            async def __call__(self, req: WeatherForecastRequest) -> WeatherForecastOutput:
                base = datetime.combine(req.date, datetime.min.time(), tzinfo=UTC)
                hours = []
                for idx in range(24):
                    temp = 16.0 if idx == 0 else (24.0 if idx == 12 else 20.0)
                    precip = 1.5 if idx in (14, 15) else 0.0
                    code = 61 if idx in (14, 15) else 1
                    hours.append(
                        WeatherHour(
                            time=base + timedelta(hours=idx),
                            temperature_c=temp,
                            precipitation_mm=precip,
                            weather_code=code,
                        )
                    )
                return WeatherForecastOutput(
                    destination_id=req.destination_id,
                    date=req.date,
                    fetched_at=datetime.now(UTC),
                    hours=tuple(hours),
                )

        destinations = DestinationRegistry()
        weather_tool: Any = (
            WeatherForecastTool(
                destinations, ProviderHttpClient(httpx.MockTransport(lambda _: httpx.Response(500)))
            )
            if fail_weather
            else _AvailableWeather()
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
        tools = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            weather_tool,
            travel=_Travel(),  # type: ignore[arg-type]
        )
        agent = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
        return await agent.plan(profile, trip_id=uuid4())

    async def test_planner_populates_day_weather_and_service_exposes_daily_weather(self) -> None:
        start = datetime.now(VN_TZ).date() + timedelta(days=1)
        result = await self._run_planner(start=start)

        self.assertEqual(len(result.itinerary.days), 2)
        for day in result.itinerary.days:
            self.assertIsNotNone(day.weather)
            assert day.weather is not None
            self.assertEqual(day.weather.date, day.date)
            self.assertEqual(day.weather.status, "available")
            self.assertEqual(day.weather.temp_min_c, 16.0)
            self.assertEqual(day.weather.temp_max_c, 24.0)
            self.assertEqual(day.weather.precipitation_mm, 3.0)
            self.assertEqual(day.weather.source, "open-meteo")
            self.assertTrue(day.weather.condition_vi)
            self.assertTrue(day.weather.condition_en)

        # TripPlanningService exposes daily_weather on ItineraryResponse & TripResponse preserves day.weather.
        log: list[str] = []
        trips = FakeTripService(log, {"profile": _profile_dict(start)})
        service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]

        class _Planner:
            async def plan(
                self, _profile: TripProfile, *, trip_id: UUID, **kwargs: Any
            ) -> PlanningResult:
                return result.model_copy(
                    update={
                        "itinerary": result.itinerary.model_copy(update={"trip_id": str(trip_id)})
                    }
                )

        with (
            patch(
                f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace(trace=AsyncMock())
            ),
            patch(f"{SERVICE}.create_planner_agent", return_value=_Planner()),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            response = await service.create_itinerary(
                "user-a", trips.row.trip_id, CreateItineraryRequest(expected_version=5)
            )

        self.assertIn(start, response.daily_weather)
        self.assertEqual(response.daily_weather[start].temp_max_c, 24.0)

        # Verify persisted state_json loads back into TripResponse with day.weather intact.
        now = datetime.now(UTC)
        persisted_state = trips.update_calls[0]["state_json"]
        trip_row = SimpleNamespace(
            trip_id=trips.row.trip_id,
            destination_id="da-lat",
            requested_destination="Đà Lạt",
            title="Trip",
            start_date=start,
            end_date=start + timedelta(days=1),
            status="planned",
            version=6,
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=30),
            state_json=persisted_state,
        )
        loaded_trip = TripResponse.model_validate(trip_row)
        assert loaded_trip.itinerary is not None
        assert loaded_trip.itinerary.days[0].weather is not None
        self.assertEqual(loaded_trip.itinerary.days[0].weather.temp_min_c, 16.0)

    async def test_planner_marks_out_of_window_without_fabricating_numbers(self) -> None:
        far_start = datetime.now(VN_TZ).date() + timedelta(days=60)
        result = await self._run_planner(start=far_start, fail_weather=True)

        for day in result.itinerary.days:
            self.assertIsNotNone(day.weather)
            assert day.weather is not None
            self.assertIn(day.weather.status, ("out_of_window", "unavailable"))
            self.assertIsNone(day.weather.temp_min_c)
            self.assertIsNone(day.weather.temp_max_c)
            self.assertIsNone(day.weather.precipitation_mm)
            self.assertIsNone(day.weather.weather_code)


if __name__ == "__main__":
    unittest.main()
