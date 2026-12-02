# Kiểm tra POST /api/trips/{trip_id}/itinerary: contract OpenAPI và service với session/TripService giả.
import asyncio
import unittest
from datetime import date
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.intake.contract import TripProfileExtraction
from src.agentic.workflows.intake.nodes.validate_profile import build_trip_profile
from src.agentic.workflows.planning.contract import PlanningResult
from src.app import app
from src.modules.trip.trip_dependency import get_trip_planning_service
from src.modules.trip.trip_planning_service import TripPlanningService
from src.shared.itinerary_dto import (
    CreateItineraryRequest,
    ItineraryDTO,
    ValidationResult,
    ValidationSummary,
)
from src.shared.trip_profile_dto import TripProfile
from tests.auth_helpers import bearer_headers, use_synthetic_auth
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

    async def test_itinerary_success_persists_as_draft_until_confirmation(self) -> None:
        service, trips, log = self._service()
        planner = FakePlanner()

        with (
            patch(
                f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace(trace=AsyncMock())
            ),
            patch(f"{SERVICE}.create_planner_agent", return_value=planner),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            response = await self._run(service, trips)

        self.assertEqual(response.status, "draft")
        self.assertEqual(response.version, 6)
        self.assertEqual(response.planner_rounds, 2)
        self.assertEqual(response.validation_status, "warning")
        self.assertEqual(response.weather_status, {date(2026, 12, 1): "unavailable"})
        update = trips.update_calls[0]
        self.assertEqual(update["status"], "draft")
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
            patch(
                f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace(trace=AsyncMock())
            ),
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
                patch(
                    f"{SERVICE}.create_agent_runtime",
                    return_value=SimpleNamespace(trace=AsyncMock()),
                ),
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


class ItineraryTraceFailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_trace_write_failure_does_not_mask_planner_error(self) -> None:
        log: list[str] = []
        trips = FakeTripService(log, {"profile": _profile()})
        service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]
        broken_sink = AsyncMock(side_effect=RuntimeError("trace store down"))

        with (
            patch(
                f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace(trace=AsyncMock())
            ),
            patch(
                f"{SERVICE}.create_planner_agent",
                return_value=FakePlanner(ToolError("invalid_data", "planner")),
            ),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=broken_sink),
            self.assertRaises(HTTPException) as caught,
        ):
            await service.create_itinerary(
                "user-a", trips.row.trip_id, CreateItineraryRequest(expected_version=5)
            )

        self.assertEqual(caught.exception.status_code, 422)


class ItineraryCancellationTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancelled_run_saves_trace_but_not_itinerary(self) -> None:
        log: list[str] = []
        trips = FakeTripService(log, {"profile": _profile()})
        service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]
        sink = AsyncMock()
        planner_started = asyncio.Event()

        class HangingPlanner:
            async def plan(self, profile: TripProfile, *, trip_id: UUID) -> PlanningResult:
                planner_started.set()
                await asyncio.sleep(10)
                raise AssertionError("not reached")

        with (
            patch(
                f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace(trace=AsyncMock())
            ),
            patch(f"{SERVICE}.create_planner_agent", return_value=HangingPlanner()),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=sink),
        ):
            task = asyncio.ensure_future(
                service.create_itinerary(
                    "user-a", trips.row.trip_id, CreateItineraryRequest(expected_version=5)
                )
            )
            await asyncio.wait_for(planner_started.wait(), timeout=2)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task

        self.assertEqual(trips.update_calls, [])
        self.assertTrue(sink.await_count > 0)
        self.assertIn("commit", log)


class ItineraryHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.service = SimpleNamespace(create_itinerary=AsyncMock())
        app.dependency_overrides[get_trip_planning_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.pop, get_trip_planning_service, None)
        self.client = TestClient(app, raise_server_exceptions=False)
        self.trip_id = uuid4()

    def test_requires_bearer_token_with_error_envelope(self) -> None:
        response = self.client.post(
            f"/api/trips/{self.trip_id}/itinerary", json={"expected_version": 1}
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})
        self.service.create_itinerary.assert_not_called()

    def test_passes_jwt_subject_and_maps_conflict_to_envelope(self) -> None:
        self.service.create_itinerary.side_effect = HTTPException(409, "Trip version conflict")

        response = self.client.post(
            f"/api/trips/{self.trip_id}/itinerary",
            json={"expected_version": 1},
            headers=bearer_headers("user-a"),
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"], "Trip version conflict")
        self.assertEqual(response.json()["path"], f"/api/trips/{self.trip_id}/itinerary")
        user_id, trip_id, body = self.service.create_itinerary.call_args.args
        self.assertEqual((user_id, trip_id, body.expected_version), ("user-a", self.trip_id, 1))

    def test_cancelled_planning_returns_499_without_body(self) -> None:
        with patch(
            "src.modules.trip.trip_router.run_until_disconnected", AsyncMock(return_value=None)
        ):
            response = self.client.post(
                f"/api/trips/{self.trip_id}/itinerary",
                json={"expected_version": 1},
                headers=bearer_headers("user-a"),
            )

        self.assertEqual(response.status_code, 499)

    def test_rejects_extra_fields(self) -> None:
        response = self.client.post(
            f"/api/trips/{self.trip_id}/itinerary",
            json={"expected_version": 1, "user_id": "user-b"},
            headers=bearer_headers("user-a"),
        )

        self.assertEqual(response.status_code, 422)
        self.service.create_itinerary.assert_not_called()


class ItineraryApiContractTests(unittest.TestCase):
    def test_planning_memory_contract_is_shared_by_sync_and_run_creation(self) -> None:
        schema = app.openapi()
        preview = schema["paths"]["/api/trips/{trip_id}/planning-memories"]["get"]
        response = preview["responses"]["200"]["content"]["application/json"]["schema"]
        self.assertTrue(preview["security"])
        self.assertTrue(response["$ref"].endswith("/TripPlanningMemoriesResponse"))
        for path in ("/api/trips/{trip_id}/itinerary", "/api/trips/{trip_id}/itinerary/runs"):
            request = schema["paths"][path]["post"]["requestBody"]["content"]["application/json"]
            self.assertTrue(request["schema"]["$ref"].endswith("/CreateItineraryRequest"))
        components = schema["components"]["schemas"]
        self.assertIn("excluded_memory_ids", components["CreateItineraryRequest"]["properties"])
        self.assertIn("applied_memories", components["PlannerMemoryContext"]["properties"])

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


class LocalTimeNormalizationUnitTests(unittest.TestCase):
    def test_to_local_time_preserves_wall_clock_for_naive_and_utc_z(self) -> None:
        from datetime import time, timedelta, timezone
        from zoneinfo import ZoneInfo

        from src.agentic.workflows.planning.nodes.enrich_slots import to_local_time

        zone = ZoneInfo("Asia/Ho_Chi_Minh")
        on_date = date(2026, 12, 1)

        # 1. Naive time
        naive = time(8, 30)
        self.assertEqual(to_local_time(naive, zone, on_date), time(8, 30))

        # 2. UTC "Z" time (emitted by RFC 3339 strict json format: "time")
        utc_z = time(8, 30, tzinfo=timezone.utc)
        self.assertEqual(to_local_time(utc_z, zone, on_date), time(8, 30))

        # 3. Explicit timezone offset (+07:00)
        vn_time = time(8, 30, tzinfo=timezone(timedelta(hours=7)))
        self.assertEqual(to_local_time(vn_time, zone, on_date), time(8, 30))

        # 4. Explicit non-local offset (e.g. +09:00 Tokyo time -> converts to +07:00 VN time)
        tokyo_time = time(10, 30, tzinfo=timezone(timedelta(hours=9)))
        self.assertEqual(to_local_time(tokyo_time, zone, on_date), time(8, 30))


class TripResponseDtoUnitTests(unittest.TestCase):
    def test_safe_state_extraction_and_field_isolation(self) -> None:
        from datetime import UTC, datetime
        from types import SimpleNamespace

        from src.modules.trip.trip_dto import TripResponse

        now = datetime.now(UTC)
        raw_state = {
            "profile": _profile(),
            "itinerary": {
                "trip_id": str(uuid4()),
                "destination_id": "da-lat",
                "days": [],
            },
            "validation": {
                "is_valid": True,
                "status": "valid",
                "violations": [],
                "summary": {
                    "total_cost_vnd": 0,
                    "has_incomplete_budget": False,
                    "total_activity_minutes": {},
                    "total_walking_distance_m": {},
                    "unverified_walking_legs": 0,
                },
            },
            "planner_rounds": 2,
            "weather_status": {"2026-12-01": "available"},
        }

        # Simulating TripStateModel SQLAlchemy instance with attributes
        trip_obj = SimpleNamespace(
            trip_id=uuid4(),
            destination_id="da-lat",
            requested_destination="Đà Lạt",
            title="My Trip",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 3),
            status="planned",
            version=3,
            created_at=now,
            updated_at=now,
            expires_at=now,
            state_json=raw_state,
        )

        resp = TripResponse.model_validate(trip_obj)
        self.assertIsNotNone(resp.itinerary)
        self.assertIsNotNone(resp.validation)
        self.assertEqual(resp.planner_rounds, 2)
        self.assertEqual(resp.weather_status, {"2026-12-01": "available"})
        self.assertNotIn("user_id", resp.model_dump())
        self.assertNotIn("state_json", resp.model_dump())

    def test_corrupted_state_json_does_not_break_response(self) -> None:
        from datetime import UTC, datetime
        from types import SimpleNamespace

        from src.modules.trip.trip_dto import TripResponse

        now = datetime.now(UTC)
        trip_obj = SimpleNamespace(
            trip_id=uuid4(),
            destination_id="da-lat",
            requested_destination="Đà Lạt",
            title="My Trip",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 3),
            status="planned",
            version=1,
            created_at=now,
            updated_at=now,
            expires_at=now,
            state_json={"itinerary": "corrupted", "validation": 123},
        )

        resp = TripResponse.model_validate(trip_obj)
        self.assertIsNone(resp.itinerary)
        self.assertIsNone(resp.validation)


class ItineraryProgressEventAndDtoExportsTests(unittest.TestCase):
    def test_itinerary_progress_event_contract(self) -> None:
        from pydantic import ValidationError

        from src.shared.itinerary_dto import (
            ItineraryProgressEvent,
            SlotDTO,
            SlotResponse,
            ValidationViolation,
            Violation,
            ViolationResponse,
        )

        self.assertIs(SlotResponse, SlotDTO)
        self.assertIs(ViolationResponse, Violation)
        self.assertIs(ValidationViolation, Violation)

        event = ItineraryProgressEvent(
            stage="draft_itinerary",
            round=1,
            status="running",
            destination_id="da-lat",
            message="Drafting initial itinerary",
        )
        self.assertEqual(event.stage, "draft_itinerary")
        self.assertEqual(event.round, 1)

        # Forbids extra fields and user_id
        with self.assertRaises(ValidationError):
            ItineraryProgressEvent(
                stage="draft_itinerary",
                round=1,
                status="running",
                destination_id="da-lat",
                user_id="user-a",  # type: ignore[call-arg]
            )


if __name__ == "__main__":
    unittest.main()
