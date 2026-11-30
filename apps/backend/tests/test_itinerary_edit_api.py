import copy
import unittest
from datetime import date, time
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import TypeAdapter, ValidationError

from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.privacy import (
    sanitize_replan_feedback,
    sanitize_replan_instruction,
    sanitize_replan_preferences,
)
from src.app import app
from src.db import get_db
from src.modules.trip import trip_dto
from src.modules.trip.trip_planning_service import TripPlanningService
from src.modules.trip.trip_service import TripService
from src.shared.itinerary_dto import DayPlanDTO, ItineraryDTO, SlotDTO
from tests.auth_helpers import bearer_headers, use_synthetic_auth
from tests.test_itinerary_api import _profile, _result
from tests.test_itinerary_validator import _make_weather
from tests.test_planner_graph import _Travel, _Weather
from tests.test_trip_workflow_service import FakeSession, FakeTripService

PLANNING = "src.modules.trip.trip_planning_service"


class ReplanSanitizerTests(unittest.TestCase):
    def test_only_unambiguous_positive_preferences_cross_provider_boundary(self):
        self.assertEqual(
            sanitize_replan_instruction("Ưu tiên nhiều điểm trong nhà"),
            "Apply only these server-approved preferences: indoor.",
        )
        for instruction in (
            "Avoid indoor stops",
            "Không đi trong nhà",
            "I want more walking",
            "đừng chọn điểm rẻ",
        ):
            self.assertEqual(
                sanitize_replan_instruction(instruction),
                "Apply only verified destination facts and keep the current itinerary structure.",
            )

    def test_structured_preferences_map_to_fixed_provider_safe_intents(self):
        self.assertEqual(
            sanitize_replan_preferences(("weather_rain", "indoor", "reduce_travel")),
            ["weather: rain", "indoor", "reduce travel"],
        )
        self.assertEqual(
            sanitize_replan_feedback(("indoor",), "Ưu tiên ngoài trời và giảm di chuyển"),
            ["Apply only these server-approved preferences: indoor, reduce travel."],
        )


class ReplanRequestTests(unittest.TestCase):
    def test_preferences_are_closed_non_conflicting_and_note_is_optional(self):
        request = trip_dto.ReplanItineraryRequest.model_validate(
            {"expected_version": 3, "preferences": ["indoor"]}
        )
        self.assertEqual(request.instruction, None)
        self.assertEqual(request.preferences, ("indoor",))

        for payload in (
            {"expected_version": 3, "preferences": ["unknown"]},
            {"expected_version": 3, "preferences": ["indoor", "indoor"]},
            {"expected_version": 3, "preferences": ["indoor", "outdoor"]},
            {"expected_version": 3, "preferences": ["weather_rain", "weather_sunny"]},
            {"expected_version": 3, "instruction": "   "},
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(ValidationError):
                    trip_dto.ReplanItineraryRequest.model_validate(payload)


def saved_state():
    itinerary = ItineraryDTO(
        destination_id="da-lat",
        days=(
            DayPlanDTO(
                day_number=1,
                date=date(2026, 12, 1),
                slots=(
                    SlotDTO(
                        slot_id="d1-s1",
                        poi_id="da-lat:poi:003",
                        destination_id="da-lat",
                        start_time=time(9),
                        end_time=time(10),
                        cost_vnd=100000,
                        opening_hours="08:00-17:00",
                        price_status="verified",
                    ),
                ),
            ),
        ),
    )
    profile = _profile()
    profile["lodging"] = {"mode": "none"}
    return {
        "profile": profile,
        "itinerary_confirmation": "confirmed",
        "itinerary": {
            "itinerary": itinerary.model_dump(mode="json"),
            "validation": _result(uuid4()).validation.model_dump(mode="json"),
        },
    }


class ItineraryEditHttpTests(unittest.TestCase):
    def setUp(self):
        use_synthetic_auth(self)
        database = patch.dict(app.dependency_overrides, {get_db: lambda: AsyncMock()})
        database.start()
        self.addCleanup(database.stop)
        self.client = TestClient(app, raise_server_exceptions=False)

    def test_edit_and_replan_require_authentication(self):
        for method, suffix, payload in (
            (
                "patch",
                "",
                {"kind": "note", "slot_id": "d1-s1", "note": "Bring water", "expected_version": 5},
            ),
            ("post", "/replan", {"instruction": "More indoor stops", "expected_version": 5}),
        ):
            response = getattr(self.client, method)(
                f"/api/trips/{uuid4()}/itinerary{suffix}", json=payload
            )
            self.assertEqual(response.status_code, 401)
            self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})

    def test_edit_rejects_owner_destination_and_mixed_variant_fields(self):
        for extra in (
            {"user_id": "foreign"},
            {"destination_id": "nha-trang"},
            {"poi_id": "da-lat:poi:001"},
        ):
            response = self.client.patch(
                f"/api/trips/{uuid4()}/itinerary",
                headers=bearer_headers("user-a"),
                json={
                    "kind": "note",
                    "slot_id": "d1-s1",
                    "note": "Bring water",
                    "expected_version": 5,
                    **extra,
                },
            )
            self.assertEqual(response.status_code, 422)

    def test_trip_response_exposes_completed_slot_ids_for_edit_controls(self):
        response = trip_dto.TripResponse.model_validate(
            SimpleNamespace(
                trip_id=uuid4(),
                destination_id="da-lat",
                requested_destination="Đà Lạt",
                title="Trip",
                start_date="2026-12-01",
                end_date="2026-12-02",
                status="planned",
                version=5,
                created_at="2026-11-14T00:00:00Z",
                updated_at="2026-11-14T00:00:00Z",
                expires_at="2026-12-10T00:00:00Z",
                state_json={"completed_slot_ids": ["d1-s1"]},
            )
        )
        self.assertEqual(response.completed_slot_ids, ["d1-s1"])


class ItineraryEditServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        weather_patch = patch(
            "src.agentic.tools.get_weather_forecast.tool.WeatherForecastTool.__call__",
            new=_Weather.__call__,
        )
        weather_patch.start()
        self.addCleanup(weather_patch.stop)
        self.log = []
        self.state = saved_state()
        self.original = copy.deepcopy(self.state)
        self.row = SimpleNamespace(
            trip_id=uuid4(),
            version=5,
            destination_id="da-lat",
            status="planned",
            state_json=self.state,
        )
        self.service = TripService(FakeSession(self.log))
        self.service.get_trip = AsyncMock(return_value=self.row)
        self.service.update_trip_state = AsyncMock(return_value=SimpleNamespace(version=6))

    async def edit(self, **payload):
        self.assertTrue(
            hasattr(self.service, "patch_itinerary"), "deterministic edit service is absent"
        )
        values = {
            "kind": "note",
            "expected_version": 5,
            "slot_id": "d1-s1",
            "note": "Bring water",
            **payload,
        }
        if values["kind"] != "note":
            values.pop("note")
        body = TypeAdapter(trip_dto.PatchItineraryRequest).validate_python(values)
        return await self.service.patch_itinerary("user-a", self.row.trip_id, body)

    async def test_note_updates_only_note_without_validator_or_model(self):
        with (
            patch(f"{PLANNING}.create_planner_agent") as planner,
            patch("src.modules.trip.trip_service.ItineraryValidator") as validator,
            patch(f"{PLANNING}.create_planning_review_agent") as reviewers,
        ):
            response = await self.edit()
        validator.assert_not_called()
        reviewers.assert_not_called()
        self.assertTrue(response.applied)
        self.assertEqual(response.version, 6)
        self.assertEqual(response.candidate.days[0].slots[0].note, "Bring water")
        self.assertEqual(self.state, self.original)
        planner.assert_not_called()
        self.service.update_trip_state.assert_awaited_once()
        stored = self.service.update_trip_state.call_args.kwargs
        self.assertEqual(stored["expected_version"], 5)
        self.assertEqual(stored["destination_id"], "da-lat")
        self.assertEqual(stored["state_json"]["itinerary_confirmation"], "confirmed")

    async def test_invalid_time_returns_findings_without_mutating_confirmed_itinerary(self):
        response = await self.edit(kind="reschedule", start_time="18:00", end_time="19:00")
        self.assertFalse(response.applied)
        self.assertEqual(response.version, 5)
        self.assertEqual(response.validation.status, "invalid")
        self.assertIn("outside_opening_hours", [v.rule for v in response.validation.violations])
        self.service.update_trip_state.assert_not_called()
        self.assertEqual(self.state, self.original)

    async def test_valid_time_edit_validates_and_applies_without_planner(self):
        with patch(f"{PLANNING}.create_planner_agent") as planner:
            response = await self.edit(kind="reschedule", start_time="10:00", end_time="11:00")
        self.assertTrue(response.applied)
        self.assertEqual(response.candidate.days[0].slots[0].start_time, time(10))
        planner.assert_not_called()

    async def test_rejects_non_positive_time_window_without_opening_hours(self):
        for hours in (None, "24/7"):
            for end_time in ("10:00", "09:00"):
                with self.subTest(opening_hours=hours, end_time=end_time):
                    slot = self.state["itinerary"]["itinerary"]["days"][0]["slots"][0]
                    slot.update(opening_hours=hours, opening_hours_status="unverified")
                    original = copy.deepcopy(self.state)
                    response = await self.edit(
                        kind="reschedule", start_time="10:00", end_time=end_time
                    )
                    self.assertFalse(response.applied)
                    self.assertEqual(response.version, 5)
                    self.assertEqual(response.validation.status, "invalid")
                    self.assertIn(
                        "invalid_time_window", [v.rule for v in response.validation.violations]
                    )
                    self.service.update_trip_state.assert_not_called()
                    self.assertEqual(self.state, original)

    async def test_semantic_edit_updates_weather_status_to_match_refreshed_forecast(self):
        for available in (False, True):
            with self.subTest(available=available):
                self.state["itinerary"]["weather_status"] = {
                    "2026-12-01": "unavailable" if available else "available"
                }
                forecast = _make_weather(day_date=date(2026, 12, 1))
                with (
                    patch(
                        "src.modules.trip.trip_service.is_within_forecast_window",
                        return_value=available,
                    ),
                    patch(
                        "src.agentic.tools.get_weather_forecast.tool.WeatherForecastTool.__call__",
                        AsyncMock(return_value=forecast),
                    ),
                ):
                    response = await self.edit(
                        kind="reschedule", start_time="10:00", end_time="11:00"
                    )
                self.assertTrue(response.applied)
                stored = self.service.update_trip_state.call_args.kwargs["state_json"]["itinerary"]
                self.assertEqual(
                    stored["weather_status"],
                    {"2026-12-01": "available" if available else "unavailable"},
                )
                self.assertEqual(
                    stored["itinerary"]["days"][0]["weather"]["status"],
                    "available" if available else "unavailable",
                )

    async def test_rejects_completed_slot_and_stale_version(self):
        for changes in ({"expected_version": 4}, {}):
            if not changes:
                self.state["completed_slot_ids"] = ["d1-s1"]
            with self.assertRaises(HTTPException) as caught:
                await self.edit(**changes)
            self.assertEqual(caught.exception.status_code, 409)
        self.service.update_trip_state.assert_not_called()

    async def test_cross_destination_and_unknown_poi_are_rejected(self):
        for poi_id in ("nha-trang:poi:001", "da-lat:poi:missing"):
            with self.assertRaises(HTTPException) as caught:
                await self.edit(kind="replace_poi", poi_id=poi_id)
            self.assertEqual(caught.exception.status_code, 404)
        self.service.update_trip_state.assert_not_called()

    async def test_foreign_owner_and_cas_conflict_do_not_apply(self):
        self.service.get_trip.side_effect = HTTPException(404, "Trip not found")
        with self.assertRaises(HTTPException) as caught:
            await self.edit()
        self.assertEqual(caught.exception.status_code, 404)
        self.service.update_trip_state.assert_not_called()
        self.service.get_trip.side_effect = None
        self.service.update_trip_state.side_effect = HTTPException(409, "Trip version conflict")
        with self.assertRaises(HTTPException) as caught:
            await self.edit()
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(self.state, self.original)

    async def test_replacement_uses_catalog_facts_and_validates_without_model(self):
        response = await self.edit(kind="replace_poi", poi_id="da-lat:poi:001")
        self.assertEqual(response.candidate.days[0].slots[0].poi_id, "da-lat:poi:001")
        self.assertNotEqual(response.candidate.days[0].slots[0].cost_vnd, 100000)
        self.assertTrue(response.applied)
        self.assertEqual(self.state, self.original)

    async def test_routing_failure_keeps_confirmed_itinerary(self):
        node = self.state["itinerary"]["itinerary"]["days"][0]
        second = dict(
            node["slots"][0],
            slot_id="d1-s2",
            poi_id="da-lat:poi:001",
            start_time="11:00:00",
            end_time="12:00:00",
        )
        node["slots"].append(second)
        original = copy.deepcopy(self.state)
        with (
            patch(
                "src.agentic.tools.get_travel_time.tool.TravelTimeTool.__call__",
                AsyncMock(side_effect=ToolError("timeout", "routing")),
            ),
            self.assertRaises(HTTPException) as caught,
        ):
            await self.edit(kind="replace_poi", poi_id="da-lat:poi:002")
        self.assertEqual(caught.exception.status_code, 503)
        self.service.update_trip_state.assert_not_called()
        self.assertEqual(self.state, original)

    async def test_weather_failure_keeps_confirmed_itinerary(self):
        with (
            patch("src.modules.trip.trip_service.is_within_forecast_window", return_value=True),
            patch(
                "src.agentic.tools.get_weather_forecast.tool.WeatherForecastTool.__call__",
                AsyncMock(side_effect=ToolError("timeout", "weather")),
            ),
            self.assertRaises(HTTPException) as caught,
        ):
            await self.edit(kind="reschedule", start_time="10:00", end_time="11:00")
        self.assertEqual(caught.exception.status_code, 503)
        self.service.update_trip_state.assert_not_called()
        self.assertEqual(self.state, self.original)


