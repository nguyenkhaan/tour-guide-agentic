"""Release HTTP/PostgreSQL evidence for companion and the real guide corpus."""

import asyncio
import json
from contextlib import asynccontextmanager
from unittest.mock import patch
from uuid import uuid4

import httpx
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from sqlalchemy import func, select

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.suggestions.graph import SuggestionChoice, SuggestionSelection
from src.agentic.workflows.trip_companion.contract import CompanionDecision
from src.agentic.workflows.trip_companion.graph import TripCompanionGraph
from src.app import app
from src.models.approval_records import ApprovalRecordModel
from src.models.memory_items import MemoryItemModel
from src.models.trace_events import TraceEventModel
from src.models.trip_states import TripStateModel
from src.modules.trip.trip_service import TripService
from src.modules.trip_companion import companion_runs
from tests.companion_fakes import FixedCounter, budget
from tests.integration.base import IsolatedSupabaseIntegrationTestCase
from tests.integration.test_itinerary_api import _ready_profile

COMPANION_ANSWER = "Lịch trình được đọc để hỗ trợ bạn; không tự thay đổi chuyến đi."


class ControlledCompanionModel:
    def __init__(self):
        self.case = "valid"
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.contexts = []

    def structured(self, schema):
        assert schema is CompanionDecision

        async def invoke(messages):
            payload = json.loads(messages[-1].content)
            self.contexts.append(payload["trip_context"])
            self.entered.set()
            if self.case == "companion_wait":
                await self.release.wait()
            if self.case == "companion_timeout":
                raise TimeoutError("Synthetic companion model timeout")
            return {
                "raw": AIMessage(content=""),
                "parsed": CompanionDecision(
                    action="answer",
                    answer=COMPANION_ANSWER,
                    evidence_ids=payload["trip_evidence_ids"][:1],
                ),
                "parsing_error": None,
            }

        return RunnableLambda(invoke)

    def runtime(self, *, context, session, trace_sink):
        return AgentRuntime(
            context=context,
            model=self,
            trace=TraceRecorder(context, trace_sink),
            model_provider="controlled-test-provider",
            model_name="controlled-companion",
        )


@asynccontextmanager
async def controlled_companion_graph(runtime, destinations, session):
    yield TripCompanionGraph(runtime, {}, FixedCounter(10), budget())


