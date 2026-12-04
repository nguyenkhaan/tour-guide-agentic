import asyncio
import unittest
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.narration.graph import CitationVerdict
from src.agentic.workflows.plan_chat.contract import PlanChatDecision, PlanChatInput
from src.app import app
from src.db import get_db
from src.middlewares.auth_middleware import AuthenticatedUser, auth_middleware
from src.models.agent_sessions import AgentSessionModel
from src.modules.narration import narration_service
from tests.test_narration import FakeModel, draft_fixture, hit_fixture, make_graph

ROUTES = ("/api/narration", "/api/narration/runs")
POI = "da-lat:poi:002"
PARAPHRASE = (
    "Help me organize a weekend in Da Lat from 2099-12-20 to 2099-12-22 "
    "for 2 adults, around 5 million VND, auto lodging."
)


class ChatPlanRouting152Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hit = hit_fixture()
        self.model = FakeModel([])
        self.buffered_events = []
        self.session = AgentSessionModel(
            agent_session_id=uuid4(), user_id="test-user", destination_id="da-lat", status="active"
        )
        self.db = Mock(spec=AsyncSession)
        self.db.scalar.return_value = None
        query_result = Mock()
        query_result.scalar_one_or_none.return_value = self.session
        query_result.scalars.return_value.all.return_value = []
        self.db.execute.return_value = query_result
        self.trace = AsyncMock()

        async def database():
            yield self.db

        @asynccontextmanager
        async def worker_database():
            yield self.db

        def runtime(*, context, session, trace_sink):
            async def observe_buffer(event):
                await trace_sink(event)
                self.buffered_events.append(event)

            return AgentRuntime(
                context,
                self.model,
                TraceRecorder(context, observe_buffer),
                "test",
                "routing-fixture",
            )

        @asynccontextmanager
        async def graph(agent_runtime, destinations):
            yield make_graph(agent_runtime.context, (self.hit,), self.model, agent_runtime.trace)

        user = AuthenticatedUser(user_id="test-user", role="user", jti="test-session")
        self.enterContext(
            patch.dict(
                app.dependency_overrides,
                {
                    get_db: database,
                    auth_middleware: lambda: user,
                },
            )
        )
        for name, replacement in (
            ("NARRATION_RUNS", {}),
            ("get_sessionmaker", lambda: worker_database),
            ("create_agent_runtime", runtime),
            ("narration_graph", graph),
            ("DatabaseTraceSink", Mock(return_value=self.trace)),
            (
                "GetUserPreferencesTool",
                Mock(return_value=AsyncMock(return_value=UserPreferenceSnapshot())),
            ),
        ):
            self.enterContext(patch.object(narration_service, name, replacement))
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        )

    def queue_narration(self):
        self.model.responses.extend(
            (draft_fixture(self.hit.chunk_id), CitationVerdict(supported=[True]))
        )

    async def post(self, route, question, **overrides):
        return await self.client.post(
            route,
            json={
                "agent_session_id": str(self.session.agent_session_id),
                "destination_id": "da-lat",
                "language": "en",
                "intent": "auto",
                "question": question,
                "poi_ids": [POI],
                **overrides,
            },
        )

    async def answer(self, route, question, **overrides):
        response = await self.post(route, question, **overrides)
        if route == ROUTES[0]:
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()
        self.assertEqual(response.status_code, 202, response.text)
        run = response.json()
        async with asyncio.timeout(5):
            while run["status"] == "running":
                await asyncio.sleep(0.01)
                response = await self.client.get(
                    f"{route}/{run['run_id']}", params={"destination_id": "da-lat"}
                )
                self.assertEqual(response.status_code, 200, response.text)
                run = response.json()
        self.assertEqual(run["status"], "completed", run)
        return run["result"]

    async def test_both_routes_classify_place_followups_and_natural_planning(self):
        for route in ROUTES:
            with self.subTest(route=route):
                self.model.calls.clear()
                self.trace.reset_mock()
                for question, scope in (
                    ("When was Da Lat Railway Station built?", []),
                    ("What is special about its architecture?", [POI]),
                ):
                    self.queue_narration()
                    knowledge = await self.answer(route, question, poi_ids=scope)
                    self.assertEqual(knowledge["poi_ids"], [POI])
                    self.assertEqual(knowledge["citations"][0]["chunk_id"], self.hit.chunk_id)
                    _, assistant = self.db.add_all.call_args.args[0]
                    self.assertNotIn("plan_chat_state", assistant.metadata_json)
                self.assertNotIn(
                    "plan_chat_extract", [call.args[0].node for call in self.trace.await_args_list]
                )

                self.model.responses.append(
                    PlanChatDecision(
                        intent="planning",
                        plans=(
                            PlanChatInput.model_validate(
                                {
                                    "requested_destination": "Da Lat",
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
                planning = await self.answer(route, PARAPHRASE, poi_ids=knowledge["poi_ids"])
                self.assertEqual(planning["poi_ids"], [])
                self.assertIsNotNone(planning["plan_proposal"], planning)
                self.assertEqual(planning["plan_proposal"]["status"], "awaiting_approval")
                self.assertEqual(planning["plan_proposal"]["plans"][0]["preferred_poi_ids"], [])
                user, _ = self.db.add_all.call_args.args[0]
                self.assertEqual(user.metadata_json["request_intent"], "auto")
                classification = [
                    data for schema, data in self.model.calls if schema is PlanChatDecision
                ]
                self.assertEqual(len(classification), 3)
                self.assertEqual(classification[-1]["message"], PARAPHRASE)

    async def test_missing_destination_is_not_inherited_from_poi_context(self):
        for route in ROUTES:
            with self.subTest(route=route):
                self.model.responses.append(
                    PlanChatDecision(intent="planning", plans=(PlanChatInput(),))
                )
                reply = await self.answer(route, "Can you organize a weekend for 2 adults?")
                self.assertEqual(reply["status"], "needs_clarification")
                self.assertEqual(reply["poi_ids"], [])
                self.assertIsNone(reply["plan_proposal"])
                self.assertIn({"stage": "clarifying"}, reply["progress"])
                _, assistant = self.db.add_all.call_args.args[0]
                self.assertIsNone(
                    assistant.metadata_json["plan_chat_state"]["intake"]["plans"][0][
                        "destination_id"
                    ]
                )

    async def test_plan_count_limit_emits_planning_clarification(self):
        for route in ROUTES:
            with self.subTest(route=route):
                self.model.responses.append(PlanChatDecision(intent="planning", plan_count=4))
                reply = await self.answer(route, "Can you organize four weekends in Da Lat?")
                self.assertEqual(reply["status"], "needs_clarification")
                self.assertEqual(reply["answer"], "Please choose at most 3 plans.")
                self.assertEqual(reply["progress"], [{"stage": "clarifying"}])

    async def test_unadorned_narration_clarifications_have_empty_progress(self):
        for route in ROUTES:
            for question, message in (
                ("What's the weather today?", "not trip schedules"),
                (
                    "Compare Datanla Waterfall, Bao Dai Summer Palace, Tuyen Lam Lake, "
                    "and Linh Phuoc Pagoda.",
                    "Please compare at most three places.",
                ),
            ):
                with self.subTest(route=route, question=question):
                    reply = await self.answer(route, question)
                    self.assertEqual(reply["status"], "needs_clarification")
                    self.assertIn(message, reply["answer"])
                    self.assertEqual(reply["progress"], [])
                    self.assertEqual(reply["poi_ids"], [])
                    self.assertEqual(reply["clarification_options"], [])
                    self.assertIsNone(reply["suggested_destination_id"])

    async def test_unsaved_guide_clarification_does_not_preclude_first_backend_auto_turn(self):
        for route in ROUTES:
            with self.subTest(route=route):
                self.db.add_all.reset_mock()
                self.model.calls.clear()
                reply = await self.answer(route, "What's the weather today?", intent="knowledge")
                self.assertEqual(reply["status"], "needs_clarification")
                self.assertFalse(self.model.calls)
                self.db.add_all.assert_not_called()

                self.model.responses.append(
                    PlanChatDecision(intent="planning", plans=(PlanChatInput(),))
                )
                reply = await self.answer(route, "Can you organize a weekend for 2 adults?")
                self.assertIn({"stage": "clarifying"}, reply["progress"])

    async def test_classifier_errors_fall_back_without_saving_planning_state_or_trace(self):
        for route in ROUTES:
            for error in (
                ValueError("unavailable"),
                ToolError("unavailable", "test", retryable=True),
            ):
                with self.subTest(route=route, error=type(error)):
                    self.model.classifier_error = error
                    self.trace.reset_mock()
                    self.buffered_events.clear()
                    self.queue_narration()
                    reply = await self.answer(route, "What is special about its architecture?")
                    self.assertEqual(reply["status"], "completed")
                    self.assertEqual(reply["citations"][0]["chunk_id"], self.hit.chunk_id)
                    self.assertIsNone(reply["plan_proposal"])
                    self.assertIn(
                        "plan_chat_extract", [event.node for event in self.buffered_events]
                    )
                    _, assistant = self.db.add_all.call_args.args[0]
                    self.assertNotIn("plan_chat_state", assistant.metadata_json)
                    self.assertTrue(self.trace.await_args_list)
                    self.assertNotIn(
                        "plan_chat_extract",
                        [call.args[0].node for call in self.trace.await_args_list],
                    )

    async def test_locks_bypass_planning_and_reject_actions_on_both_routes(self):
        for route in ROUTES:
            for scope, trip_id, expected in (
                ({"intent": "knowledge"}, None, 422),
                ({"poi_id": POI}, None, 422),
                ({}, uuid4(), 409),
            ):
                with self.subTest(route=route, scope=scope, trip_id=trip_id):
                    self.session.trip_id = trip_id
                    self.queue_narration()
                    with patch.object(
                        narration_service.NarrationService, "_plan_turn"
                    ) as plan_turn:
                        reply = await self.answer(route, "Create a plan for Da Lat", **scope)
                        self.assertIsNone(reply["plan_proposal"])
                        rejected = await self.post(
                            route,
                            "Approve",
                            action="approve_plan",
                            proposal_id=str(uuid4()),
                            **scope,
                        )
                        self.assertEqual(rejected.status_code, expected, rejected.text)
                    plan_turn.assert_not_called()

    async def test_incidental_poi_context_allows_action_to_reach_proposal_check(self):
        for route in ROUTES:
            with self.subTest(route=route):
                reply = await self.answer(
                    route, "Approve", action="approve_plan", proposal_id=str(uuid4())
                )
                self.assertEqual(reply["answer"], "This proposal is no longer active.")
                self.assertIsNone(reply["plan_proposal"])
                self.assertEqual(reply["poi_ids"], [])
