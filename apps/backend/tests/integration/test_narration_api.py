from contextlib import asynccontextmanager
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import uuid4

import httpx
from sqlalchemy import select

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.narration.graph import CitationVerdict, NarrationClaim, NarrationDraft
from src.agentic.workflows.place_qa.contract import (
    PLACE_QA_OUT_OF_SCOPE_NOTICE,
    PlaceQaDecision,
)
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

    async def test_out_of_scope_persists_without_poi_metadata_and_followup_keeps_topic(self):
        hit = hit_fixture()
        vi_draft_1 = NarrationDraft(
            language="vi",
            answer=[
                NarrationClaim(text="Ga Đà Lạt hoàn thành năm 1938.", chunk_ids=[hit.chunk_id])
            ],
            insufficient_evidence=False,
        )
        vi_draft_2 = NarrationDraft(
            language="vi",
            answer=[
                NarrationClaim(text="Nhà ga có ba mái chóp đặc trưng.", chunk_ids=[hit.chunk_id])
            ],
            insufficient_evidence=False,
        )
        observed_poi_ids: list[tuple[str, ...]] = []
        rag_calls = 0

        async def post_turn(question: str, responses: list[object], **extra):
            nonlocal rag_calls
            model = FakeModel(responses)

            def runtime(*, context, session, trace_sink):
                return AgentRuntime(
                    context, model, TraceRecorder(context, trace_sink), "test", "test"
                )

            @asynccontextmanager
            async def graph(agent_runtime, destinations):
                nonlocal rag_calls
                rag_calls += 1
                real = make_graph(agent_runtime.context, (hit,), model, agent_runtime.trace)
                orig_run = real.run

                async def tracked_run(*args, **kwargs):
                    observed_poi_ids.append(tuple(kwargs.get("poi_ids", ())))
                    return await orig_run(*args, **kwargs)

                real.run = tracked_run  # type: ignore[method-assign]
                yield real

            with (
                patch(
                    "src.modules.narration.narration_service.create_agent_runtime",
                    side_effect=runtime,
                ),
                patch("src.modules.narration.narration_service.narration_graph", graph),
            ):
                return await self.client.post(
                    "/api/narration",
                    json={
                        "agent_session_id": str(self.session_id),
                        "destination_id": "da-lat",
                        "intent": "knowledge",
                        "question": question,
                        "language": "auto",
                        **extra,
                    },
                )

        # Turn 1: Knowledge turn about Ga Đà Lạt
        r1 = await post_turn(
            "Ga Đà Lạt xây năm nào?",
            [PlaceQaDecision(route="knowledge"), vi_draft_1, CitationVerdict(supported=[True])],
        )
        self.assertEqual(r1.status_code, 200, r1.text)
        self.assertEqual(r1.json()["outcome"], "knowledge")
        self.assertEqual(len(r1.json()["citations"]), 1)
        self.assertEqual(rag_calls, 1)

        # Turn 2: Pure "Hello" even with selected poi_ids -> out_of_scope, zero RAG calls
        r2 = await post_turn(
            "Hello",
            [PlaceQaDecision(route="out_of_scope", out_of_scope_reason="general_out_of_scope")],
            poi_ids=["da-lat:poi:002"],
        )
        self.assertEqual(r2.status_code, 200, r2.text)
        b2 = r2.json()
        self.assertEqual(b2["status"], "completed")
        self.assertEqual(b2["outcome"], "out_of_scope")
        self.assertEqual(b2["answer"], PLACE_QA_OUT_OF_SCOPE_NOTICE)
        self.assertEqual(b2["citations"], [])
        self.assertEqual(b2["poi_ids"], [])
        self.assertEqual(rag_calls, 1)

        # Turn 3: Follow-up after out_of_scope keeps Ga Đà Lạt topic from PostgreSQL history
        r3 = await post_turn(
            "Kiến trúc của nó có gì đặc biệt?",
            [PlaceQaDecision(route="knowledge"), vi_draft_2, CitationVerdict(supported=[True])],
        )
        self.assertEqual(r3.status_code, 200, r3.text)
        self.assertEqual(r3.json()["outcome"], "knowledge")
        self.assertEqual(rag_calls, 2)
        self.assertEqual(observed_poi_ids[-1], ("da-lat:poi:002",))

        async with self.test_sessionmaker() as db:
            messages = (
                await db.scalars(select(MessageModel).order_by(MessageModel.created_at))
            ).all()
        self.assertEqual(len(messages), 6)
        hello_user = messages[2]
        hello_assistant = messages[3]
        self.assertEqual(hello_user.metadata_json.get("outcome"), "out_of_scope")
        self.assertNotIn("poi_ids", hello_user.metadata_json)
        self.assertEqual(hello_assistant.metadata_json.get("outcome"), "out_of_scope")
        self.assertEqual(hello_assistant.citations_json, [])
