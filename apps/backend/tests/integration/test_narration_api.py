from contextlib import asynccontextmanager
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import uuid4

import httpx
from sqlalchemy import select

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.narration.graph import CitationVerdict, NarrationDraft
from src.app import app
from src.middlewares.auth_middleware import AuthenticatedUser, auth_middleware
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.models.trace_events import TraceEventModel
from tests.integration.base import IsolatedSupabaseIntegrationTestCase
from tests.test_narration import FakeModel, draft_fixture, hit_fixture, make_graph


class NarrationApiIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.create_test_users("narration-owner", "narration-other")
        self.subject = "narration-owner"
        app.dependency_overrides[auth_middleware] = lambda: AuthenticatedUser(
            user_id=self.subject, role="user", jti="j"
        )
        self.addCleanup(app.dependency_overrides.pop, auth_middleware, None)
        self.session_id = uuid4()
        async with self.test_sessionmaker() as db:
            now = datetime.now(UTC)
            db.add(
                AgentSessionModel(
                    agent_session_id=self.session_id,
                    user_id=self.subject,
                    destination_id="da-lat",
                    status="active",
                    created_at=now,
                    updated_at=now,
                )
            )
            await db.commit()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )
        self.addAsyncCleanup(self.client.aclose)

    async def narrate(self, case="valid", **overrides):
        hit = hit_fixture()
        draft = (
            NarrationDraft(language="en", answer=[], insufficient_evidence=True)
            if case == "no_answer"
            else draft_fixture(hit.chunk_id)
        )
        model = FakeModel([draft, CitationVerdict(supported=[True])])

        def runtime(*, context, session, trace_sink):
            return AgentRuntime(context, model, TraceRecorder(context, trace_sink), "test", "test")

        @asynccontextmanager
        async def graph(agent_runtime, destinations):
            yield make_graph(
                agent_runtime.context, () if case == "empty" else (hit,), model, agent_runtime.trace
            )

        with (
            patch(
                "src.modules.narration.narration_service.create_agent_runtime", side_effect=runtime
            ),
            patch("src.modules.narration.narration_service.narration_graph", graph),
        ):
            return await self.client.post(
                "/api/narration",
                json={
                    "agent_session_id": str(self.session_id),
                    "destination_id": "da-lat",
                    "question": "When was the station built?",
                    "language": "en",
                    **overrides,
                },
            )

    async def test_saves_citations_and_safe_trace(self):
        response = await self.narrate()
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "completed")
        async with self.test_sessionmaker() as db:
            messages = (
                await db.scalars(select(MessageModel).order_by(MessageModel.created_at))
            ).all()
            trace = (await db.scalars(select(TraceEventModel))).all()
        self.assertEqual([message.role for message in messages], ["user", "assistant"])
        self.assertEqual(messages[1].citations_json, body["citations"])
        self.assertEqual({event.run_id for event in trace}, {body["run_id"]})
        self.assertEqual({event.destination_id for event in trace}, {"da-lat"})

    async def test_persists_no_answer_without_false_citations(self):
        for case in ("empty", "no_answer"):
            with self.subTest(case=case):
                response = await self.narrate(case)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["status"], "insufficient_evidence")
                self.assertEqual(response.json()["citations"], [])
        async with self.test_sessionmaker() as db:
            messages = (await db.scalars(select(MessageModel))).all()
        self.assertEqual(len(messages), 4)
        self.assertTrue(all(message.citations_json == [] for message in messages))

    async def test_cross_user_and_cross_destination_are_rejected(self):
        self.subject = "narration-other"
        self.assertEqual((await self.narrate()).status_code, 404)
        self.subject = "narration-owner"
        self.assertEqual((await self.narrate(destination_id="nha-trang")).status_code, 409)
        self.assertEqual((await self.narrate(poi_id="nha-trang:poi:002")).status_code, 422)
        async with self.test_sessionmaker() as db:
            self.assertIsNone(await db.scalar(select(MessageModel)))
