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

import asyncio
import json
import socket
import time as time_module
from datetime import date, time, timedelta
from types import SimpleNamespace
from typing import Any, Literal
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from sqlalchemy import select

from src.agentic.model.contract import StructuredRunnable
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.planning.contract import (
    PlannerDraft,
    PlannerDraftDay,
    PlannerDraftStop,
)
from src.agentic.workflows.planning.graph import get_planner_resources
from src.app import app
from src.core.setting import AGENT_API_KEY
from src.models.trace_events import TraceEventModel
from src.models.trip_states import TripStateModel
from src.modules.trip.trip_service import TripService
from src.shared.review_dto import REVIEWER_NAMES, ReviewReportResponse
from tests.integration.base import IsolatedSupabaseIntegrationTestCase
from tests.test_review_fact_guards import report

TripLifecycleStatus = Literal["draft", "planned", "in_progress", "completed", "cancelled"]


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
            if issubclass(schema, ReviewReportResponse):
                reviewer = next(
                    name
                    for name in REVIEWER_NAMES
                    if f"Your role is {name}" in _messages[0].content
                )
                facts = json.loads(_messages[1].content)["verified_facts"]
                requirements = [
                    SimpleNamespace(**item) for item in facts.get("required_fact_findings", [])
                ]
                travel = facts.get("required_travel_findings", {})
                requirements.extend(
                    SimpleNamespace(slot_ref=ref, rule=travel["rule"], high=False)
                    for ref in travel.get("slot_refs", [])
                )
                return {
                    "raw": AIMessage(content=""),
                    "parsed": report(reviewer, requirements),
                    "parsing_error": None,
                }
            if schema is not PlannerDraft:
                raise AssertionError(f"Unexpected structured schema: {schema}")
            if not self.drafts:
                raise RuntimeError("No more scripted drafts")
            # Reviewer feedback can request the final draft again after validator repair.
            item = self.drafts.pop(0) if len(self.drafts) > 1 else self.drafts[0]
            self.call_count += 1
            if isinstance(item, Exception):
                raise item
            return {"raw": AIMessage(content=""), "parsed": item, "parsing_error": None}

        return RunnableLambda(invoke)  # type: ignore[return-value]


