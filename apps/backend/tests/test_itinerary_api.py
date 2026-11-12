# Kiểm tra POST /api/trips/{trip_id}/itinerary: contract OpenAPI và service với session/TripService giả.
import unittest
from datetime import date
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import UUID

from fastapi import HTTPException

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.intake.contract import TripProfileExtraction
from src.agentic.workflows.intake.nodes.validate_profile import build_trip_profile
from src.agentic.workflows.planning.contract import PlanningResult
from src.api.dtos.itinerary import (
    CreateItineraryRequest,
    ItineraryDTO,
    ValidationResult,
    ValidationSummary,
)
from src.api.dtos.trip_profile import TripProfile
from src.app import app
from src.modules.trip.trip_planning_service import TripPlanningService
from tests.test_trip_workflow_service import FakeSession, FakeTripService

SERVICE = "src.modules.trip.trip_planning_service"


def _profile(route: str = "plan") -> dict[str, Any]:
    extraction = TripProfileExtraction.model_validate(
        {
            "destination_id": "da-lat",
            "start_date": date(2026, 12, 1),
            "end_date": date(2026, 12, 3),
            "travelers": {"adults": 2},
            "budget_vnd": {"total": 5_000_000 if route == "plan" else None},
        }
    )
    return build_trip_profile(extraction)[0].model_dump(mode="json")


def _result(trip_id: UUID) -> PlanningResult:
    return PlanningResult(
        itinerary=ItineraryDTO(trip_id=str(trip_id), destination_id="da-lat", days=()),
        validation=ValidationResult(
            is_valid=False,
            status="warning",
            violations=(),
            summary=ValidationSummary(
                total_cost_vnd=0,
                has_incomplete_budget=True,
                total_activity_minutes={},
                total_walking_distance_m={},
                unverified_walking_legs=0,
            ),
        ),
        planner_rounds=2,
        weather_status={date(2026, 12, 1): "unavailable"},
        skill_version="1.1.0",
    )


class FakePlanner:
    def __init__(self, error: ToolError | None = None) -> None:
        self.error = error
        self.calls = 0

    async def plan(self, profile: TripProfile, *, trip_id: UUID) -> PlanningResult:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return _result(trip_id)


