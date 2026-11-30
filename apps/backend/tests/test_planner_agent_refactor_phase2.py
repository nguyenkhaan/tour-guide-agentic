"""Phase 2 independent verification tests for PS2.1.4 planner agent refactor."""

import copy
import shutil
import tempfile
import unittest
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import yaml
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.agentic.memory.contract import UserPreferenceMemoryItem, UserPreferenceSnapshot
from src.agentic.memory.reader import MemoryReader
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.get_travel_time.contract import TravelTimeOutput, TravelTimeRequest
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.contract import SearchPoiRequest
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.planning.contract import (
    PlannerDraft,
    PlannerDraftDay,
    PlannerDraftStop,
)
from src.agentic.workflows.planning.graph import build_planner_agent
from src.app import app
from src.db import get_db
from src.models.trip_states import TripStateModel
from src.modules.trip import trip_dto
from src.modules.trip.trip_planning_service import TripPlanningService
from src.modules.trip.trip_service import TripService
from src.services.destination_registry import REPOSITORY_ROOT, DestinationRegistry
from src.shared.itinerary_dto import CreateItineraryRequest
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile
from tests.auth_helpers import bearer_headers, use_synthetic_auth
from tests.test_itinerary_api import _result
from tests.test_itinerary_run_polling import approved_review
from tests.test_planner_agent_refactor import (
    _context,
    _FakeModel,
    _FakeTravelTool,
    _FakeWeatherTool,
    _InMemoryReadSession,
    _two_day_state,
)
from tests.test_trip_workflow_service import FakeSession, FakeTripService

PLANNING = "src.modules.trip.trip_planning_service"


class CrossDestinationAndSessionEdgeCaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_memory_reader_returns_empty_snapshot_when_user_has_no_records(self) -> None:
        session = _InMemoryReadSession()
        reader = MemoryReader(session)  # type: ignore[arg-type]
        snapshot = await reader.read_user_preferences(
            _context(user_id="new-user", destination_id="da-lat")
        )
        self.assertIsNone(snapshot.default_budget_vnd)
        self.assertIsNone(snapshot.locale)
        self.assertEqual(snapshot.profile_preferences, {})
        self.assertEqual(snapshot.active_memories, ())
        self.assertEqual(snapshot.visited_poi_ids, ())
        self.assertEqual(snapshot.dietary_tags, ())

    async def test_get_trip_context_rejects_cross_destination_trip_for_same_owner(self) -> None:
        now = datetime.now(UTC)
        trip_id = uuid4()
        nha_trang_trip = TripStateModel(
            trip_id=trip_id,
            user_id="user-a",
            destination_id="nha-trang",
            requested_destination="Nha Trang",
            title="Nha Trang Trip",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 2),
            status="planned",
            version=2,
            state_json=_two_day_state(),
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=10),
        )
        session = _InMemoryReadSession(trips=[nha_trang_trip], now=now)
        destinations = DestinationRegistry()
        registry = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            _FakeWeatherTool(),
            session=session,  # type: ignore[arg-type]
        )
        tool = registry.require(
            "get_trip_context",
            _context(user_id="user-a", trip_id=trip_id, destination_id="da-lat"),
        )
        with self.assertRaises(ToolError) as raised:
            await tool.ainvoke({})
        self.assertEqual(raised.exception.code, "not_found")

    def test_session_tools_omitted_without_session(self) -> None:
        destinations = DestinationRegistry()
        registry = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            _FakeWeatherTool(),
        )
        names = {tool.name for tool in registry.for_context(_context())}
        self.assertNotIn("get_user_preferences", names)
        self.assertNotIn("get_trip_context", names)
        self.assertNotIn("validate_itinerary_candidate", names)


