"""PS2.1.4 Integration tests for UC-02 Itinerary Planning API against isolated Supabase schema.

Covers:
- AC-1: Local time normalization without +7h timezone shifts.
- AC-2: Allowlisted read tools execution, validator_run trace events in database.
- AC-3: 4-round repair loop and best-effort exhaustion (status="draft" when invalid).
- AC-4: POST /api/trips/{trip_id}/itinerary contract, version increment, optimistic locking (409),
        cross-user isolation (404), GET /api/trips destination filtering & validation,
        and safe TripResponse extraction without state_json or user_id leaks.
- AC-5: Real end-to-end execution with real LLM (when configured) and database persistence.
"""

from datetime import date, time
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import httpx
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from sqlalchemy import select

from src.agentic.model.contract import StructuredRunnable
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.planning.contract import (
    PlannerDraft,
    PlannerDraftDay,
    PlannerDraftStop,
)
from src.app import app
from src.core.setting import AGENT_API_KEY
from src.models.trace_events import TraceEventModel
from src.models.trip_states import TripStateModel
from src.modules.trip.trip_service import TripService
from tests.integration.base import IsolatedSupabaseIntegrationTestCase


def _valid_day(date_val: date) -> list[PlannerDraftStop]:
    return [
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
    ]


def _draft_with_z_times() -> PlannerDraft:
    return PlannerDraft(
        days=[
            PlannerDraftDay(
                day_number=1,
                stops=[
                    PlannerDraftStop.model_validate(
                        {
                            "poi_id": "da-lat:poi:001",
                            "start_time": "08:30:00Z",
                            "end_time": "10:00:00Z",
                        }
                    ),
                    PlannerDraftStop.model_validate(
                        {
                            "poi_id": "da-lat:poi:003",
                            "start_time": "10:30:00Z",
                            "end_time": "12:00:00Z",
                        }
                    ),
                ],
            ),
            PlannerDraftDay(
                day_number=2,
                stops=_valid_day(date(2026, 12, 2)),
            ),
            PlannerDraftDay(
                day_number=3,
                stops=_valid_day(date(2026, 12, 3)),
            ),
        ]
    )


class ScriptedPlannerModel:
    def __init__(self, drafts: list[PlannerDraft | Exception]) -> None:
        self.drafts = list(drafts)
        self.call_count = 0

    def structured(self, schema: type[Any]) -> StructuredRunnable:
        async def invoke(_messages: Any) -> dict[str, Any]:
            if not self.drafts:
                raise RuntimeError("No more scripted drafts")
            item = self.drafts.pop(0)
            self.call_count += 1
            if isinstance(item, Exception):
                raise item
            return {"raw": AIMessage(content=""), "parsed": item, "parsing_error": None}

        return RunnableLambda(invoke)  # type: ignore[return-value]


def _ready_profile(
    destination_id: str = "da-lat",
    start: date = date(2026, 12, 1),
    end: date = date(2026, 12, 3),
) -> dict[str, Any]:
    return {
        "destination_id": destination_id,
        "requested_destination": "Đà Lạt" if destination_id == "da-lat" else "Nha Trang",
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "travelers": {"adults": 2, "children": []},
        "budget_vnd": {"total": 5_000_000},
        "route": "plan",
        "transport": "car",
        "interests": ["nature", "food"],
    }