class ReleaseApplicationApiTests(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.owner, self.foreign = str(uuid4()), str(uuid4())
        await self.create_test_users(self.owner, self.foreign)
        assert self.test_sessionmaker is not None
        self.trips = []
        async with self.test_sessionmaker() as db:
            for city in ("da-lat", "nha-trang"):
                self.trips.append(
                    await TripService(db).create_trip(
                        self.owner,
                        destination_id=city,
                        state_json={
                            "profile": {**_ready_profile(city), "lodging": {"mode": "none"}}
                        },
                    )
                )
        self.model = ControlledCompanionModel()
        for target, value in (
            ("get_sessionmaker", lambda: self.test_sessionmaker),
            ("create_agent_runtime", self.model.runtime),
            ("companion_graph", controlled_companion_graph),
        ):
            self.enterContext(
                patch(f"src.modules.trip_companion.companion_service.{target}", value)
            )
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )

    async def asyncTearDown(self):
        records = [
            record
            for record in companion_runs.COMPANION_RUNS.values()
            if record.owner == self.owner
        ]
        tasks = [record.task for record in records if record.task and not record.task.done()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for record in records:
            companion_runs.COMPANION_RUNS.pop(record.response.run_id, None)
        await self.client.aclose()
        await super().asyncTearDown()

    def headers(self, owner=None):
        return {"Authorization": f"Bearer {self.create_test_jwt(owner or self.owner)}"}

    async def request(self, method, path, status=200, *, headers=None, body=None):
        kwargs = {"headers": self.headers() if headers is None else headers}
        if body is not None:
            kwargs["json"] = body
        response = await self.client.request(method, path, **kwargs)
        self.assertEqual(response.status_code, status, f"{method} {path}")
        value = response.json()
        if status >= 400:
            self.assertEqual(set(value), {"path", "timestamp", "detail"})
        return value

    async def settled(self, path):
        async with asyncio.timeout(20):
            while True:
                value = await self.request("GET", path)
                if value["status"] != "running":
                    return value
                await asyncio.sleep(0.1)

    async def assert_read_only(self):
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as db:
            for original in self.trips:
                current = await db.get(TripStateModel, original.trip_id)
                self.assertEqual(current.version, original.version)
                self.assertEqual(current.state_json, original.state_json)
            for model in (MemoryItemModel, ApprovalRecordModel):
                self.assertEqual(
                    await db.scalar(
                        select(func.count()).select_from(model).where(model.user_id == self.owner)
                    ),
                    0,
                )

    async def test_companion_real_graph_persistence_replay_and_permission_matrix(self):
        for trip in self.trips:
            root = f"/api/trips/{trip.trip_id}/companion"
            empty = await self.request("GET", root)
            self.assertIsNone(empty["session"])
            body = {"content": "Tiếp theo tôi đi đâu?", "client_turn_id": f"turn-{trip.trip_id}"}
            started = await self.request("POST", root + "/runs", 202, body=body)
            path = root + "/runs/" + started["run_id"]
            finished = await self.settled(path)
            self.assertEqual(finished["status"], "completed")
            self.assertEqual(finished["destination_id"], trip.destination_id)
            self.assertEqual(finished["assistant_message"]["content"], COMPANION_ANSWER)
            replay = await self.request("POST", root + "/runs", 202, body=body)
            self.assertEqual(replay["run_id"], started["run_id"])
            messages = await self.request("GET", root + "/messages")
            self.assertEqual(sorted(m["role"] for m in messages["items"]), ["assistant", "user"])
            self.assertEqual((await self.request("GET", root))["session"]["kind"], "trip_companion")
            for headers, expected in (({}, 401), (self.headers(self.foreign), 404)):
                for method, route, payload in (
                    ("GET", root, None),
                    ("GET", root + "/messages", None),
                    ("POST", root + "/runs", body),
                    ("GET", path, None),
                    ("POST", path + "/cancel", None),
                ):
                    await self.request(method, route, expected, headers=headers, body=payload)
            other = next(item for item in self.trips if item.trip_id != trip.trip_id)
            foreign_path = f"/api/trips/{other.trip_id}/companion/runs/{started['run_id']}"
            await self.request("GET", foreign_path, 404)
            await self.request("POST", foreign_path + "/cancel", 404)
            await self.request("POST", root + "/runs", 422, body={**body, "user_id": self.foreign})
        self.assertEqual(len(self.model.contexts), 2)
        encoded = json.dumps(self.model.contexts)
        self.assertFalse(self.owner in encoded or self.foreign in encoded)
        await self.assert_read_only()

    async def test_companion_cancel_and_provider_failure_do_not_write_phantom_answers(self):
        root = f"/api/trips/{self.trips[0].trip_id}/companion"
        self.model.case = "companion_wait"
        started = await self.request(
            "POST",
            root + "/runs",
            202,
            body={"content": "Tiếp theo tôi đi đâu?", "client_turn_id": "cancel-turn-1"},
        )
        await asyncio.wait_for(self.model.entered.wait(), 20)
        path = root + "/runs/" + started["run_id"]
        self.assertEqual((await self.request("GET", path))["status"], "running")
        cancelled = await self.request("POST", path + "/cancel")
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertIsNone(cancelled["assistant_message"])
        self.model.case = "companion_timeout"
        failed = await self.request(
            "POST",
            root + "/runs",
            202,
            body={"content": "Tiếp theo tôi đi đâu?", "client_turn_id": "failed-turn-1"},
        )
        result = await self.settled(root + "/runs/" + failed["run_id"])
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error"], {"code": "provider_unavailable", "retryable": True})
        self.assertIsNone(result["assistant_message"])
        messages = (await self.request("GET", root + "/messages"))["items"]
        self.assertEqual([item["role"] for item in messages], ["user", "user"])
        self.assertEqual(
            {m["metadata_json"]["run_status"] for m in messages}, {"cancelled", "failed"}
        )
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as db:
            events = (
                await db.scalars(
                    select(TraceEventModel).where(TraceEventModel.user_id == self.owner)
                )
            ).all()
            self.assertTrue(any(e.payload.get("code") == "timeout" for e in events))
            self.assertTrue(all(e.destination_id == "da-lat" for e in events))
        await self.assert_read_only()

    async def test_guide_real_corpus_language_and_destination_boundaries(self):
        for city in ("da-lat", "nha-trang"):
            root = f"/api/destinations/{city}/guide"
            await self.request("GET", root, 401, headers={})
            for language in ("vi", "en"):
                listing = await self.request("GET", root + f"?language={language}")
                self.assertTrue(listing["items"])
                entry = listing["items"][0]
                self.assertEqual(entry["destination_id"], city)
                detail_path = root + "/" + entry["doc_id"]
                detail = await self.request("GET", detail_path + f"?language={language}")
                self.assertEqual(detail["destination_id"], city)
                self.assertEqual(detail["language"], language)
                self.assertTrue(detail["sections"])
                self.assertTrue(detail["sources"])
                await self.request("GET", detail_path, 401, headers={})
                other = "nha-trang" if city == "da-lat" else "da-lat"
                await self.request("GET", f"/api/destinations/{other}/guide/{entry['doc_id']}", 404)

    async def test_suggestions_real_graph_postgres_isolation_and_read_only_state(self):
        calls = []

        class SuggestionsModel:
            def structured(self, schema):
                assert schema is SuggestionSelection

                async def invoke(messages):
                    facts = json.loads(messages[-1].content)
                    calls.append(facts)
                    return {
                        "raw": AIMessage(content=""),
                        "parsed": SuggestionSelection(
                            items=[
                                SuggestionChoice(
                                    poi_id=facts["candidates"][0]["poi_id"],
                                    reason="Phù hợp với loại hình địa điểm đã xác minh.",
                                )
                            ]
                        ),
                        "parsing_error": None,
                    }

                return RunnableLambda(invoke)

        def runtime(*, context, session, trace_sink, purpose="planning"):
            return AgentRuntime(
                context,
                SuggestionsModel(),
                TraceRecorder(context, trace_sink),
                "controlled-test-provider",
                "controlled-suggestions",
            )

        self.enterContext(
            patch(
                "src.modules.trip_profile.trip_suggestions_service.create_agent_runtime",
                runtime,
            )
        )
        for index, trip in enumerate(self.trips):
            root = f"/api/trips/{trip.trip_id}/suggestions"
            body = {"expected_version": trip.version}
            await self.request("POST", root, 401, headers={}, body=body)
            await self.request("POST", root, 404, headers=self.headers(self.foreign), body=body)
            await self.request("POST", root, 409, body={"expected_version": trip.version + 1})
            await self.request("POST", root, 422, body={**body, "destination_id": "other-city"})
            self.assertEqual(len(calls), index)
            response = await self.request("POST", root, body=body)
            self.assertEqual(response["status"], "available")
            self.assertEqual(response["destination_id"], trip.destination_id)
            self.assertEqual(response["profile_version"], trip.version)
            self.assertEqual(len(response["items"]), 1)
            item = response["items"][0]
            self.assertTrue(item["poi_id"].startswith(trip.destination_id + ":poi:"))
            self.assertTrue(item["name"] and item["source_url"].startswith("https://"))
            self.assertTrue(
                all(
                    c["poi_id"].startswith(trip.destination_id + ":poi:")
                    for c in calls[-1]["candidates"]
                )
            )
            assert self.test_sessionmaker is not None
            async with self.test_sessionmaker() as db:
                events = (
                    await db.scalars(
                        select(TraceEventModel).where(
                            TraceEventModel.user_id == self.owner,
                            TraceEventModel.trip_id == trip.trip_id,
                            TraceEventModel.destination_id == trip.destination_id,
                        )
                    )
                ).all()
                self.assertTrue(any(e.node == "select_suggestions" for e in events))
        self.assertEqual(len(calls), 2)
        self.assertNotIn(self.owner, json.dumps(calls))
        self.assertNotIn(self.foreign, json.dumps(calls))
        await self.assert_read_only()