class RichPoiCatalogAndRestrictionTests(unittest.IsolatedAsyncioTestCase):
    async def test_hotel_search_and_detail_preserve_ratings_tiers_and_verification_status(
        self,
    ) -> None:
        registry = DestinationRegistry()
        for destination_id in ("da-lat", "nha-trang"):
            with self.subTest(destination_id=destination_id):
                search = PoiSearchTool(registry)
                result = await search(
                    SearchPoiRequest(
                        destination_id=destination_id,
                        category="accommodation",
                        limit=15,
                    )
                )
                expected = {
                    item["poi_id"]: item
                    for item in registry.list_pois(destination_id)
                    if item["category"] == "accommodation"
                }
                self.assertEqual({item.poi_id for item in result.items}, set(expected))
                tools = AgentToolRegistry(registry, search, _FakeWeatherTool())
                detail = await tools.require(
                    "get_poi", _context(destination_id=destination_id)
                ).ainvoke({"poi_id": f"{destination_id}:poi:040"})
                for item in (*result.items, detail):
                    source = expected[item.poi_id]
                    self.assertEqual(item.star_rating, source["star_rating"])
                    self.assertEqual(item.price_tier, source["price_tier"])
                    self.assertEqual(item.check_in_time, source["check_in_time"])
                    self.assertEqual(item.check_out_time, source["check_out_time"])
                    self.assertEqual(item.reception_hours, source["reception_hours"])
                    self.assertEqual(item.star_rating_status, source["star_rating_status"])
                    self.assertEqual(
                        item.price_status,
                        source["price_status"]
                        if source["ticket_price_vnd"] is not None
                        else "unverified",
                    )
                    self.assertEqual(
                        item.opening_hours_status,
                        source["opening_hours_status"]
                        if source["opening_hours"] is not None
                        else "unverified",
                    )

    async def test_hotel_rating_requires_approved_source_before_becoming_verified(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "data"
            shutil.copytree(REPOSITORY_ROOT / "data", root)
            path = root / "destinations/da-lat/hotel-pois.yaml"
            document = yaml.safe_load(path.read_text(encoding="utf-8"))
            document["pois"][0]["star_rating_status"] = "verified"
            path.write_text(yaml.safe_dump(document, allow_unicode=True), encoding="utf-8")
            hotels = await PoiSearchTool(DestinationRegistry(root))(
                SearchPoiRequest(destination_id="da-lat", category="accommodation", limit=15)
            )
        self.assertTrue(all(hotel.star_rating_status == "unverified" for hotel in hotels.items))

    async def test_search_poi_and_get_poi_expose_additional_2026_11_14_pricing_and_hours_fields(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "data"
            shutil.copytree(REPOSITORY_ROOT / "data", root)
            path = root / "destinations/da-lat/pois.yaml"
            document = yaml.safe_load(path.read_text(encoding="utf-8"))
            poi = document["pois"][0]
            source_id = poi["source_urls"][0]["source_id"]
            poi["avg_visit_minutes"] = 75
            poi["ticket_price_scope"] = "entrance_only"
            poi["ticket_price_note"] = "Includes shuttle bus"
            poi["price_range_vnd"] = {
                "min": 50000,
                "max": 120000,
                "source_id": source_id,
                "price_status": "verified",
            }
            poi["reception_hours"] = "07:00-22:00"
            path.write_text(yaml.safe_dump(document, allow_unicode=True), encoding="utf-8")

            registry = DestinationRegistry(root)
            search_res = await PoiSearchTool(registry)(
                SearchPoiRequest(destination_id="da-lat", limit=5)
            )
            tool_registry = AgentToolRegistry(
                registry,
                PoiSearchTool(registry),
                _FakeWeatherTool(),
            )
            get_poi_tool = tool_registry.require("get_poi", _context(destination_id="da-lat"))
            detail_res = await get_poi_tool.ainvoke({"poi_id": poi["poi_id"]})

        for obj in (search_res.items[0], detail_res):
            self.assertEqual(obj.avg_visit_minutes, 75)
            self.assertEqual(obj.ticket_price_scope, "entrance_only")
            self.assertEqual(obj.ticket_price_note, "Includes shuttle bus")
            self.assertIsNotNone(obj.price_range_vnd)
            assert obj.price_range_vnd is not None
            self.assertEqual(obj.price_range_vnd.min, 50000)
            self.assertEqual(obj.price_range_vnd.max, 120000)
            self.assertEqual(obj.reception_hours, "07:00-22:00")

    async def test_gather_facts_excludes_pois_in_active_official_restricted_area(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "data"
            shutil.copytree(REPOSITORY_ROOT / "data", root)
            pois_doc = yaml.safe_load(
                (root / "destinations/da-lat/pois.yaml").read_text(encoding="utf-8")
            )
            target_poi = pois_doc["pois"][0]

            restrictions_path = root / "destinations/da-lat/restrictions.yaml"
            restrictions_doc = yaml.safe_load(restrictions_path.read_text(encoding="utf-8"))
            inventory_path = root / "sources/inventory.yaml"
            inventory_doc = yaml.safe_load(inventory_path.read_text(encoding="utf-8"))
            alert_url = "https://lamdong.gov.vn/test-landslide-closure"
            inventory_doc["sources"].append(
                {
                    "source_id": "src:da-lat:test-official-warning",
                    "destination_id": "da-lat",
                    "url": alert_url,
                    "status": "approved",
                    "reviewer": "synthetic-reviewer",
                }
            )
            inventory_path.write_text(
                yaml.safe_dump(inventory_doc, allow_unicode=True), encoding="utf-8"
            )
            now = datetime.now(UTC)
            restrictions_doc["restrictions"].append(
                {
                    "area_id": "da-lat:hazard:test-closed",
                    "name": "Temporary Landslide Closure",
                    "destination_id": "da-lat",
                    "area_kind": "active_restriction",
                    "warning_level": "high",
                    "status": "active",
                    "published_at": (now - timedelta(days=2)).isoformat(),
                    "effective_from": (now - timedelta(days=1)).isoformat(),
                    "effective_until": (now + timedelta(days=30)).isoformat(),
                    "geometry_type": "circle",
                    "geometry_scope": "hazard_boundary",
                    "geometry_source": alert_url,
                    "center": {"lat": target_poi["lat"], "lon": target_poi["lon"]},
                    "radius_meters": 250,
                    "source_url": alert_url,
                    "source_evidence_type": "official_warning",
                    "source_review_status": "approved",
                }
            )
            restrictions_path.write_text(
                yaml.safe_dump(restrictions_doc, allow_unicode=True), encoding="utf-8"
            )

            destinations = DestinationRegistry(root)
            context = _context()
            events: list[TraceEvent] = []

            async def sink(event: TraceEvent) -> None:
                events.append(event)

            draft = PlannerDraft(
                days=[
                    PlannerDraftDay(
                        day_number=1,
                        stops=[
                            PlannerDraftStop(
                                poi_id="da-lat:poi:003",
                                start_time=time(9, 0),
                                end_time=time(10, 30),
                            )
                        ],
                    )
                ]
            )
            runtime = AgentRuntime(
                context=context,
                model=_FakeModel([draft]),  # type: ignore[arg-type]
                trace=TraceRecorder(context, sink),
                model_provider="fake",
                model_name="fake-planner",
            )
            tools = AgentToolRegistry(
                destinations,
                PoiSearchTool(destinations),
                _FakeWeatherTool(),
                travel=_FakeTravelTool(),  # type: ignore[arg-type]
            )
            agent = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
            profile = TripProfile(
                destination_id="da-lat",
                start_date=date(2026, 12, 20),
                end_date=date(2026, 12, 20),
                travelers=Travelers(adults=2),
                budget_vnd=BudgetVnd(total=5_000_000),
                interests=["nature"],
                pace="moderate",
                transport="motorbike",
                missing_info=[],
                route="plan",
            )
            result = await agent.plan(profile, trip_id=context.trip_id or uuid4())

        self.assertIsNotNone(result.facts)
        assert result.facts is not None
        candidate_ids = {poi.poi_id for poi in result.facts.candidates}
        self.assertNotIn(target_poi["poi_id"], candidate_ids)


class ValidateCandidateEdgeCaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_validate_candidate_rejects_moved_completed_slot_and_overlap(self) -> None:
        now = datetime.now(UTC)
        trip_id = uuid4()
        trip_row = TripStateModel(
            trip_id=trip_id,
            user_id="user-a",
            destination_id="da-lat",
            requested_destination="Đà Lạt",
            title="Dalat Trip",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 2),
            status="planned",
            version=5,
            state_json=_two_day_state(completed_slot_ids=["d1-s1"]),
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=10),
        )
        session = _InMemoryReadSession(trips=[trip_row], now=now)
        destinations = DestinationRegistry()
        registry = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            _FakeWeatherTool(),
            travel=_FakeTravelTool(),  # type: ignore[arg-type]
            session=session,  # type: ignore[arg-type]
        )
        tool = registry.require("validate_itinerary_candidate", _context(trip_id=trip_id))

        # Completed slot d1-s1 moved from day 1 to day 2 -> preserved_completed_slots=False
        moved_completed = {
            "days": [
                {
                    "day_number": 1,
                    "stops": [
                        {
                            "poi_id": "da-lat:poi:002",
                            "start_time": "09:00:00",
                            "end_time": "10:30:00",
                        }
                    ],
                },
                {
                    "day_number": 2,
                    "stops": [
                        {
                            "poi_id": "da-lat:poi:003",
                            "start_time": "09:00:00",
                            "end_time": "10:30:00",
                        }
                    ],
                },
            ]
        }
        moved_result = await tool.ainvoke(moved_completed)
        self.assertFalse(moved_result.preserved_completed_slots)
        self.assertFalse(moved_result.is_valid)
        self.assertEqual(moved_result.status, "invalid")

        # Overlapping stops on day 2 -> validator catches slot_overlap
        overlapping = {
            "days": [
                {
                    "day_number": 1,
                    "stops": [
                        {
                            "poi_id": "da-lat:poi:003",
                            "start_time": "09:00:00",
                            "end_time": "10:30:00",
                        }
                    ],
                },
                {
                    "day_number": 2,
                    "stops": [
                        {
                            "poi_id": "da-lat:poi:002",
                            "start_time": "09:00:00",
                            "end_time": "10:30:00",
                        },
                        {
                            "poi_id": "da-lat:poi:005",
                            "start_time": "10:00:00",
                            "end_time": "11:30:00",
                        },
                    ],
                },
            ]
        }
        overlap_result = await tool.ainvoke(overlapping)
        self.assertTrue(overlap_result.preserved_completed_slots)
        self.assertFalse(overlap_result.is_valid)
        self.assertEqual(overlap_result.status, "invalid")
        self.assertTrue(any(v.rule == "slot_overlap" for v in overlap_result.violations))