class ItineraryServiceTests(unittest.IsolatedAsyncioTestCase):
    def _service(
        self, *, route: str = "plan", update_error: int | None = None
    ) -> tuple[TripPlanningService, FakeTripService, list[str]]:
        log: list[str] = []
        trips = FakeTripService(log, {"profile": _profile(route)}, error=update_error)
        return TripPlanningService(FakeSession(log), trips), trips, log  # type: ignore[arg-type]

    async def _run(self, service: TripPlanningService, trips: FakeTripService, version: int = 5):
        return await service.create_itinerary(
            "user-a", trips.row.trip_id, CreateItineraryRequest(expected_version=version)
        )

    async def test_itinerary_success_persists_and_marks_planned(self) -> None:
        service, trips, log = self._service()
        planner = FakePlanner()

        with (
            patch(f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{SERVICE}.create_planner_agent", return_value=planner),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            response = await self._run(service, trips)

        self.assertEqual(response.status, "planned")
        self.assertEqual(response.version, 6)
        self.assertEqual(response.planner_rounds, 2)
        self.assertEqual(response.validation_status, "warning")
        self.assertEqual(response.weather_status, {date(2026, 12, 1): "unavailable"})
        update = trips.update_calls[0]
        self.assertEqual(update["status"], "planned")
        self.assertEqual(update["expected_version"], 5)
        stored = update["state_json"]["itinerary"]
        self.assertEqual(stored["planner_rounds"], 2)
        self.assertIn("validation", stored)
        self.assertEqual(update["state_json"]["profile"]["route"], "plan")
        self.assertLess(log.index("rollback"), log.index("commit"))
        self.assertNotIn("user_id", response.model_dump_json())

    async def test_itinerary_requires_ready_profile(self) -> None:
        service, trips, _ = self._service(route="ask_user")
        planner = FakePlanner()

        with (
            patch(f"{SERVICE}.create_planner_agent", return_value=planner),
            self.assertRaises(HTTPException) as caught,
        ):
            await self._run(service, trips)

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.detail, "Trip profile is not ready for planning")
        self.assertEqual((planner.calls, trips.update_calls), (0, []))

    async def test_itinerary_stale_version_conflict(self) -> None:
        service, trips, _ = self._service()

        with self.assertRaises(HTTPException) as caught:
            await self._run(service, trips, version=4)

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.detail, "Trip version conflict")
        self.assertEqual(trips.update_calls, [])

    async def test_itinerary_concurrent_update_conflict(self) -> None:
        service, trips, _ = self._service(update_error=409)

        with (
            patch(f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{SERVICE}.create_planner_agent", return_value=FakePlanner()),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
            self.assertRaises(HTTPException) as caught,
        ):
            await self._run(service, trips)

        self.assertEqual(caught.exception.status_code, 409)

    async def test_itinerary_other_user_gets_404(self) -> None:
        service, trips, _ = self._service()

        async def missing(user_id: str, trip_id: Any) -> Any:
            raise HTTPException(status_code=404, detail="Trip not found")

        trips.get_trip = missing  # type: ignore[method-assign]
        with self.assertRaises(HTTPException) as caught:
            await self._run(service, trips)

        self.assertEqual(caught.exception.status_code, 404)

    async def test_itinerary_model_not_configured_is_503(self) -> None:
        service, trips, _ = self._service()

        with (
            patch(f"{SERVICE}.create_agent_runtime", side_effect=ValueError("missing")),
            self.assertRaises(HTTPException) as caught,
        ):
            await self._run(service, trips)

        self.assertEqual(caught.exception.status_code, 503)
        self.assertEqual(caught.exception.detail, "Agent model is not configured")

    async def test_planner_errors_map_to_http_status_and_keep_state(self) -> None:
        for code, status in (("invalid_data", 422), ("unavailable", 503), ("timeout", 503)):
            service, trips, _ = self._service()
            with (
                self.subTest(code=code),
                patch(f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace()),
                patch(
                    f"{SERVICE}.create_planner_agent",
                    return_value=FakePlanner(ToolError(code, "planner")),
                ),  # noqa: E501
                patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
                self.assertRaises(HTTPException) as caught,
            ):
                await self._run(service, trips)
            self.assertEqual(caught.exception.status_code, status)
            self.assertEqual(trips.update_calls, [])


class ItineraryApiContractTests(unittest.TestCase):
    def test_itinerary_route_exposes_locked_dtos_and_errors(self) -> None:
        schema = app.openapi()
        operation = schema["paths"]["/api/trips/{trip_id}/itinerary"]["post"]
        request_ref = operation["requestBody"]["content"]["application/json"]["schema"]["$ref"]
        response_ref = operation["responses"]["200"]["content"]["application/json"]["schema"][
            "$ref"
        ]

        self.assertEqual(request_ref.rsplit("/", 1)[-1], "CreateItineraryRequest")
        self.assertEqual(response_ref.rsplit("/", 1)[-1], "ItineraryResponse")
        self.assertTrue(operation["security"])
        for code in ("401", "404", "409", "422", "503"):
            error_ref = operation["responses"][code]["content"]["application/json"]["schema"]
            self.assertEqual(error_ref["$ref"].rsplit("/", 1)[-1], "ErrorEnvelope")
        response = schema["components"]["schemas"]["ItineraryResponse"]
        self.assertNotIn("user_id", response["properties"])
        self.assertIn("pattern", response["properties"]["destination_id"])
        for name in ("trip_id", "run_id", "version", "status", "itinerary", "validation"):
            self.assertIn(name, response["properties"])


if __name__ == "__main__":
    unittest.main()