class ScriptedPlannerModelTests(IsolatedAsyncioTestCase):
    async def test_review_uses_requested_schema_without_consuming_planner_drafts(self):
        from langchain_core.messages import HumanMessage, SystemMessage

        draft = _draft_with_z_times()
        model = ScriptedPlannerModel([draft])
        messages = [
            SystemMessage(content="Your role is local_expert"),
            HumanMessage(content='{"verified_facts": {}}'),
        ]
        result = await model.structured(ReviewReportResponse).ainvoke(messages)
        self.assertIsInstance(result["parsed"], ReviewReportResponse)
        self.assertEqual(model.drafts, [draft])
        self.assertEqual(model.call_count, 0)
        for _ in range(2):
            result = await model.structured(PlannerDraft).ainvoke(messages)
            self.assertEqual(result["parsed"], draft)
        self.assertEqual(model.call_count, 2)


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
        status: TripLifecycleStatus = "draft",
    ) -> TripStateModel:
        assert self.test_sessionmaker is not None
        prof = dict(profile or _ready_profile(destination_id))
        prof.setdefault("lodging", {"mode": "none"})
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

    async def test_itinerary_edits_preserve_confirmed_state_on_rejection(self) -> None:
        from tests.test_itinerary_edit_api import saved_state

        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            trip = await TripService(session).create_trip(
                self.user_a, destination_id="da-lat", status="planned", state_json=saved_state()
            )
            trip_id, version = trip.trip_id, trip.version
        path = f"/api/trips/{trip_id}/itinerary"
        body = {
            "kind": "note",
            "expected_version": version,
            "slot_id": "d1-s1",
            "note": "Bring water",
        }
        response = await self.client.patch(path, headers=self.bearer(self.user_a), json=body)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["applied"])
        self.assertEqual(response.json()["version"], version + 1)
        stale = await self.client.patch(path, headers=self.bearer(self.user_a), json=body)
        self.assertEqual(stale.status_code, 409)
        foreign = await self.client.patch(path, headers=self.bearer(self.user_b), json=body)
        self.assertEqual(foreign.status_code, 404)
        with patch("src.modules.trip.trip_service.is_within_forecast_window", return_value=False):
            invalid = await self.client.patch(
                path,
                headers=self.bearer(self.user_a),
                json={
                    "kind": "reschedule",
                    "expected_version": version + 1,
                    "slot_id": "d1-s1",
                    "start_time": "18:00",
                    "end_time": "19:00",
                },
            )
        self.assertEqual(invalid.status_code, 200, invalid.text)
        self.assertFalse(invalid.json()["applied"])
        self.assertEqual(invalid.json()["validation"]["status"], "invalid")
        async with self.test_sessionmaker() as session:
            saved = await TripService(session).get_trip(self.user_a, trip_id)
            self.assertEqual(saved.version, version + 1)
            self.assertEqual(saved.status, "planned")
            self.assertEqual(saved.state_json["itinerary_confirmation"], "confirmed")
            slot = saved.state_json["itinerary"]["itinerary"]["days"][0]["slots"][0]
            self.assertEqual(slot["start_time"], "09:00:00")
            self.assertEqual(slot["note"], "Bring water")

    async def test_title_and_completed_slots_enforce_owner_and_version_over_http(self) -> None:
        from tests.test_itinerary_edit_api import saved_state

        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            trip = await TripService(session).create_trip(
                self.user_a, destination_id="da-lat", status="planned", state_json=saved_state()
            )
        root = f"/api/trips/{trip.trip_id}"
        version = trip.version
        for method, suffix, payload in (
            ("PATCH", "", {"title": "Updated trip"}),
            ("POST", "/completed-slots", {"slot_id": "d1-s1", "completed": True}),
        ):
            body = {**payload, "expected_version": version}
            for headers, status in (({}, 401), (self.bearer(self.user_b), 404)):
                denied = await self.client.request(
                    method, root + suffix, headers=headers, json=body
                )
                self.assertEqual(denied.status_code, status)
                self.assertEqual(set(denied.json()), {"path", "timestamp", "detail"})
            changed = await self.client.request(
                method, root + suffix, headers=self.bearer(self.user_a), json=body
            )
            self.assertEqual(changed.status_code, 200)
            self.assertEqual(changed.json()["version"], version + 1)
            stale = await self.client.request(
                method, root + suffix, headers=self.bearer(self.user_a), json=body
            )
            self.assertEqual(stale.status_code, 409)
            version += 1
        async with self.test_sessionmaker() as session:
            persisted = await TripService(session).get_trip(self.user_a, trip.trip_id)
            self.assertEqual(persisted.title, "Updated trip")
            self.assertEqual(persisted.version, version)
            self.assertEqual(persisted.state_json["completed_slot_ids"], ["d1-s1"])
            self.assertEqual(persisted.state_json["itinerary"], trip.state_json["itinerary"])

    async def test_replan_sync_async_and_cancel_use_real_graph_and_postgres(self) -> None:
        from src.modules.trip.trip_planning_service import ItineraryRunStore
        from tests.integration.test_rc_linked_api import (
            ControlledPlanningModel,
            unavailable_provider,
        )

        day = date.today() + timedelta(days=2)
        trip = await self._seed_trip(self.user_a, profile=_ready_profile("da-lat", day, day))
        other = await self._seed_trip(
            self.user_a, "nha-trang", profile=_ready_profile("nha-trang", day, day)
        )
        root = f"/api/trips/{trip.trip_id}/itinerary"
        headers = self.bearer(self.user_a)
        model = ControlledPlanningModel("da-lat")
        store = ItineraryRunStore()
        module = "src.modules.trip.trip_planning_service"
        self.enterContext(patch(f"{module}._DEFAULT_RUN_STORE", store))
        self.enterContext(patch(f"{module}.get_sessionmaker", return_value=self.test_sessionmaker))
        self.enterContext(patch(f"{module}.create_agent_runtime", side_effect=model.runtime))
        self.enterContext(patch.object(ProviderHttpClient, "request", unavailable_provider))
        get_planner_resources.cache_clear()

        async def cleanup_runs():
            tasks = [r.task for r in store._runs.values() if r.task and not r.task.done()]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

        self.addAsyncCleanup(cleanup_runs)

        async def persisted():
            assert self.test_sessionmaker is not None
            async with self.test_sessionmaker() as session:
                row = await TripService(session).get_trip(self.user_a, trip.trip_id)
                return row.version, row.state_json

        created = await self.client.post(
            root, headers=headers, json={"expected_version": trip.version}
        )
        self.assertEqual(created.status_code, 200)
        version = created.json()["version"]
        for suffix in ("/replan", "/replan/runs"):
            body = {"expected_version": version, "preferences": ["indoor"]}
            for denied_headers, status in (({}, 401), (self.bearer(self.user_b), 404)):
                denied = await self.client.post(root + suffix, headers=denied_headers, json=body)
                self.assertEqual(denied.status_code, status)
                self.assertEqual(set(denied.json()), {"path", "timestamp", "detail"})
            stale = await self.client.post(
                root + suffix, headers=headers, json={**body, "expected_version": version - 1}
            )
            self.assertEqual(stale.status_code, 409)
            self.assertEqual((await persisted())[0], version)
            started = await self.client.post(root + suffix, headers=headers, json=body)
            self.assertEqual(started.status_code, 202 if suffix.endswith("/runs") else 200)
            result = started.json()
            if suffix.endswith("/runs"):
                async with asyncio.timeout(45):
                    while result["status"] == "running":
                        await asyncio.sleep(0.1)
                        polled = await self.client.get(
                            root + "/runs/" + result["run_id"], headers=headers
                        )
                        self.assertEqual(polled.status_code, 200)
                        result = polled.json()
                self.assertEqual(result["status"], "completed")
                result = result["result"]
            self.assertEqual(result["destination_id"], "da-lat")
            self.assertTrue(result["review_complete"])
            self.assertEqual(result["version"], version + 1)
            version += 1
            self.assertEqual((await persisted())[0], version)

        entered = asyncio.Event()
        never_release = asyncio.Event()
        structured = model.structured

        def waiting_model(schema):
            async def wait(_messages):
                entered.set()
                await never_release.wait()
                raise AssertionError("Cancelled planner must not finish")

            return RunnableLambda(wait) if schema is PlannerDraft else structured(schema)

        self.enterContext(patch.object(model, "structured", waiting_model))
        for suffix in ("/runs", "/replan/runs"):
            before = await persisted()
            entered.clear()
            body = {"expected_version": version}
            if suffix == "/replan/runs":
                body["preferences"] = ["indoor"]
            started = await self.client.post(root + suffix, headers=headers, json=body)
            self.assertEqual(started.status_code, 202)
            await asyncio.wait_for(entered.wait(), 20)
            run_id = started.json()["run_id"]
            path = root + "/runs/" + run_id
            for denied_headers, status in (({}, 401), (self.bearer(self.user_b), 404)):
                denied = await self.client.post(path + "/cancel", headers=denied_headers)
                self.assertEqual(denied.status_code, status)
            foreign_path = f"/api/trips/{other.trip_id}/itinerary/runs/{run_id}/cancel"
            self.assertEqual(
                (await self.client.post(foreign_path, headers=headers)).status_code, 404
            )
            cancelled = await self.client.post(path + "/cancel", headers=headers)
            self.assertEqual(cancelled.status_code, 200)
            self.assertEqual(cancelled.json()["status"], "cancelled")
            self.assertIsNone(cancelled.json()["result"])
            record = store.get_owned(self.user_a, trip.trip_id, UUID(run_id))
            assert record.task is not None
            await record.task
            self.assertEqual(await persisted(), before)

    # ------------------------------------------------------------------
    # AC-4: Contract, Version Increment, Optimistic Locking, Isolation
    # ------------------------------------------------------------------

    async def test_ac4_create_itinerary_contract_and_persistence(self) -> None:
        trip = await self._seed_trip(self.user_a, "da-lat")
        scripted = ScriptedPlannerModel([_draft_with_z_times()])

        with patch(
            "src.modules.trip.trip_planning_service.create_agent_runtime",
            side_effect=lambda *, context, session, trace_sink, purpose="default": AgentRuntime(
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
            "daily_weather",
            "itinerary",
            "validation",
            "review_round",
            "review_complete",
            "requires_user_attention",
            "has_high_findings",
            "memory_context",
        }
        self.assertEqual(set(data.keys()), expected_keys)
        self.assertEqual(data["trip_id"], str(trip.trip_id))
        self.assertEqual(data["destination_id"], "da-lat")
        self.assertEqual(data["version"], trip.version + 1)
        self.assertEqual(data["status"], "draft")
        self.assertIn(data["validation_status"], ("valid", "warning"))
        self.assertGreaterEqual(data["planner_rounds"], 1)
        self.assertTrue(data["review_complete"])
        self.assertIn(data["review_round"], (1, 2))

        # Check PostgreSQL persistence of state_json and status
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            persisted = await session.scalar(
                select(TripStateModel).where(TripStateModel.trip_id == trip.trip_id)
            )
            assert persisted is not None
            self.assertEqual(persisted.version, trip.version + 1)
            self.assertEqual(persisted.status, "draft")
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
            side_effect=lambda *, context, session, trace_sink, purpose="default": AgentRuntime(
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
            side_effect=lambda *, context, session, trace_sink, purpose="default": AgentRuntime(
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
            side_effect=lambda *, context, session, trace_sink, purpose="default": AgentRuntime(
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
    # AC-5: End-to-End Planning with Scripted LLM & Postgres Persistence
    # ------------------------------------------------------------------

    async def test_ac5_e2e_itinerary_planning_with_scripted_llm(self) -> None:
        """Verify real FastAPI app, workflow, tools, and postgres persistence with scripted LLM."""
        trip = await self._seed_trip(self.user_a, "da-lat")
        scripted = ScriptedPlannerModel([_draft_with_z_times()])

        with patch(
            "src.modules.trip.trip_planning_service.create_agent_runtime",
            side_effect=lambda *, context, session, trace_sink, purpose="default": AgentRuntime(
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

        self.assertEqual(resp.status_code, 200, f"Scripted planning failed: {resp.text}")
        data = resp.json()

        self.assertEqual(data["trip_id"], str(trip.trip_id))
        self.assertEqual(data["destination_id"], "da-lat")
        self.assertEqual(data["status"], "draft")
        self.assertTrue(data["validation"]["is_valid"])
        self.assertIn(data["validation_status"], ("valid", "warning"))
        self.assertGreaterEqual(data["planner_rounds"], 1)
        self.assertLessEqual(data["planner_rounds"], 4)
        self.assertEqual(len(data["itinerary"]["days"]), 3)

        # Verify real database persistence
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            persisted = await session.scalar(
                select(TripStateModel).where(TripStateModel.trip_id == trip.trip_id)
            )
            assert persisted is not None
            self.assertEqual(persisted.version, trip.version + 1)
            self.assertEqual(persisted.status, "draft")
            self.assertIn("itinerary", persisted.state_json)

        confirmed = await self.client.post(
            f"/api/trips/{trip.trip_id}/itinerary/confirm",
            headers=self.bearer(self.user_a),
            json={"expected_version": data["version"], "acknowledge_high_findings": True},
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.text)
        self.assertEqual(confirmed.json()["status"], "planned")
        self.assertEqual(confirmed.json()["version"], data["version"] + 1)
        async with self.test_sessionmaker() as session:
            persisted = await session.scalar(
                select(TripStateModel).where(TripStateModel.trip_id == trip.trip_id)
            )
            self.assertIsNotNone(persisted)
            self.assertEqual(persisted.status, "planned")

    async def test_ac5_real_e2e_itinerary_planning_without_mocks(self) -> None:
        """Optional live test: real request against live OpenRouter model & real DB (opt-in)."""
        import os

        if not os.getenv("RUN_LIVE_LLM_TESTS") or not AGENT_API_KEY:
            self.skipTest(
                "Live LLM test skipped (set RUN_LIVE_LLM_TESTS=1 with AGENT_API_KEY to run)"
            )

        trip = await self._seed_trip(self.user_a, "da-lat")

        resp = await self.client.post(
            f"/api/trips/{trip.trip_id}/itinerary",
            headers=self.bearer(self.user_a),
            json={"expected_version": trip.version},
            timeout=90.0,
        )

        self.assertEqual(resp.status_code, 200, f"Live planning failed: {resp.text}")
        data = resp.json()

        self.assertEqual(data["trip_id"], str(trip.trip_id))
        self.assertEqual(data["destination_id"], "da-lat")
        self.assertEqual(data["status"], "draft")
        self.assertTrue(data["validation"]["is_valid"])
        self.assertIn(data["validation_status"], ("valid", "warning"))
        self.assertGreaterEqual(data["planner_rounds"], 1)
        self.assertLessEqual(data["planner_rounds"], 4)
        self.assertGreaterEqual(len(data["itinerary"]["days"]), 1)

        # Verify real database persistence
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            persisted = await session.scalar(
                select(TripStateModel).where(TripStateModel.trip_id == trip.trip_id)
            )
            assert persisted is not None
            self.assertEqual(persisted.version, trip.version + 1)
            self.assertEqual(persisted.status, "draft")
            self.assertIn("itinerary", persisted.state_json)

    # ------------------------------------------------------------------
    # AC-6: Deterministic Multi-Scenario Integration Scenarios Over Real DB
    # ------------------------------------------------------------------

    async def test_ac6_scenario_a_5_day_da_lat_trip(self) -> None:
        """Scenario A: 5-Day Da Lat trip repairing from afternoon closing-hour draft."""
        prof_a = {
            "destination_id": "da-lat",
            "requested_destination": "Đà Lạt",
            "start_date": "2027-01-19",
            "end_date": "2027-01-23",
            "travelers": {"adults": 2, "children": []},
            "budget_vnd": {"total": 10_000_000},
            "route": "plan",
            "transport": "car",
            "interests": ["nature", "history", "food"],
        }
        trip = await self._seed_trip(self.user_a, "da-lat", profile=prof_a)

        valid_stops = [
            PlannerDraftStop(poi_id="da-lat:poi:003", start_time=time(8, 30), end_time=time(10, 0)),
            PlannerDraftStop(
                poi_id="da-lat:poi:001", start_time=time(10, 30), end_time=time(12, 0)
            ),
        ]
        # Round 1 draft: Day 1 has stop ending at 17:30 (da-lat:poi:001 closes at 17:00 -> outside_opening_hours)
        draft_r1 = PlannerDraft(
            days=[
                PlannerDraftDay(
                    day_number=1,
                    stops=[
                        PlannerDraftStop(
                            poi_id="da-lat:poi:003", start_time=time(8, 30), end_time=time(10, 0)
                        ),
                        PlannerDraftStop(
                            poi_id="da-lat:poi:001", start_time=time(15, 30), end_time=time(17, 30)
                        ),
                    ],
                ),
                PlannerDraftDay(day_number=2, stops=valid_stops),
                PlannerDraftDay(day_number=3, stops=valid_stops),
                PlannerDraftDay(day_number=4, stops=valid_stops),
                PlannerDraftDay(day_number=5, stops=valid_stops),
            ]
        )
        # Round 2 draft: Day 1 repaired so stop 2 concludes by 16:30
        draft_r2 = PlannerDraft(
            days=[
                PlannerDraftDay(
                    day_number=1,
                    stops=[
                        PlannerDraftStop(
                            poi_id="da-lat:poi:003", start_time=time(8, 30), end_time=time(10, 0)
                        ),
                        PlannerDraftStop(
                            poi_id="da-lat:poi:001", start_time=time(15, 0), end_time=time(16, 30)
                        ),
                    ],
                ),
                PlannerDraftDay(day_number=2, stops=valid_stops),
                PlannerDraftDay(day_number=3, stops=valid_stops),
                PlannerDraftDay(day_number=4, stops=valid_stops),
                PlannerDraftDay(day_number=5, stops=valid_stops),
            ]
        )
        scripted = ScriptedPlannerModel([draft_r1, draft_r2])

        start_time = time_module.monotonic()
        with patch(
            "src.modules.trip.trip_planning_service.create_agent_runtime",
            side_effect=lambda *, context, session, trace_sink, purpose="default": AgentRuntime(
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
        elapsed = time_module.monotonic() - start_time

        self.assertEqual(resp.status_code, 200, f"Scenario A planning failed: {resp.text}")
        data = resp.json()

        self.assertEqual(data["trip_id"], str(trip.trip_id))
        self.assertEqual(data["destination_id"], "da-lat")
        self.assertEqual(data["status"], "draft", f"Scenario A expected draft, got: {data}")
        self.assertTrue(data["validation"]["is_valid"])
        self.assertIn(data["validation_status"], ("valid", "warning"))
        self.assertGreaterEqual(data["planner_rounds"], 1)
        self.assertLessEqual(data["planner_rounds"], 4)
        self.assertGreaterEqual(scripted.call_count, 2)
        self.assertEqual(len(data["itinerary"]["days"]), 5)

        for day in data["itinerary"]["days"]:
            self.assertGreaterEqual(len(day["slots"]), 1)
            for slot in day["slots"]:
                self.assertTrue(slot["slot_id"])
                self.assertTrue(slot["start_time"] < slot["end_time"])
                self.assertTrue(slot["poi_id"].startswith("da-lat:poi:"))
                self.assertEqual(slot["destination_id"], "da-lat")

        print(
            f"\n[AC-6 Scenario A] status={data['status']} validation={data['validation_status']} "
            f"rounds={data['planner_rounds']} elapsed={elapsed:.2f}s days={len(data['itinerary']['days'])}"
        )

    async def test_ac6_scenario_b_near_term_da_lat_trip_with_weather(self) -> None:
        """Scenario B: Near-term Da Lat trip repairing from rain-risk conflict with weather forecast."""
        get_planner_resources.cache_clear()
        weather_dates: set[str] = set()
        today = date.today()
        start = today + timedelta(days=1)
        end = today + timedelta(days=3)
        prof_b = {
            "destination_id": "da-lat",
            "requested_destination": "Đà Lạt",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "travelers": {"adults": 2, "children": []},
            "budget_vnd": {"total": 6_000_000},
            "route": "plan",
            "transport": "car",
            "interests": ["nature", "food"],
        }
        trip = await self._seed_trip(self.user_a, "da-lat", profile=prof_b)

        # Mock Open-Meteo external response: heavy rain (15mm over hours 9..12) on day 1
        async def mock_http_request(
            _self: Any, method: str, url: str, *, source: str, **kwargs: Any
        ) -> dict[str, Any]:
            params = kwargs.get("params", {})
            req_date_str = params.get("start_date") or start.isoformat()
            if source == "open-meteo":
                weather_dates.add(req_date_str)
            is_rainy = req_date_str == start.isoformat()
            return {
                "timezone": "Asia/Ho_Chi_Minh",
                "hourly_units": {
                    "temperature_2m": "°C",
                    "precipitation": "mm",
                    "weather_code": "wmo code",
                },
                "hourly": {
                    "time": [f"{req_date_str}T{hour:02}:00" for hour in range(24)],
                    "temperature_2m": [22.0] * 24,
                    "precipitation": [
                        5.0 if (is_rainy and 8 <= h <= 12) else 0.0 for h in range(24)
                    ],
                    "weather_code": [65 if (is_rainy and 8 <= h <= 12) else 1 for h in range(24)],
                },
            }

        valid_stops = [
            PlannerDraftStop(poi_id="da-lat:poi:003", start_time=time(8, 30), end_time=time(10, 0)),
            PlannerDraftStop(
                poi_id="da-lat:poi:001", start_time=time(10, 30), end_time=time(12, 0)
            ),
        ]
        # Round 1 draft: Day 1 has 3.5h outdoor stop at da-lat:poi:001 during heavy rain -> weather_hazard_rain error
        draft_r1 = PlannerDraft(
            days=[
                PlannerDraftDay(
                    day_number=1,
                    stops=[
                        PlannerDraftStop(
                            poi_id="da-lat:poi:001", start_time=time(8, 30), end_time=time(12, 0)
                        ),
                    ],
                ),
                PlannerDraftDay(day_number=2, stops=valid_stops),
                PlannerDraftDay(day_number=3, stops=valid_stops),
            ]
        )
        # Round 2 draft: Day 1 repaired to indoor palace da-lat:poi:003 (is_outdoor: False)
        draft_r2 = PlannerDraft(
            days=[
                PlannerDraftDay(
                    day_number=1,
                    stops=[
                        PlannerDraftStop(
                            poi_id="da-lat:poi:003", start_time=time(8, 30), end_time=time(10, 30)
                        ),
                    ],
                ),
                PlannerDraftDay(day_number=2, stops=valid_stops),
                PlannerDraftDay(day_number=3, stops=valid_stops),
            ]
        )
        scripted = ScriptedPlannerModel([draft_r1, draft_r2])

        start_time = time_module.monotonic()
        with (
            patch.object(ProviderHttpClient, "request", new=mock_http_request),
            patch(
                "src.modules.trip.trip_planning_service.create_agent_runtime",
                side_effect=lambda *, context, session, trace_sink, purpose="default": AgentRuntime(
                    context=context,
                    model=scripted,  # type: ignore[arg-type]
                    trace=TraceRecorder(context, trace_sink),
                    model_provider="fake",
                    model_name="fake-gpt",
                ),
            ),
        ):
            resp = await self.client.post(
                f"/api/trips/{trip.trip_id}/itinerary",
                headers=self.bearer(self.user_a),
                json={"expected_version": trip.version},
            )
        elapsed = time_module.monotonic() - start_time

        self.assertEqual(resp.status_code, 200, f"Scenario B planning failed: {resp.text}")
        data = resp.json()

        self.assertEqual(data["trip_id"], str(trip.trip_id))
        self.assertEqual(data["destination_id"], "da-lat")
        self.assertEqual(data["status"], "draft", f"Scenario B expected draft, got: {data}")
        self.assertTrue(data["validation"]["is_valid"])
        self.assertIn(data["validation_status"], ("valid", "warning"))
        self.assertGreaterEqual(data["planner_rounds"], 1)
        self.assertLessEqual(data["planner_rounds"], 4)
        self.assertGreaterEqual(scripted.call_count, 2)
        self.assertEqual(len(data["itinerary"]["days"]), 3)

        # Weather forecast check for near-term dates
        weather_status = data.get("weather_status", {})
        self.assertIn(start.isoformat(), weather_dates)
        self.assertEqual(weather_status.get(start.isoformat()), "available")
        has_available = any(st == "available" for st in weather_status.values())
        self.assertTrue(
            has_available,
            f"Near-term trip must observe weather_status=='available', got: {weather_status}",
        )

        print(
            f"\n[AC-6 Scenario B] status={data['status']} validation={data['validation_status']} "
            f"rounds={data['planner_rounds']} elapsed={elapsed:.2f}s weather={weather_status}"
        )

    async def test_ac6_scenario_c_constrained_nha_trang_trip(self) -> None:
        """Scenario C: Constrained Nha Trang trip repairing travel buffer with destination isolation."""
        prof_c = {
            "destination_id": "nha-trang",
            "requested_destination": "Nha Trang",
            "start_date": "2027-02-10",
            "end_date": "2027-02-12",
            "travelers": {"adults": 2, "children": [8]},
            "budget_vnd": {"total": 3_500_000},
            "route": "plan",
            "transport": "car",
            "interests": ["beach", "family", "food"],
        }
        trip = await self._seed_trip(self.user_a, "nha-trang", profile=prof_c)

        valid_nha_trang_stops = [
            PlannerDraftStop(
                poi_id="nha-trang:poi:001", start_time=time(8, 30), end_time=time(10, 30)
            ),
            PlannerDraftStop(
                poi_id="nha-trang:poi:002", start_time=time(14, 0), end_time=time(16, 0)
            ),
        ]
        # Round 1 draft: Day 1 has 30 min buffer between Trần Phú (011) and Dốc Lết (014) requiring 45 min
        draft_r1 = PlannerDraft(
            days=[
                PlannerDraftDay(
                    day_number=1,
                    stops=[
                        PlannerDraftStop(
                            poi_id="nha-trang:poi:011", start_time=time(8, 30), end_time=time(10, 0)
                        ),
                        PlannerDraftStop(
                            poi_id="nha-trang:poi:014",
                            start_time=time(10, 30),
                            end_time=time(12, 30),
                        ),
                    ],
                ),
                PlannerDraftDay(day_number=2, stops=valid_nha_trang_stops),
                PlannerDraftDay(day_number=3, stops=valid_nha_trang_stops),
            ]
        )
        # Round 2 draft: Day 1 repaired so slot 2 starts at 11:00 (giving 60 min buffer >= 45 min)
        draft_r2 = PlannerDraft(
            days=[
                PlannerDraftDay(
                    day_number=1,
                    stops=[
                        PlannerDraftStop(
                            poi_id="nha-trang:poi:011", start_time=time(8, 30), end_time=time(10, 0)
                        ),
                        PlannerDraftStop(
                            poi_id="nha-trang:poi:014", start_time=time(11, 0), end_time=time(13, 0)
                        ),
                    ],
                ),
                PlannerDraftDay(day_number=2, stops=valid_nha_trang_stops),
                PlannerDraftDay(day_number=3, stops=valid_nha_trang_stops),
            ]
        )
        scripted = ScriptedPlannerModel([draft_r1, draft_r2])

        start_time = time_module.monotonic()
        with patch(
            "src.modules.trip.trip_planning_service.create_agent_runtime",
            side_effect=lambda *, context, session, trace_sink, purpose="default": AgentRuntime(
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
        elapsed = time_module.monotonic() - start_time

        self.assertEqual(resp.status_code, 200, f"Scenario C planning failed: {resp.text}")
        data = resp.json()

        self.assertEqual(data["trip_id"], str(trip.trip_id))
        self.assertEqual(data["destination_id"], "nha-trang")
        self.assertEqual(data["status"], "draft", f"Scenario C expected draft, got: {data}")
        self.assertTrue(data["validation"]["is_valid"])
        self.assertIn(data["validation_status"], ("valid", "warning"))
        self.assertGreaterEqual(data["planner_rounds"], 1)
        self.assertLessEqual(data["planner_rounds"], 4)
        self.assertGreaterEqual(scripted.call_count, 2)
        self.assertEqual(len(data["itinerary"]["days"]), 3)

        for day in data["itinerary"]["days"]:
            self.assertGreaterEqual(len(day["slots"]), 1)
            for slot in day["slots"]:
                self.assertTrue(slot["poi_id"].startswith("nha-trang:poi:"))
                self.assertEqual(slot["destination_id"], "nha-trang")
                self.assertTrue(slot["start_time"] < slot["end_time"])
                self.assertTrue(slot["slot_id"])

        print(
            f"\n[AC-6 Scenario C] status={data['status']} validation={data['validation_status']} "
            f"rounds={data['planner_rounds']} elapsed={elapsed:.2f}s days={len(data['itinerary']['days'])}"
        )

    # ------------------------------------------------------------------
    # Runtime Smoke & CORS on Ephemeral Port
    # ------------------------------------------------------------------

    async def test_runtime_smoke_fastapi_uvicorn_ephemeral_port(self) -> None:
        """Verify real FastAPI uvicorn boot on ephemeral port, health check, CORS, and clean exit."""
        sock = socket.socket()
        sock.bind(("", 0))
        port = sock.getsockname()[1]
        sock.close()

        proc = await asyncio.create_subprocess_exec(
            "uv",
            "run",
            "uvicorn",
            "src.app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            base_url = f"http://127.0.0.1:{port}"
            deadline = time_module.monotonic() + 15
            ready = False
            async with httpx.AsyncClient(base_url=base_url) as client:
                while time_module.monotonic() < deadline:
                    try:
                        res = await client.get("/api/health/liveness")
                        if res.status_code == 200:
                            ready = True
                            break
                    except Exception:
                        await asyncio.sleep(0.2)
                self.assertTrue(ready, "uvicorn server did not become ready within 15s")

                readiness_res = await client.get("/api/health/readiness")
                self.assertEqual(readiness_res.status_code, 200)

                cors_res = await client.options(
                    "/api/trips",
                    headers={
                        "Origin": "http://localhost:8081",
                        "Access-Control-Request-Method": "POST",
                    },
                )
                self.assertIn(cors_res.status_code, (200, 204))
        finally:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