class ManualSlotAddRemoveAdjacentLegsAndGuardsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        weather_patch = patch(
            "src.agentic.tools.get_weather_forecast.tool.WeatherForecastTool.__call__",
            new=_FakeWeatherTool.__call__,
        )
        weather_patch.start()
        self.addCleanup(weather_patch.stop)
        self.log: list[str] = []
        self.state = _two_day_state(completed_slot_ids=[])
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
        travel_patch = patch(
            "src.agentic.tools.get_travel_time.tool.TravelTimeTool.__call__",
            new=_FakeTravelTool.__call__,
        )
        travel_patch.start()
        self.addCleanup(travel_patch.stop)

    async def test_add_slot_before_existing_slot_recomputes_next_slot_travel_leg(self) -> None:
        # Insert da-lat:poi:001 at 07:30-08:30 before d1-s1 (da-lat:poi:003 at 09:00-10:30)
        body = trip_dto.AddSlotItineraryRequest(
            kind="add_slot",
            expected_version=5,
            day_number=1,
            poi_id="da-lat:poi:001",
            start_time=time(7, 30),
            end_time=time(8, 30),
        )
        travel_calls: list[TravelTimeRequest] = []

        async def fake_travel(_self: Any, request: TravelTimeRequest) -> TravelTimeOutput:
            travel_calls.append(request)
            return TravelTimeOutput(
                destination_id="da-lat",
                from_poi_id=request.from_poi_id,
                to_poi_id=request.to_poi_id,
                mode="driving",
                minutes=12,
                distance_meters=2500.0,
                source="openrouteservice",
                source_url=None,
                calculated_at=datetime.now(UTC),
            )

        with patch(
            "src.agentic.tools.get_travel_time.tool.TravelTimeTool.__call__",
            new=fake_travel,
        ):
            response = await self.service.patch_itinerary("user-a", self.row.trip_id, body)

        self.assertTrue(response.applied)
        self.assertEqual(response.version, 6)
        day1_slots = response.candidate.days[0].slots
        self.assertEqual([s.poi_id for s in day1_slots], ["da-lat:poi:001", "da-lat:poi:003"])
        self.assertEqual(day1_slots[0].travel_minutes_from_prev, 0)
        self.assertEqual(day1_slots[1].travel_minutes_from_prev, 12)
        self.assertEqual(len(travel_calls), 1)
        self.assertEqual(travel_calls[0].from_poi_id, "da-lat:poi:001")
        self.assertEqual(travel_calls[0].to_poi_id, "da-lat:poi:003")

        # Now remove the first slot (da-lat:poi:001) and verify the remaining slot resets travel to 0
        self.row.version = 6
        self.row.state_json = {
            **self.state,
            "itinerary": {
                **self.state["itinerary"],
                "itinerary": response.candidate.model_dump(mode="json"),
            },
        }
        removed_slot_id = day1_slots[0].slot_id
        rem_body = trip_dto.RemoveSlotItineraryRequest(
            kind="remove_slot",
            expected_version=6,
            slot_id=removed_slot_id,
        )
        rem_resp = await self.service.patch_itinerary("user-a", self.row.trip_id, rem_body)
        self.assertTrue(rem_resp.applied)
        self.assertEqual(len(rem_resp.candidate.days[0].slots), 1)
        self.assertEqual(rem_resp.candidate.days[0].slots[0].slot_id, "d1-s1")
        self.assertEqual(rem_resp.candidate.days[0].slots[0].travel_minutes_from_prev, 0)

    async def test_add_slot_rejects_non_positive_window_missing_day_and_duplicate_slot_id(
        self,
    ) -> None:
        # 1. end_time <= start_time -> invalid_time_window, not applied, not persisted
        bad_window = trip_dto.AddSlotItineraryRequest(
            kind="add_slot",
            expected_version=5,
            day_number=1,
            poi_id="da-lat:poi:001",
            start_time=time(12, 0),
            end_time=time(11, 0),
        )
        invalid_resp = await self.service.patch_itinerary("user-a", self.row.trip_id, bad_window)
        self.assertFalse(invalid_resp.applied)
        self.assertEqual(invalid_resp.version, 5)
        self.assertEqual(invalid_resp.validation.status, "invalid")
        self.assertIn("invalid_time_window", [v.rule for v in invalid_resp.validation.violations])
        self.service.update_trip_state.assert_not_called()

        # 2. day_number not present in itinerary (day 3 on a 2-day trip) -> 404 or 422
        missing_day = trip_dto.AddSlotItineraryRequest(
            kind="add_slot",
            expected_version=5,
            day_number=3,
            poi_id="da-lat:poi:001",
            start_time=time(11, 0),
            end_time=time(12, 30),
        )
        with self.assertRaises(HTTPException) as day_err:
            await self.service.patch_itinerary("user-a", self.row.trip_id, missing_day)
        self.assertIn(day_err.exception.status_code, (404, 422))
        self.service.update_trip_state.assert_not_called()

        # 3. passing an existing slot_id preserves existing slot untouched & assigns unique slot_id
        dup_slot = trip_dto.AddSlotItineraryRequest(
            kind="add_slot",
            expected_version=5,
            slot_id="d1-s1",
            day_number=1,
            poi_id="da-lat:poi:001",
            start_time=time(11, 0),
            end_time=time(12, 30),
        )
        dup_resp = await self.service.patch_itinerary("user-a", self.row.trip_id, dup_slot)
        self.assertTrue(dup_resp.applied)
        day1_ids = [s.slot_id for s in dup_resp.candidate.days[0].slots]
        self.assertEqual(len(day1_ids), 2)
        self.assertEqual(len(set(day1_ids)), 2)
        self.assertEqual(dup_resp.candidate.days[0].slots[0].poi_id, "da-lat:poi:003")


class CompletedSlotsLockingAndConfirmHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.fake_session = FakeSession([])
        app.dependency_overrides[get_db] = lambda: self.fake_session
        self.addCleanup(app.dependency_overrides.pop, get_db, None)
        self.client = TestClient(app, raise_server_exceptions=False)
        self.trip_id = uuid4()

    def test_completed_slot_blocks_replace_poi_and_reschedule_and_locks_idempotently(self) -> None:
        state = _two_day_state(completed_slot_ids=["d1-s1"])
        row = SimpleNamespace(
            trip_id=self.trip_id,
            version=5,
            destination_id="da-lat",
            status="planned",
            state_json=state,
        )

        async def fake_update(user_id: str, trip_id: UUID, **kwargs: Any) -> Any:
            if kwargs["expected_version"] != row.version:
                raise HTTPException(409, "Trip version conflict")
            row.version += 1
            row.state_json = kwargs["state_json"]
            return SimpleNamespace(version=row.version)

        with (
            patch.object(TripService, "get_trip", AsyncMock(return_value=row)),
            patch.object(TripService, "update_trip_state", side_effect=fake_update),
        ):
            for patch_body in (
                {
                    "kind": "replace_poi",
                    "expected_version": 5,
                    "slot_id": "d1-s1",
                    "poi_id": "da-lat:poi:001",
                },
                {
                    "kind": "reschedule",
                    "expected_version": 5,
                    "slot_id": "d1-s1",
                    "start_time": "10:00:00",
                    "end_time": "11:00:00",
                },
            ):
                blocked = self.client.patch(
                    f"/api/trips/{self.trip_id}/itinerary",
                    headers=bearer_headers("user-a"),
                    json=patch_body,
                )
                self.assertEqual(blocked.status_code, 409)
                self.assertEqual(set(blocked.json()), {"path", "timestamp", "detail"})

            # Idempotent lock on already-completed slot does not duplicate d1-s1
            idempotent = self.client.post(
                f"/api/trips/{self.trip_id}/completed-slots",
                headers=bearer_headers("user-a"),
                json={"expected_version": 5, "slot_id": "d1-s1", "completed": True},
            )
            self.assertEqual(idempotent.status_code, 200)
            self.assertEqual(idempotent.json()["completed_slot_ids"], ["d1-s1"])

    def test_completed_slots_returns_404_for_foreign_or_missing_trip(self) -> None:
        with patch.object(
            TripService, "get_trip", AsyncMock(side_effect=HTTPException(404, "Trip not found"))
        ):
            resp = self.client.post(
                f"/api/trips/{self.trip_id}/completed-slots",
                headers=bearer_headers("user-a"),
                json={"expected_version": 1, "slot_id": "d1-s1", "completed": True},
            )
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(set(resp.json()), {"path", "timestamp", "detail"})

    def test_scoped_replan_http_endpoint_saves_draft_then_confirm_transitions_to_confirmed(
        self,
    ) -> None:
        state = _two_day_state(completed_slot_ids=["d1-s1"])
        row = SimpleNamespace(
            trip_id=self.trip_id,
            user_id="user-a",
            destination_id="da-lat",
            requested_destination="Đà Lạt",
            title="Dalat Trip",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 2),
            status="planned",
            version=5,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            expires_at=datetime.now(UTC) + timedelta(days=10),
            state_json=state,
        )

        async def fake_update(user_id: str, trip_id: UUID, **kwargs: Any) -> Any:
            if kwargs["expected_version"] != row.version:
                raise HTTPException(409, "Trip version conflict")
            row.version += 1
            if "status" in kwargs:
                row.status = kwargs["status"]
            row.state_json = kwargs["state_json"]
            return row

        planner = SimpleNamespace(plan=AsyncMock(return_value=_result(self.trip_id)))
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
            patch.object(TripService, "get_trip", AsyncMock(return_value=row)),
            patch.object(TripService, "update_trip_state", side_effect=fake_update),
            patch(f"{PLANNING}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{PLANNING}.create_planner_agent", return_value=planner),
            patch(f"{PLANNING}.create_planning_review_agent", return_value=review),
            patch(f"{PLANNING}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            # Cross-destination must_include rejected with 422 and standard envelope
            bad_replan = self.client.post(
                f"/api/trips/{self.trip_id}/itinerary/replan",
                headers=bearer_headers("user-a"),
                json={
                    "expected_version": 5,
                    "target_days": [2],
                    "must_include_poi_ids": ["nha-trang:poi:001"],
                },
            )
            self.assertEqual(bad_replan.status_code, 422)
            self.assertEqual(set(bad_replan.json()), {"path", "timestamp", "detail"})

            # Valid scoped replan saves as draft
            replan_resp = self.client.post(
                f"/api/trips/{self.trip_id}/itinerary/replan",
                headers=bearer_headers("user-a"),
                json={
                    "expected_version": 5,
                    "preferences": ["indoor"],
                    "target_days": [2],
                    "must_include_poi_ids": ["da-lat:poi:002"],
                },
            )
            self.assertEqual(replan_resp.status_code, 200)
            self.assertEqual(replan_resp.json()["status"], "draft")
            self.assertEqual(replan_resp.json()["version"], 6)
            self.assertEqual(row.state_json["itinerary_confirmation"], "draft")

            # Confirm endpoint transitions draft -> confirmed
            confirm_resp = self.client.post(
                f"/api/trips/{self.trip_id}/itinerary/confirm",
                headers=bearer_headers("user-a"),
                json={"expected_version": 6},
            )
            self.assertEqual(confirm_resp.status_code, 200)
            self.assertEqual(confirm_resp.json()["version"], 7)
            self.assertEqual(row.state_json["itinerary_confirmation"], "confirmed")

    def test_replan_invalid_payload_bounds_return_422(self) -> None:
        default_lock = trip_dto.UpdateCompletedSlotsRequest.model_validate(
            {"expected_version": 5, "slot_id": "d1-s1"}
        )
        self.assertTrue(default_lock.completed)

        for invalid_payload in (
            {"expected_version": 5, "target_days": [1, 1]},
            {"expected_version": 5, "target_days": ["1"]},
            {"expected_version": 5, "target_days": [True]},
            {
                "expected_version": 5,
                "must_include_poi_ids": [f"da-lat:poi:{i:03d}" for i in range(11)],
            },
            {
                "expected_version": 5,
                "must_exclude_poi_ids": [f"da-lat:poi:{i:03d}" for i in range(21)],
            },
        ):
            with self.subTest(payload=invalid_payload), self.assertRaises(ValidationError):
                trip_dto.ReplanItineraryRequest.model_validate(invalid_payload)


class ScopedReplanCompletedSlotConflictTests(unittest.IsolatedAsyncioTestCase):
    async def test_scoped_replan_targeting_day_with_completed_slot_preserves_or_rejects_safely(
        self,
    ) -> None:
        log: list[str] = []
        state = _two_day_state(completed_slot_ids=["d1-s1"])
        trips = FakeTripService(log, state)
        service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]

        # Even when target_days includes day 1 where d1-s1 is completed,
        # completed slot d1-s1 must never be dropped or overwritten.
        model_draft = PlannerDraft(
            days=[
                PlannerDraftDay(
                    day_number=1,
                    stops=[
                        PlannerDraftStop(
                            poi_id="da-lat:poi:001",
                            start_time=time(9, 0),
                            end_time=time(10, 30),
                        )
                    ],
                ),
                PlannerDraftDay(
                    day_number=2,
                    stops=[
                        PlannerDraftStop(
                            poi_id="da-lat:poi:002",
                            start_time=time(9, 0),
                            end_time=time(10, 30),
                        )
                    ],
                ),
            ]
        )
        context = _context(trip_id=trips.row.trip_id)
        runtime = AgentRuntime(
            context=context,
            model=_FakeModel([model_draft]),  # type: ignore[arg-type]
            trace=TraceRecorder(context, AsyncMock()),
            model_provider="fake",
            model_name="fake-planner",
        )
        destinations = DestinationRegistry()
        tools = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            _FakeWeatherTool(),
            travel=_FakeTravelTool(),  # type: ignore[arg-type]
        )
        planner = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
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
            patch(f"{PLANNING}.create_agent_runtime", return_value=runtime),
            patch(f"{PLANNING}.create_planner_agent", return_value=planner),
            patch(f"{PLANNING}.create_planning_review_agent", return_value=review),
            patch(f"{PLANNING}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            try:
                response = await service.replan_itinerary(
                    "user-a",
                    trips.row.trip_id,
                    trip_dto.ReplanItineraryRequest(
                        expected_version=5,
                        preferences=("indoor",),
                        target_days=(1,),
                    ),
                )
                # If allowed, d1-s1 must still be preserved intact on day 1
                day1_slots = response.itinerary.days[0].slots
                self.assertTrue(
                    any(s.slot_id == "d1-s1" and s.poi_id == "da-lat:poi:003" for s in day1_slots)
                )
            except HTTPException as exc:
                self.assertEqual(exc.status_code, 409)
                self.assertEqual(trips.update_calls, [])

    async def test_scoped_replan_skips_preserved_days_for_must_exclude_poi_ids(self) -> None:
        log: list[str] = []
        # Uncompleted slot d1-s1 on day 1 has da-lat:poi:003; we replan only day 2
        # while excluding da-lat:poi:003 on target days.
        state = _two_day_state(completed_slot_ids=[])
        trips = FakeTripService(log, state)
        service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]

        model_draft = PlannerDraft(
            days=[
                PlannerDraftDay(
                    day_number=2,
                    stops=[
                        PlannerDraftStop(
                            poi_id="da-lat:poi:002",
                            start_time=time(9, 0),
                            end_time=time(10, 30),
                        )
                    ],
                )
            ]
        )
        context = _context(trip_id=trips.row.trip_id)
        runtime = AgentRuntime(
            context=context,
            model=_FakeModel([model_draft]),  # type: ignore[arg-type]
            trace=TraceRecorder(context, AsyncMock()),
            model_provider="fake",
            model_name="fake-planner",
        )
        destinations = DestinationRegistry()
        tools = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            _FakeWeatherTool(),
            travel=_FakeTravelTool(),  # type: ignore[arg-type]
        )
        planner = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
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
            patch(f"{PLANNING}.create_agent_runtime", return_value=runtime),
            patch(f"{PLANNING}.create_planner_agent", return_value=planner),
            patch(f"{PLANNING}.create_planning_review_agent", return_value=review),
            patch(f"{PLANNING}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            response = await service.replan_itinerary(
                "user-a",
                trips.row.trip_id,
                trip_dto.ReplanItineraryRequest(
                    expected_version=5,
                    target_days=(2,),
                    must_exclude_poi_ids=("da-lat:poi:003",),
                ),
            )
        self.assertNotIn("must_exclude_present", [v.rule for v in response.validation.violations])
        self.assertEqual(response.itinerary.days[0].slots[0].poi_id, "da-lat:poi:003")
        self.assertEqual(response.itinerary.days[1].slots[0].poi_id, "da-lat:poi:002")

    async def test_start_itinerary_run_loads_and_forwards_user_preferences_to_planner(
        self,
    ) -> None:
        log: list[str] = []
        state = _two_day_state(completed_slot_ids=[])
        trips = FakeTripService(log, state)
        expected_prefs = UserPreferenceSnapshot(
            default_budget_vnd=4_500_000,
            locale="vi",
            profile_preferences={"pace": "relaxed"},
            active_memories=(
                UserPreferenceMemoryItem(
                    memory_id=uuid4(),
                    scope="destination",
                    destination_id="da-lat",
                    kind="food_preference",
                    sensitivity="normal",
                    value={"cuisine": "vegetarian"},
                    source="chat",
                ),
            ),
            visited_poi_ids=("da-lat:poi:001",),
            dietary_tags=("vegetarian",),
        )
        fake_reader = SimpleNamespace(read_user_preferences=AsyncMock(return_value=expected_prefs))
        service = TripPlanningService(
            FakeSession(log),
            trips,
            memory_reader=fake_reader,  # type: ignore[arg-type]
        )
        planner = SimpleNamespace(plan=AsyncMock(return_value=_result(trips.row.trip_id)))
        with (
            patch(f"{PLANNING}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{PLANNING}.create_planner_agent", return_value=planner),
            patch(
                f"{PLANNING}.create_planning_review_agent",
                return_value=SimpleNamespace(coordinate=AsyncMock(side_effect=approved_review)),
            ),
            patch(f"{PLANNING}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            status_resp = await service.start_itinerary_run(
                "user-a",
                trips.row.trip_id,
                CreateItineraryRequest(expected_version=5),
            )
            record = service._run_store.get_owned("user-a", trips.row.trip_id, status_resp.run_id)
            assert record.task is not None
            await record.task
            self.assertEqual(record.status, "completed")

        fake_reader.read_user_preferences.assert_awaited_once()
        planner.plan.assert_awaited_once()
        self.assertEqual(planner.plan.await_args.kwargs.get("user_preferences"), expected_prefs)


if __name__ == "__main__":
    unittest.main()
