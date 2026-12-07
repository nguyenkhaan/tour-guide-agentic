import asyncio
import unittest
from unittest.mock import patch
from uuid import UUID

import httpx
from sqlalchemy import select

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.plan_chat.contract import PlanChatDecision, PlanChatInput
from src.core.setting import get_settings
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.models.trace_events import TraceEventModel
from src.modules.narration import narration_service
from tests.narration_http_server import create_test_app
from tests.test_narration import FakeModel

SYNC_PATH = "/api/narration"
RUNS_PATH = "/api/narration/runs"
ROUTES = (SYNC_PATH, RUNS_PATH)
POI = "da-lat:poi:002"
STATION_QUESTION = "When was Da Lat Railway Station built?"


class ChatPlanRouting152ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if not get_settings().test_database_url:
            self.skipTest("Set TEST_DATABASE_URL to run PostgreSQL integration")
        app = create_test_app()
        await self.enterAsyncContext(app.router.lifespan_context(app))
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        )
        login = await self.client.post(
            "/api/auth/login",
            json={
                "email": "traveler@example.test",
                "password": "synthetic-password-123",
            },
        )
        self.assertEqual(login.status_code, 200)
        self.client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
        self.factory = app.state.integration_state["factory"]
        self.owner_id = app.state.integration_state["owner_ids"][0]
        self.model = FakeModel([])
        self.buffered_events = []
        fixture_runtime = narration_service.create_agent_runtime

        def runtime(*, context, session, trace_sink):
            if context.destination_id is not None:
                return fixture_runtime(context=context, session=session, trace_sink=trace_sink)

            async def observe_buffer(event):
                await trace_sink(event)
                self.buffered_events.append(event)

            return AgentRuntime(
                context, self.model, TraceRecorder(context, observe_buffer), "test", "routing-152"
            )

        self.enterContext(patch.object(narration_service, "create_agent_runtime", runtime))

    async def create_session(self):
        response = await self.client.post("/api/agent-sessions", json={"destination_id": "da-lat"})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["agent_session_id"]

    async def submit(self, route, session_id, question=STATION_QUESTION, **overrides):
        return await self.client.post(
            route,
            json={
                "agent_session_id": session_id,
                "destination_id": "da-lat",
                "language": "en",
                "intent": "auto",
                "poi_ids": [POI],
                "question": question,
                **overrides,
            },
        )

    async def finish_run(self, response, destination="da-lat"):
        self.assertEqual(response.status_code, 202, response.text)
        run_id = response.json()["run_id"]
        async with asyncio.timeout(15):
            while True:
                response = await self.client.get(
                    f"{RUNS_PATH}/{run_id}", params={"destination_id": destination}
                )
                self.assertEqual(response.status_code, 200, response.text)
                run = response.json()
                if run["status"] != "running":
                    return run
                await asyncio.sleep(0.03)

    async def answer(self, route, session_id, question=STATION_QUESTION, **overrides):
        response = await self.submit(route, session_id, question, **overrides)
        if route == SYNC_PATH:
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()
        run = await self.finish_run(response, overrides.get("destination_id", "da-lat"))
        self.assertEqual(run["status"], "completed", run)
        return run["result"]

    async def persisted(self, session_id):
        async with self.factory() as db:
            messages = await db.scalars(
                select(MessageModel)
                .where(
                    MessageModel.agent_session_id == UUID(session_id),
                    MessageModel.user_id == self.owner_id,
                )
                .order_by(MessageModel.created_at)
            )
            nodes = await db.scalars(
                select(TraceEventModel.node).where(TraceEventModel.user_id == self.owner_id)
            )
            return list(messages), list(nodes)

    def queue_plan(self, destination):
        self.model.responses.append(
            PlanChatDecision(
                intent="planning",
                plans=(
                    PlanChatInput.model_validate(
                        {
                            "requested_destination": destination,
                            "start_date": "2099-12-20",
                            "end_date": "2099-12-22",
                            "travelers": {"adults": 2},
                            "budget_vnd": {"total": 5_000_000},
                            "lodging": {"mode": "auto"},
                        }
                    ),
                ),
            )
        )
        return f"Help me organize a weekend in {destination} from 2099-12-20 to 2099-12-22 for 2 adults, 5 million VND, auto lodging."

    async def test_both_routes_clarify_only_the_missing_destination_after_cited_qa(self):
        question = (
            "Help me organize a weekend from 2099-12-20 to 2099-12-22 "
            "for 2 adults, 5 million VND, auto lodging."
        )
        for route in ROUTES:
            with self.subTest(route=route):
                session_id = await self.create_session()
                knowledge = await self.answer(route, session_id)
                self.assertEqual(knowledge["poi_ids"], [POI])
                self.assertTrue(knowledge["citations"])

                self.model.responses.append(
                    PlanChatDecision(
                        intent="planning",
                        plans=(
                            PlanChatInput.model_validate(
                                {
                                    "start_date": "2099-12-20",
                                    "end_date": "2099-12-22",
                                    "travelers": {"adults": 2},
                                    "budget_vnd": {"total": 5_000_000},
                                    "lodging": {"mode": "auto"},
                                }
                            ),
                        ),
                    )
                )
                clarification = await self.answer(
                    route, session_id, question, poi_ids=knowledge["poi_ids"]
                )
                self.assertEqual(clarification["status"], "needs_clarification")
                self.assertEqual(clarification["poi_ids"], [])
                self.assertIn({"stage": "clarifying"}, clarification["progress"])
                self.assertIsNone(clarification["plan_proposal"])
                self.assertRegex(
                    clarification["answer"].casefold(), r"destination|where|da lat or nha trang"
                )
                messages, _ = await self.persisted(session_id)
                self.assertEqual(messages[-2].metadata_json["request_intent"], "auto")
                intake = messages[-1].metadata_json["plan_chat_state"]["intake"]["plans"][0]
                self.assertIsNone(intake["destination_id"])
                self.assertEqual(intake["start_date"], "2099-12-20")
                self.assertEqual(intake["end_date"], "2099-12-22")
                self.assertEqual(intake["travelers"]["adults"], 2)
                self.assertEqual(intake["budget_vnd"]["total"], 5_000_000)
                self.assertEqual(intake["lodging"]["mode"], "auto")

    async def test_both_routes_discard_failed_classifier_trace_and_state(self):
        for route in ROUTES:
            for error in (
                ValueError("synthetic classifier failure"),
                ToolError("unavailable", "test", retryable=True),
            ):
                with self.subTest(route=route, error=type(error)):
                    session_id = await self.create_session()
                    self.model.classifier_error = error
                    self.buffered_events.clear()
                    answer = await self.answer(route, session_id)
                    self.assertTrue(answer["citations"])
                    self.assertIsNone(answer["plan_proposal"])
                    self.assertEqual(
                        [event.node for event in self.buffered_events], ["plan_chat_extract"]
                    )
                    messages, nodes = await self.persisted(session_id)
                    self.assertEqual([message.role for message in messages], ["user", "assistant"])
                    self.assertEqual(messages[0].metadata_json["request_intent"], "auto")
                    self.assertTrue(
                        all("plan_chat_state" not in message.metadata_json for message in messages)
                    )
                    self.assertIn("narration_generate", nodes)
                    self.assertNotIn("plan_chat_extract", nodes)

    async def test_both_routes_keep_durable_knowledge_lock_but_allow_mixed_general_history(self):
        for route in ROUTES:
            with self.subTest(route=route):
                knowledge_session = await self.create_session()
                locked = await self.answer(route, knowledge_session, poi_id=POI)
                self.assertEqual(locked["poi_ids"], [POI])
                self.model.calls.clear()
                resumed = await self.answer(route, knowledge_session)
                self.assertTrue(resumed["citations"])
                denied = await self.submit(
                    route,
                    knowledge_session,
                    "Approve",
                    action="approve_plan",
                    proposal_id="dfb79feb-7cc3-4e49-8ac6-534147a840ce",
                )
                self.assertEqual(denied.status_code, 409, denied.text)
                self.assertEqual(self.model.calls, [])
                messages, _ = await self.persisted(knowledge_session)
                self.assertEqual(
                    [row.metadata_json["request_intent"] for row in messages if row.role == "user"],
                    ["knowledge", "knowledge"],
                )

                general_session = await self.create_session()
                general = await self.answer(route, general_session)
                self.assertEqual(general["poi_ids"], locked["poi_ids"])
                await self.answer(route, general_session, intent="knowledge")
                question = self.queue_plan("Da Lat")
                plan = await self.answer(route, general_session, question)
                self.assertEqual(plan["plan_proposal"]["status"], "awaiting_approval")
                messages, _ = await self.persisted(general_session)
                self.assertEqual(
                    [
                        row.metadata_json.get("request_intent")
                        for row in messages
                        if row.role == "user"
                    ],
                    ["auto", "knowledge", "auto"],
                )

    async def test_both_routes_fail_closed_for_legacy_unmarked_history(self):
        for route in ROUTES:
            with self.subTest(route=route):
                session_id = await self.create_session()
                await self.answer(route, session_id, intent="knowledge")
                async with self.factory() as db:
                    messages = await db.scalars(
                        select(MessageModel).where(
                            MessageModel.agent_session_id == UUID(session_id),
                            MessageModel.user_id == self.owner_id,
                        )
                    )
                    for message in messages:
                        message.metadata_json = {
                            key: value
                            for key, value in message.metadata_json.items()
                            if key != "request_intent"
                        }
                    await db.commit()
                messages, _ = await self.persisted(session_id)
                self.assertEqual(messages[0].metadata_json["intent"], "knowledge")
                self.assertEqual(messages[0].metadata_json["poi_ids"], [POI])
                self.assertNotIn("request_intent", messages[0].metadata_json)

                self.model.calls.clear()
                resumed = await self.answer(route, session_id)
                self.assertEqual(resumed["poi_ids"], [POI])
                self.assertTrue(resumed["citations"])
                self.assertFalse(self.model.calls)
                messages, _ = await self.persisted(session_id)
                self.assertEqual(messages[-2].metadata_json["request_intent"], "knowledge")

    async def test_both_routes_keep_empty_sessions_eligible_for_their_first_auto_turn(self):
        for route in ROUTES:
            with self.subTest(route=route):
                session_id = await self.create_session()
                for _ in range(2):
                    reply = await self.answer(
                        route, session_id, "What's the weather today?", intent="knowledge"
                    )
                    self.assertEqual(reply["status"], "needs_clarification")
                    self.assertEqual(reply["progress"], [])
                    messages, _ = await self.persisted(session_id)
                    self.assertEqual(messages, [])

                plan = await self.answer(route, session_id, self.queue_plan("Da Lat"))
                self.assertEqual(plan["plan_proposal"]["status"], "awaiting_approval")
                messages, _ = await self.persisted(session_id)
                self.assertEqual(messages[0].metadata_json["request_intent"], "auto")

    async def test_both_routes_save_intent_for_memory_only_turns(self):
        for route in ROUTES:
            for intent in ("auto", "knowledge"):
                with self.subTest(route=route, intent=intent):
                    session_id = await self.create_session()
                    answer = await self.answer(
                        route,
                        session_id,
                        "T\u00f4i b\u1ecb d\u1ecb \u1ee9ng v\u1edbi \u0111\u1eadu ph\u1ed9ng",
                        intent=intent,
                    )
                    self.assertIsNone(answer["answer"])
                    messages, _ = await self.persisted(session_id)
                    self.assertEqual([message.role for message in messages], ["user"])
                    metadata = messages[0].metadata_json
                    self.assertTrue(metadata["memory_only"])
                    self.assertEqual(metadata["request_intent"], intent)

    async def test_both_routes_reject_foreign_knowledge_without_persistence_but_allow_planning(
        self,
    ):
        for route in ROUTES:
            with self.subTest(route=route):
                session_id = await self.create_session()
                _, before = await self.persisted(session_id)
                scope = {"destination_id": "nha-trang", "poi_ids": ["nha-trang:poi:001"]}
                response = await self.submit(route, session_id, "When does it open?", **scope)
                if route == SYNC_PATH:
                    self.assertEqual(response.status_code, 409, response.text)
                else:
                    run = await self.finish_run(response, "nha-trang")
                    self.assertEqual(run["status"], "failed", run)
                    self.assertIsNone(run["result"])
                messages, after = await self.persisted(session_id)
                self.assertFalse(messages)
                self.assertCountEqual(before, after)

                question = self.queue_plan("Nha Trang")
                plan = await self.answer(route, session_id, question, **scope)
                self.assertEqual(plan["plan_proposal"]["plans"][0]["destination_id"], "nha-trang")
                self.assertEqual(plan["poi_ids"], [])
                async with self.factory() as db:
                    session = await db.scalar(
                        select(AgentSessionModel).where(
                            AgentSessionModel.agent_session_id == UUID(session_id),
                            AgentSessionModel.user_id == self.owner_id,
                        )
                    )
                    self.assertEqual(session.destination_id, "da-lat")