class ItineraryReplanTests(unittest.IsolatedAsyncioTestCase):
    async def test_explicit_replan_calls_planner_and_reviewers_and_persists_draft(self):
        log = []
        trips = FakeTripService(log, saved_state())
        service = TripPlanningService(FakeSession(log), trips)
        self.assertTrue(hasattr(service, "replan_itinerary"), "explicit replan service is absent")
        planner = SimpleNamespace(plan=AsyncMock(return_value=_result(trips.row.trip_id)))
        review = SimpleNamespace(
            coordinate=AsyncMock(
                return_value=SimpleNamespace(
                    review_results=(),
                    review_rounds_completed=1,
                    requires_user_attention=False,
                    unresolved_high_findings=False,
                )
            )
        )
        with (
            patch(f"{PLANNING}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{PLANNING}.create_planner_agent", return_value=planner),
            patch(f"{PLANNING}.create_planning_review_agent", return_value=review),
            patch(f"{PLANNING}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            response = await service.replan_itinerary(
                "user-a",
                trips.row.trip_id,
                trip_dto.ReplanItineraryRequest(
                    expected_version=5, instruction="More indoor stops"
                ),
            )
        self.assertEqual(response.status, "draft")
        self.assertEqual(response.version, 6)
        planner.plan.assert_awaited_once()
        self.assertIn("indoor", str(planner.plan.call_args.kwargs["feedback"]).lower())
        review.coordinate.assert_awaited_once()
        self.assertEqual(trips.update_calls[0]["state_json"]["itinerary_confirmation"], "draft")

    async def test_replan_rejects_completed_and_stale_before_model_calls(self):
        for changes, version in (({"completed_slot_ids": ["d1-s1"]}, 5), ({}, 4)):
            log = []
            trips = FakeTripService(log, {**saved_state(), **changes})
            service = TripPlanningService(FakeSession(log), trips)
            with (
                patch(f"{PLANNING}.create_agent_runtime") as runtime,
                self.assertRaises(HTTPException) as caught,
            ):
                await service.replan_itinerary(
                    "user-a",
                    trips.row.trip_id,
                    trip_dto.ReplanItineraryRequest(
                        expected_version=version, instruction="More indoor stops"
                    ),
                )
            self.assertEqual(caught.exception.status_code, 409)
            runtime.assert_not_called()
            self.assertEqual(trips.update_calls, [])

    async def test_replan_sends_only_server_approved_intents_to_planner(self):
        log = []
        trips = FakeTripService(log, saved_state())
        service = TripPlanningService(FakeSession(log), trips)
        planner = SimpleNamespace(plan=AsyncMock(return_value=_result(trips.row.trip_id)))
        review = SimpleNamespace(
            coordinate=AsyncMock(
                return_value=SimpleNamespace(
                    review_results=(),
                    review_rounds_completed=1,
                    requires_user_attention=False,
                    unresolved_high_findings=False,
                )
            )
        )
        with (
            patch(f"{PLANNING}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{PLANNING}.create_planner_agent", return_value=planner),
            patch(f"{PLANNING}.create_planning_review_agent", return_value=review),
            patch(f"{PLANNING}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            await service.replan_itinerary(
                "user-a",
                trips.row.trip_id,
                trip_dto.ReplanItineraryRequest(
                    expected_version=5,
                    instruction="Tôi bị hen suyễn, tên tôi là Nguyễn Văn A; ưu tiên trong nhà",
                ),
            )
        feedback = str(planner.plan.call_args.kwargs["feedback"])
        self.assertNotIn("hen suyễn", feedback.lower())
        self.assertNotIn("nguyễn văn a", feedback.lower())
        self.assertEqual(
            planner.plan.call_args.kwargs["feedback"],
            ["Apply only these server-approved preferences: indoor."],
        )

    async def test_replan_tool_failure_keeps_confirmed_itinerary(self):
        log = []
        state = saved_state()
        trips = FakeTripService(log, state)
        original = copy.deepcopy(state)
        service = TripPlanningService(FakeSession(log), trips)
        planner = SimpleNamespace(plan=AsyncMock(side_effect=ToolError("timeout", "planner")))
        with (
            patch(f"{PLANNING}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{PLANNING}.create_planner_agent", return_value=planner),
            patch(f"{PLANNING}.DatabaseTraceSink", return_value=AsyncMock()),
            self.assertRaises(HTTPException) as caught,
        ):
            await service.replan_itinerary(
                "user-a",
                trips.row.trip_id,
                trip_dto.ReplanItineraryRequest(
                    expected_version=5, instruction="More indoor stops"
                ),
            )
        self.assertEqual(caught.exception.status_code, 503)
        self.assertEqual(state, original)
        self.assertEqual(trips.update_calls, [])

    async def test_replan_redacts_identifiers_and_does_not_send_saved_notes(self):
        log = []
        state = saved_state()
        state["itinerary"]["itinerary"]["days"][0]["slots"][0]["note"] = "Private user note"
        trips = FakeTripService(log, state)
        service = TripPlanningService(FakeSession(log), trips)
        planner = SimpleNamespace(plan=AsyncMock(return_value=_result(trips.row.trip_id)))
        review = SimpleNamespace(
            coordinate=AsyncMock(
                return_value=SimpleNamespace(
                    review_results=(),
                    review_rounds_completed=1,
                    requires_user_attention=False,
                    unresolved_high_findings=False,
                )
            )
        )
        with (
            patch(f"{PLANNING}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{PLANNING}.create_planner_agent", return_value=planner),
            patch(f"{PLANNING}.create_planning_review_agent", return_value=review),
            patch(f"{PLANNING}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            await service.replan_itinerary(
                "user-a",
                trips.row.trip_id,
                trip_dto.ReplanItineraryRequest(
                    expected_version=5, instruction="Meet test@example.com at 11.12345, 108.12345"
                ),
            )
        forwarded = str(planner.plan.call_args.kwargs)
        self.assertNotIn("test@example.com", forwarded)
        self.assertNotIn("11.12345", forwarded)
        self.assertNotIn("Private user note", forwarded)


class UpdateSlotDtoAndHttpTests(unittest.TestCase):
    def setUp(self):
        use_synthetic_auth(self)
        database = patch.dict(app.dependency_overrides, {get_db: lambda: AsyncMock()})
        database.start()
        self.addCleanup(database.stop)
        self.client = TestClient(app, raise_server_exceptions=False)

    def test_update_slot_dto_validates_fields_with_single_fault_isolation(self):
        adapter = TypeAdapter(trip_dto.PatchItineraryRequest)
        valid = adapter.validate_python(
            {
                "kind": "update_slot",
                "expected_version": 5,
                "slot_id": "d1-s1",
                "poi_id": "da-lat:poi:001",
                "start_time": "09:00",
                "end_time": "10:30",
                "note": "Mang áo ấm",
            }
        )
        self.assertEqual(valid.kind, "update_slot")
        self.assertEqual(valid.poi_id, "da-lat:poi:001")
        self.assertEqual(valid.start_time, time(9, 0))
        self.assertEqual(valid.end_time, time(10, 30))
        self.assertEqual(valid.note, "Mang áo ấm")

        partial = adapter.validate_python(
            {
                "kind": "update_slot",
                "expected_version": 5,
                "slot_id": "d1-s1",
                "note": "Chỉ đổi ghi chú",
            }
        )
        self.assertIsNone(partial.poi_id)
        self.assertIsNone(partial.start_time)
        self.assertIsNone(partial.end_time)

        invalid_payloads = (
            {"kind": "update_slot", "expected_version": 5, "slot_id": "d1-s1", "poi_id": ""},
            {"kind": "update_slot", "expected_version": 5, "slot_id": "d1-s1", "note": "x" * 301},
            {
                "kind": "update_slot",
                "expected_version": 5,
                "slot_id": "d1-s1",
                "start_time": "09:00:00Z",
            },
            {
                "kind": "update_slot",
                "expected_version": 5,
                "slot_id": "d1-s1",
                "end_time": "10:00:00+07:00",
            },
            {
                "kind": "update_slot",
                "expected_version": 5,
                "slot_id": "d1-s1",
                "user_id": "attacker",
            },
            {
                "kind": "update_slot",
                "expected_version": 5,
                "slot_id": "d1-s1",
                "destination_id": "nha-trang",
            },
        )
        for payload in invalid_payloads:
            with self.subTest(payload=payload), self.assertRaises(ValidationError):
                adapter.validate_python(payload)

    def test_http_patch_update_slot_requires_auth_and_forbids_owner_spoof(self):
        unauth = self.client.patch(
            f"/api/trips/{uuid4()}/itinerary",
            json={"kind": "update_slot", "expected_version": 5, "slot_id": "d1-s1", "note": "ok"},
        )
        self.assertEqual(unauth.status_code, 401)
        self.assertEqual(set(unauth.json()), {"path", "timestamp", "detail"})

        spoof = self.client.patch(
            f"/api/trips/{uuid4()}/itinerary",
            headers=bearer_headers("user-a"),
            json={
                "kind": "update_slot",
                "expected_version": 5,
                "slot_id": "d1-s1",
                "user_id": "user-b",
            },
        )
        self.assertEqual(spoof.status_code, 422)


class UpdateSlotServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.log = []
        self.state = saved_state()
        day = self.state["itinerary"]["itinerary"]["days"][0]
        day["date"] = "2026-12-20"
        day["slots"].append(
            dict(
                day["slots"][0],
                slot_id="d1-s2",
                poi_id="da-lat:poi:002",
                start_time="11:00:00",
                end_time="12:30:00",
            )
        )
        self.original = copy.deepcopy(self.state)
        self.row = SimpleNamespace(
            trip_id=uuid4(),
            version=5,
            destination_id="da-lat",
            status="planned",
            state_json=self.state,
        )
        self.service = TripService(FakeSession(self.log))
        self.service.get_trip = AsyncMock(return_value=self.row)
        self.service.update_trip_state = AsyncMock(return_value=SimpleNamespace(version=6))
        self._weather_patch = patch(
            "src.agentic.tools.get_weather_forecast.tool.WeatherForecastTool.__call__",
            AsyncMock(return_value=_make_weather(day_date=date(2026, 12, 20))),
        )
        self._weather_patch.start()
        self.addCleanup(self._weather_patch.stop)
        self.travel_call = AsyncMock(side_effect=_Travel().__call__)
        travel_patch = patch(
            "src.agentic.tools.get_travel_time.tool.TravelTimeTool.__call__", self.travel_call
        )
        travel_patch.start()
        self.addCleanup(travel_patch.stop)

    async def test_update_slot_atomically_updates_poi_times_note_and_recomputes_legs(self):
        adapter = TypeAdapter(trip_dto.PatchItineraryRequest)
        body = adapter.validate_python(
            {
                "kind": "update_slot",
                "expected_version": 5,
                "slot_id": "d1-s1",
                "poi_id": "da-lat:poi:001",
                "start_time": "08:30",
                "end_time": "10:00",
                "note": "Ghé sớm tránh đông",
            }
        )
        response = await self.service.patch_itinerary("user-a", self.row.trip_id, body)

        self.assertTrue(response.applied)
        self.assertEqual(response.version, 6)
        updated_slot = response.candidate.days[0].slots[0]
        self.assertEqual(updated_slot.poi_id, "da-lat:poi:001")
        self.assertEqual(updated_slot.start_time, time(8, 30))
        self.assertEqual(updated_slot.end_time, time(10, 0))
        self.assertEqual(updated_slot.note, "Ghé sớm tránh đông")
        self.assertNotEqual(updated_slot.cost_vnd, 100000)
        self.travel_call.assert_awaited_once()
        leg = response.candidate.days[0].slots[1]
        self.assertEqual(leg.travel_minutes_from_prev, 15)
        self.assertEqual(leg.travel_distance_m_from_prev, 4000)
        self.assertEqual(leg.travel_status, "verified")
        self.service.update_trip_state.assert_awaited_once()
        self.assertEqual(self.state, self.original)

    async def test_update_slot_rejects_completed_slot_stale_version_cross_dest_and_invalid_window(
        self,
    ):
        adapter = TypeAdapter(trip_dto.PatchItineraryRequest)

        stale_body = adapter.validate_python(
            {"kind": "update_slot", "expected_version": 4, "slot_id": "d1-s1", "note": "x"}
        )
        with self.assertRaises(HTTPException) as stale_err:
            await self.service.patch_itinerary("user-a", self.row.trip_id, stale_body)
        self.assertEqual(stale_err.exception.status_code, 409)

        for bad_poi in ("nha-trang:poi:001", "da-lat:poi:missing"):
            bad_poi_body = adapter.validate_python(
                {
                    "kind": "update_slot",
                    "expected_version": 5,
                    "slot_id": "d1-s1",
                    "poi_id": bad_poi,
                }
            )
            with self.assertRaises(HTTPException) as poi_err:
                await self.service.patch_itinerary("user-a", self.row.trip_id, bad_poi_body)
            self.assertEqual(poi_err.exception.status_code, 404)

        invalid_hours_body = adapter.validate_python(
            {
                "kind": "update_slot",
                "expected_version": 5,
                "slot_id": "d1-s1",
                "start_time": "19:00",
                "end_time": "20:00",
            }
        )
        invalid_resp = await self.service.patch_itinerary(
            "user-a", self.row.trip_id, invalid_hours_body
        )
        self.assertFalse(invalid_resp.applied)
        self.assertEqual(invalid_resp.validation.status, "invalid")

        self.state["completed_slot_ids"] = ["d1-s1"]
        completed_body = adapter.validate_python(
            {"kind": "update_slot", "expected_version": 5, "slot_id": "d1-s1", "note": "locked"}
        )
        with self.assertRaises(HTTPException) as completed_err:
            await self.service.patch_itinerary("user-a", self.row.trip_id, completed_body)
        self.assertEqual(completed_err.exception.status_code, 409)
        self.service.update_trip_state.assert_not_called()