class ItineraryApiIntegrationTestCase(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.user_a = f"itin-a-{uuid4().hex[:8]}"
        self.user_b = f"itin-b-{uuid4().hex[:8]}"
        await self.create_test_users(self.user_a, self.user_b)

        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        await super().asyncTearDown()

    def bearer(self, user_id: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.create_test_jwt(user_id)}"}

    async def _seed_trip(
        self,
        user_id: str,
        destination_id: str = "da-lat",
        profile: dict[str, Any] | None = None,
        status: str = "draft",
    ) -> TripStateModel:
        assert self.test_sessionmaker is not None
        prof = profile or _ready_profile(destination_id)
        async with self.test_sessionmaker() as session:
            service = TripService(session)
            trip = await service.create_trip(
                user_id,
                destination_id=destination_id,
                status=status,
                title=f"Trip to {destination_id}",
            )
            updated = await service.update_trip_state(
                user_id,
                trip.trip_id,
                expected_version=trip.version,
                state_json={"profile": prof},
                destination_id=destination_id,
                status=status,
            )
            return updated

    # ------------------------------------------------------------------
    # AC-4: Contract, Version Increment, Optimistic Locking, Isolation
    # ------------------------------------------------------------------

    async def test_ac4_create_itinerary_contract_and_persistence(self) -> None:
        trip = await self._seed_trip(self.user_a, "da-lat")
        scripted = ScriptedPlannerModel([_draft_with_z_times()])

        with patch(
            "src.modules.trip.trip_planning_service.create_agent_runtime",
            side_effect=lambda *, context, session, trace_sink: AgentRuntime(
                context=context,
                model=scripted,  # type: ignore[arg-type]
                trace=TraceRecorder(context, trace_sink),
                model_provider="fake",
                model_name="fake-gpt",
            ),
        ):
            resp = await self.client.post(
                f"/api/trips/{trip.trip_id}/itinerary",
                headers=self.bearer(self.user_a),
                json={"expected_version": trip.version},
            )

        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()

        # Exact schema check
        expected_keys = {
            "trip_id",
            "run_id",
            "destination_id",
            "version",
            "status",
            "validation_status",
            "planner_rounds",
            "weather_status",
            "itinerary",
            "validation",
        }
        self.assertEqual(set(data.keys()), expected_keys)
        self.assertEqual(data["trip_id"], str(trip.trip_id))
        self.assertEqual(data["destination_id"], "da-lat")
        self.assertEqual(data["version"], trip.version + 1)
        self.assertEqual(data["status"], "planned")
        self.assertIn(data["validation_status"], ("valid", "warning"))
        self.assertGreaterEqual(data["planner_rounds"], 1)

        # Check PostgreSQL persistence of state_json and status
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            persisted = await session.scalar(
                select(TripStateModel).where(TripStateModel.trip_id == trip.trip_id)
            )
            assert persisted is not None
            self.assertEqual(persisted.version, trip.version + 1)
            self.assertEqual(persisted.status, "planned")
            self.assertIn("itinerary", persisted.state_json)
            self.assertIn("validation", persisted.state_json["itinerary"])

        # Check GET /api/trips/{trip_id} returns enriched fields without exposing state_json or user_id
        get_resp = await self.client.get(
            f"/api/trips/{trip.trip_id}", headers=self.bearer(self.user_a)
        )
        self.assertEqual(get_resp.status_code, 200)
        get_data = get_resp.json()
        self.assertNotIn("state_json", get_data)
        self.assertNotIn("user_id", get_data)
        self.assertIsNotNone(get_data.get("itinerary"))
        self.assertIsNotNone(get_data.get("validation"))
        self.assertEqual(get_data.get("planner_rounds"), data["planner_rounds"])

    async def test_ac4_optimistic_locking_rejects_stale_expected_version(self) -> None:
        trip = await self._seed_trip(self.user_a, "da-lat")

        resp = await self.client.post(
            f"/api/trips/{trip.trip_id}/itinerary",
            headers=self.bearer(self.user_a),
            json={"expected_version": trip.version + 99},
        )
        self.assertEqual(resp.status_code, 409)
        envelope = resp.json()
        self.assertEqual(set(envelope.keys()), {"path", "timestamp", "detail"})
        self.assertEqual(envelope["path"], f"/api/trips/{trip.trip_id}/itinerary")
        self.assertEqual(envelope["detail"], "Trip version conflict")

    async def test_ac4_cross_user_isolation(self) -> None:
        trip = await self._seed_trip(self.user_a, "da-lat")

        # User B attempts to plan User A's trip -> 404
        post_resp = await self.client.post(
            f"/api/trips/{trip.trip_id}/itinerary",
            headers=self.bearer(self.user_b),
            json={"expected_version": trip.version},
        )
        self.assertEqual(post_resp.status_code, 404)
        self.assertEqual(set(post_resp.json().keys()), {"path", "timestamp", "detail"})

        # User B attempts to read User A's trip -> 404
        get_resp = await self.client.get(
            f"/api/trips/{trip.trip_id}", headers=self.bearer(self.user_b)
        )
        self.assertEqual(get_resp.status_code, 404)

    async def test_ac4_list_trips_destination_filter_and_validation(self) -> None:
        trip_dalat = await self._seed_trip(self.user_a, "da-lat")
        trip_nhatrang = await self._seed_trip(self.user_a, "nha-trang")

        # 1. List all for user_a
        resp_all = await self.client.get("/api/trips", headers=self.bearer(self.user_a))
        self.assertEqual(resp_all.status_code, 200)
        items_all = resp_all.json()["items"]
        ids_all = {item["trip_id"] for item in items_all}
        self.assertIn(str(trip_dalat.trip_id), ids_all)
        self.assertIn(str(trip_nhatrang.trip_id), ids_all)

        # 2. Filter by da-lat
        resp_dalat = await self.client.get(
            "/api/trips?destination_id=da-lat", headers=self.bearer(self.user_a)
        )
        self.assertEqual(resp_dalat.status_code, 200)
        items_dalat = resp_dalat.json()["items"]
        self.assertTrue(all(item["destination_id"] == "da-lat" for item in items_dalat))
        self.assertIn(str(trip_dalat.trip_id), {item["trip_id"] for item in items_dalat})
        self.assertNotIn(str(trip_nhatrang.trip_id), {item["trip_id"] for item in items_dalat})

        # 3. Filter by unsupported destination -> 422
        resp_invalid = await self.client.get(
            "/api/trips?destination_id=paris", headers=self.bearer(self.user_a)
        )
        self.assertEqual(resp_invalid.status_code, 422)
        self.assertEqual(set(resp_invalid.json().keys()), {"path", "timestamp", "detail"})

    # ------------------------------------------------------------------
    # AC-1: Local Time Normalization (Preserving Wall-Clock Time)
    # ------------------------------------------------------------------

    async def test_ac1_rfc3339_z_times_are_preserved_as_local_wall_clock(self) -> None:
        trip = await self._seed_trip(self.user_a, "da-lat")
        scripted = ScriptedPlannerModel([_draft_with_z_times()])

        with patch(
            "src.modules.trip.trip_planning_service.create_agent_runtime",
            side_effect=lambda *, context, session, trace_sink: AgentRuntime(
                context=context,
                model=scripted,  # type: ignore[arg-type]
                trace=TraceRecorder(context, trace_sink),
                model_provider="fake",
                model_name="fake-gpt",
            ),
        ):
            resp = await self.client.post(
                f"/api/trips/{trip.trip_id}/itinerary",
                headers=self.bearer(self.user_a),
                json={"expected_version": trip.version},
            )

        self.assertEqual(resp.status_code, 200)
        first_day_slots = resp.json()["itinerary"]["days"][0]["slots"]
        # In draft, stop 1 was "08:30:00Z" and stop 2 was "10:30:00Z"
        # They MUST stay "08:30:00" and "10:30:00", NOT shifted to "15:30:00" and "17:30:00"
        self.assertEqual(first_day_slots[0]["start_time"], "08:30:00")
        self.assertEqual(first_day_slots[0]["end_time"], "10:00:00")
        self.assertEqual(first_day_slots[1]["start_time"], "10:30:00")
        self.assertEqual(first_day_slots[1]["end_time"], "12:00:00")

    # ------------------------------------------------------------------
    # AC-2: Trace Persistence with validator_run & Skill Tools
    # ------------------------------------------------------------------

    async def test_ac2_database_persists_validator_run_and_tool_trace_events(self) -> None:
        trip = await self._seed_trip(self.user_a, "da-lat")
        scripted = ScriptedPlannerModel([_draft_with_z_times()])

        with patch(
            "src.modules.trip.trip_planning_service.create_agent_runtime",
            side_effect=lambda *, context, session, trace_sink: AgentRuntime(
                context=context,
                model=scripted,  # type: ignore[arg-type]
                trace=TraceRecorder(context, trace_sink),
                model_provider="fake",
                model_name="fake-gpt",
            ),
        ):
            resp = await self.client.post(
                f"/api/trips/{trip.trip_id}/itinerary",
                headers=self.bearer(self.user_a),
                json={"expected_version": trip.version},
            )

        self.assertEqual(resp.status_code, 200)

        # Inspect trace_events table in PostgreSQL
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            events = (
                await session.scalars(
                    select(TraceEventModel)
                    .where(TraceEventModel.trip_id == trip.trip_id)
                    .order_by(TraceEventModel.created_at)
                )
            ).all()

        event_types = {e.event_type for e in events}
        self.assertIn("skill_call", event_types)
        self.assertIn("validator_run", event_types)
        self.assertIn("workflow_step", event_types)

        # Inspect validator_run event metadata
        validator_event = next(e for e in events if e.event_type == "validator_run")
        self.assertEqual(validator_event.destination_id, "da-lat")
        self.assertIn("decision", validator_event.payload)

    # ------------------------------------------------------------------
    # AC-3: Best-Effort Exhaustion Persists status="draft" when Invalid
    # ------------------------------------------------------------------

    async def test_ac3_four_rounds_exhaustion_marks_draft_status(self) -> None:
        trip = await self._seed_trip(self.user_a, "da-lat")

        # 4 rounds of completely invalid drafts (outside allowed hours 08:00-21:00)
        invalid_stop = PlannerDraftStop(
            poi_id="da-lat:poi:001",
            start_time=time(3, 0),
            end_time=time(4, 0),
        )
        invalid_draft = PlannerDraft(
            days=[
                PlannerDraftDay(day_number=1, stops=[invalid_stop]),
                PlannerDraftDay(day_number=2, stops=[invalid_stop]),
                PlannerDraftDay(day_number=3, stops=[invalid_stop]),
            ]
        )
        scripted = ScriptedPlannerModel([invalid_draft] * 4)

        with patch(
            "src.modules.trip.trip_planning_service.create_agent_runtime",
            side_effect=lambda *, context, session, trace_sink: AgentRuntime(
                context=context,
                model=scripted,  # type: ignore[arg-type]
                trace=TraceRecorder(context, trace_sink),
                model_provider="fake",
                model_name="fake-gpt",
            ),
        ):
            resp = await self.client.post(
                f"/api/trips/{trip.trip_id}/itinerary",
                headers=self.bearer(self.user_a),
                json={"expected_version": trip.version},
            )

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "draft")
        self.assertEqual(data["validation_status"], "invalid")
        self.assertFalse(data["validation"]["is_valid"])
        self.assertEqual(data["planner_rounds"], 4)

        # Database record must be status="draft", not "planned"
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            persisted = await session.scalar(
                select(TripStateModel).where(TripStateModel.trip_id == trip.trip_id)
            )
            assert persisted is not None
            self.assertEqual(persisted.status, "draft")

    # ------------------------------------------------------------------
    # AC-5: Real End-to-End Planning with Live Model & Postgres (Without Mocking)
    # ------------------------------------------------------------------

    async def test_ac5_real_e2e_itinerary_planning_without_mocks(self) -> None:
        if not AGENT_API_KEY:
            self.skipTest("AGENT_API_KEY is not configured; skipping live end-to-end model test")

        trip = await self._seed_trip(self.user_a, "da-lat")

        # Real request against live FastAPI endpoint with real OpenRouter model & real DB
        resp = await self.client.post(
            f"/api/trips/{trip.trip_id}/itinerary",
            headers=self.bearer(self.user_a),
            json={"expected_version": trip.version},
            timeout=45.0,
        )

        self.assertEqual(resp.status_code, 200, f"Live planning failed: {resp.text}")
        data = resp.json()

        self.assertEqual(data["trip_id"], str(trip.trip_id))
        self.assertEqual(data["destination_id"], "da-lat")
        self.assertIn(data["status"], ("planned", "draft"))
        self.assertGreaterEqual(data["planner_rounds"], 1)
        self.assertGreaterEqual(len(data["itinerary"]["days"]), 1)

        # Verify real database persistence
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            persisted = await session.scalar(
                select(TripStateModel).where(TripStateModel.trip_id == trip.trip_id)
            )
            assert persisted is not None
            self.assertEqual(persisted.version, trip.version + 1)
            self.assertIn("itinerary", persisted.state_json)
