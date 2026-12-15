"""Unit tests for AssistantChatService and HTTP endpoints (D-29 Task 7)."""

import asyncio
import unittest
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from langchain_core.messages import BaseMessage
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.assistant_chat.contract import (
    AssistantRunRequest,
    AssistantTurnResult,
)
from src.app import app
from src.middlewares.auth_middleware import AuthenticatedUser
from src.modules.assistant_chat import assistant_chat_service as ac_mod
from src.modules.assistant_chat.assistant_chat_dependency import get_assistant_chat_service
from src.modules.assistant_chat.assistant_chat_dto import (
    AssistantRunResponse,
    AssistantSessionStateResponse,
    AssistantStepResponse,
)
from src.modules.assistant_chat.assistant_chat_service import AssistantChatService
from src.modules.conversation.message_dto import MessageResponse
from src.modules.memory_proposal.memory_proposal_service import PRIVATE_INPUT_PLACEHOLDER
from tests.auth_helpers import bearer_headers, use_synthetic_auth
from tests.test_conversation_api import _InMemoryConversationAsyncSession


def _auth_user(user_id: str = "user-a", jti: str = "jti-a") -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=user_id,
        role="user",
        jti=jti,
        expires_at=datetime.now(UTC),
    )


class _FakeGraph:
    def __init__(
        self,
        result: AssistantTurnResult | None = None,
        *,
        gate: asyncio.Event | None = None,
    ) -> None:
        self.result = result or AssistantTurnResult(
            status="completed",
            outcome="general_travel_advice",
            answer="Bạn nên mang áo khoác nhẹ và giấy tờ tùy thân.",
        )
        self.gate = gate
        self.calls: list[tuple[AssistantRunRequest, tuple[BaseMessage, ...]]] = []

    async def run(
        self,
        body: AssistantRunRequest,
        *,
        history: tuple[BaseMessage, ...] = (),
        on_stage: Any = None,
        language: str | None = None,
    ) -> AssistantTurnResult:
        self.calls.append((body, tuple(history)))
        if on_stage is not None:
            await on_stage("understanding", None)
        if self.gate is not None:
            await self.gate.wait()
        return self.result


async def _wait_settled(
    service: AssistantChatService,
    user: AuthenticatedUser,
    session_id: UUID,
    run_id: UUID,
    *,
    timeout: float = 3.0,
) -> AssistantRunResponse:
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        current = await service.get_run(user, session_id, run_id)
        if current.status != "running":
            return current
        if asyncio.get_running_loop().time() >= deadline:
            raise AssertionError(f"Run {run_id} did not settle within {timeout}s")
        await asyncio.sleep(0.01)


class AssistantChatServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        ac_mod.ASSISTANT_RUNS.clear()
        ac_mod.RESERVED.clear()
        self.db = _InMemoryConversationAsyncSession()
        self.trace_events: list[TraceEvent] = []
        self.addCleanup(ac_mod.ASSISTANT_RUNS.clear)
        self.addCleanup(ac_mod.RESERVED.clear)

    def _service(self, graph: _FakeGraph) -> AssistantChatService:
        @asynccontextmanager
        async def session_factory() -> AsyncIterator[AsyncSession]:
            yield cast(AsyncSession, self.db)

        @asynccontextmanager
        async def graph_factory(
            runtime: Any, destinations: Any, session: AsyncSession
        ) -> AsyncIterator[_FakeGraph]:
            yield graph

        def runtime_factory(
            *, context: AuthenticatedRunContext, session: Any, trace_sink: Any
        ) -> Any:
            return type(
                "_FakeRuntime",
                (),
                {"context": context, "trace_sink": trace_sink},
            )()

        def trace_sink_factory(db: AsyncSession, owner: str) -> Any:
            async def sink(event: TraceEvent) -> None:
                self.trace_events.append(event)

            return sink

        return AssistantChatService(
            cast(AsyncSession, self.db),
            session_factory=session_factory,
            graph_factory=graph_factory,
            runtime_factory=runtime_factory,
            trace_sink_factory=trace_sink_factory,
        )

    async def test_session_recovery_is_owner_scoped_and_does_not_replay(self) -> None:
        graph = _FakeGraph(
            AssistantTurnResult(status="completed", outcome="greeting", answer="Chào")
        )
        service = self._service(graph)
        owner = _auth_user()
        session = await service.create_session(owner, None)
        view = await service.get_session_state(owner, session.agent_session_id)
        self.assertIsNone(view.active_run)
        self.assertIsNone(view.selected_trip)
        self.assertEqual(view.agent_session_id, session.agent_session_id)
        with self.assertRaises(HTTPException) as caught:
            await service.get_session_state(_auth_user("other"), session.agent_session_id)
        self.assertEqual(caught.exception.status_code, 404)

    async def test_session_recovery_returns_existing_active_run(self) -> None:
        gate = asyncio.Event()
        service = self._service(_FakeGraph(gate=gate))
        owner = _auth_user()
        session = await service.create_session(owner, None)
        started = await service.start_run(
            owner,
            session.agent_session_id,
            AssistantRunRequest(
                content="Xin chào",
                client_turn_id="recover-turn-0001",
            ),
        )
        try:
            view = await service.get_session_state(owner, session.agent_session_id)
            self.assertIsNotNone(view.active_run)
            self.assertEqual(view.active_run.run_id, started.run_id)
        finally:
            gate.set()
            record = ac_mod.ASSISTANT_RUNS[started.run_id]
            if record.task:
                await record.task

    async def test_packing_without_city_reaches_graph_and_stays_visible(self) -> None:
        graph = _FakeGraph()
        service = self._service(graph)
        owner = _auth_user()
        session = await service.create_session(owner, None)
        text = "Tôi chưa chọn thành phố, giúp tôi chuẩn bị hành lý đi du lịch"
        run = await service.start_run(
            owner,
            session.agent_session_id,
            AssistantRunRequest(
                content=text,
                client_turn_id="packing-turn-0001",
            ),
        )
        record = ac_mod.ASSISTANT_RUNS[run.run_id]
        if record.task:
            await record.task
        settled = await service.get_run(owner, session.agent_session_id, run.run_id)
        self.assertEqual(settled.user_message.content, text)
        self.assertEqual(len(graph.calls), 1)
        self.assertEqual(graph.calls[0][0].content, text)

    async def test_recovery_does_not_expose_invalid_selected_trip(self) -> None:
        service = self._service(_FakeGraph())
        owner = _auth_user()
        session = await service.create_session(owner, None)
        trip_id = uuid4()
        row = await service._require_session(self.db, owner.user_id, session.agent_session_id)
        row.summary = ac_mod._dump_session_state({"selected_trip": {"trip_id": str(trip_id)}})
        await self.db.commit()
        for trip_owner, destination in (("other-owner", "da-lat"), (owner.user_id, "hue")):
            with self.subTest(owner=trip_owner, destination=destination):
                service._trip_verifier = AsyncMock(
                    return_value=SimpleNamespace(
                        trip_id=trip_id,
                        user_id=trip_owner,
                        destination_id=destination,
                        deleted_at=None,
                        expires_at=None,
                    )
                )
                view = await service.get_session_state(owner, session.agent_session_id)
                self.assertIsNone(view.selected_trip)

    async def test_retry_turn_and_other_owner_poll(self) -> None:
        owner_a = _auth_user("user-a")
        owner_b = _auth_user("user-b")
        graph = _FakeGraph(
            AssistantTurnResult(
                status="completed",
                outcome="greeting",
                answer="Chào bạn! Mình sẵn sàng hỗ trợ du lịch.",
            )
        )
        service = self._service(graph)
        session = await service.create_session(owner_a, "Chat tổng")
        req = AssistantRunRequest(
            content="Hello",
            language="vi",
            client_turn_id="turn-retry-0001",
        )

        started = await service.start_run(owner_a, session.agent_session_id, req)
        self.assertEqual(started.status, "running")
        self.assertIsNone(started.memory_suggestion)

        settled = await _wait_settled(service, owner_a, session.agent_session_id, started.run_id)
        self.assertEqual(settled.status, "completed")
        self.assertEqual(settled.outcome, "greeting")
        self.assertIsNotNone(settled.assistant_message)
        self.assertIsNone(settled.memory_suggestion)
        self.assertEqual(len(graph.calls), 1)

        # Replay with same client_turn_id & same payload while still in memory -> same run, no duplicate.
        replayed = await service.start_run(owner_a, session.agent_session_id, req)
        self.assertEqual(replayed.run_id, started.run_id)
        self.assertEqual(replayed.status, "completed")
        self.assertEqual(len(graph.calls), 1)
        self.assertEqual(len(self.db.committed_messages), 2)

        # Same client_turn_id with different payload -> 409 Conflict.
        with self.assertRaises(HTTPException) as conflict_in_mem:
            await service.start_run(
                owner_a,
                session.agent_session_id,
                AssistantRunRequest(
                    content="Câu hỏi khác",
                    language="vi",
                    client_turn_id="turn-retry-0001",
                ),
            )
        self.assertEqual(conflict_in_mem.exception.status_code, 409)

        # Other owner cannot poll, cancel, or start on user-a's session -> 404.
        with self.assertRaises(HTTPException) as other_poll:
            await service.get_run(owner_b, session.agent_session_id, started.run_id)
        self.assertEqual(other_poll.exception.status_code, 404)

        with self.assertRaises(HTTPException) as other_cancel:
            await service.cancel_run(owner_b, session.agent_session_id, started.run_id)
        self.assertEqual(other_cancel.exception.status_code, 404)

        with self.assertRaises(HTTPException) as other_start:
            await service.start_run(
                owner_b,
                session.agent_session_id,
                AssistantRunRequest(
                    content="Hello",
                    language="vi",
                    client_turn_id="turn-other-0001",
                ),
            )
        self.assertEqual(other_start.exception.status_code, 404)

        # Simulate worker restart: clear in-memory registry and replay same client_turn_id.
        ac_mod.ASSISTANT_RUNS.clear()
        replayed_after_restart = await service.start_run(owner_a, session.agent_session_id, req)
        self.assertEqual(replayed_after_restart.run_id, started.run_id)
        self.assertEqual(replayed_after_restart.status, "completed")
        self.assertEqual(replayed_after_restart.outcome, "greeting")
        self.assertEqual(len(self.db.committed_messages), 2)
        self.assertEqual(len(graph.calls), 1)

        # After restart, mismatched payload for same client_turn_id still returns 409.
        with self.assertRaises(HTTPException) as conflict_after_restart:
            await service.start_run(
                owner_a,
                session.agent_session_id,
                AssistantRunRequest(
                    content="Câu hỏi khác sau restart",
                    language="vi",
                    client_turn_id="turn-retry-0001",
                ),
            )
        self.assertEqual(conflict_after_restart.exception.status_code, 409)

    async def test_health_and_private_input_never_reaches_model_or_persisted_message(self) -> None:
        owner = _auth_user("user-privacy")
        graph = _FakeGraph(
            AssistantTurnResult(
                status="completed",
                outcome="general_travel_advice",
                answer="Khi đi du lịch, bạn nên mang theo áo khoác mỏng và giày thoải mái.",
            )
        )
        service = self._service(graph)
        session = await service.create_session(owner, "Chat riêng tư")

        # 1. Mixed health/private info + safe travel advice question.
        private_health = "Tôi bị tiểu đường và dị ứng hải sản nặng"
        private_email = "secret.person@example.com"
        mixed_input = (
            f"{private_health}. Email liên hệ {private_email}. Gợi ý chuẩn bị hành lý đi biển?"
        )

        run_mixed = await service.start_run(
            owner,
            session.agent_session_id,
            AssistantRunRequest(
                content=mixed_input,
                language="vi",
                client_turn_id="turn-priv-0001",
            ),
        )
        settled_mixed = await _wait_settled(
            service, owner, session.agent_session_id, run_mixed.run_id
        )
        self.assertEqual(settled_mixed.status, "completed")
        if settled_mixed.memory_suggestion is not None:
            self.assertEqual(settled_mixed.memory_suggestion.status, "needs_clarification")
            self.assertEqual(settled_mixed.memory_suggestion.proposals, ())
        self.assertEqual(len(graph.calls), 1)

        captured_model_text = (
            graph.calls[0][0].content + " " + " ".join(str(m.content) for m in graph.calls[0][1])
        )
        all_persisted = " ".join(
            f"{m.content} {m.metadata_json}" for m in self.db.committed_messages.values()
        )
        all_traces = " ".join(str(e.payload) for e in self.trace_events)

        for secret_snippet in ("tiểu đường", "dị ứng hải sản", private_email):
            self.assertNotIn(secret_snippet, captured_model_text)
            self.assertNotIn(secret_snippet, all_persisted)
            self.assertNotIn(secret_snippet, all_traces)
        self.assertTrue(settled_mixed.user_message.metadata_json.get("redacted"))

        # 2. Pure health input -> entire message redacted -> safe acknowledgement, model NOT called.
        pure_health = "Tôi bị dị ứng đậu phộng nghiêm trọng"
        run_pure = await service.start_run(
            owner,
            session.agent_session_id,
            AssistantRunRequest(
                content=pure_health,
                language="vi",
                client_turn_id="turn-priv-0002",
            ),
        )
        self.assertEqual(run_pure.status, "completed")
        self.assertIsNotNone(run_pure.assistant_message)
        # Sensitive allergy may be offered in RAM only (requires separate consent, 30-day TTL); never persisted.
        if run_pure.memory_suggestion is not None and run_pure.memory_suggestion.proposals:
            self.assertTrue(run_pure.memory_suggestion.proposals[0].requires_sensitive_consent)
            self.assertEqual(run_pure.memory_suggestion.proposals[0].retention_days, 30)
        # Model call count MUST remain 1 (pure health input never invoked model).
        self.assertEqual(len(graph.calls), 1)
        self.assertEqual(run_pure.user_message.content, PRIVATE_INPUT_PLACEHOLDER)
        self.assertTrue(run_pure.user_message.metadata_json.get("redacted"))

        all_persisted_after = " ".join(
            f"{m.content} {m.metadata_json}" for m in self.db.committed_messages.values()
        )
        self.assertNotIn("đậu phộng", all_persisted_after)
        self.assertNotIn("dị ứng", all_persisted_after)

        # 3. Subsequent turn must not receive raw private text in history either.
        run_next = await service.start_run(
            owner,
            session.agent_session_id,
            AssistantRunRequest(
                content="Cảm ơn bạn",
                language="vi",
                client_turn_id="turn-priv-0003",
            ),
        )
        await _wait_settled(service, owner, session.agent_session_id, run_next.run_id)
        self.assertEqual(len(graph.calls), 2)
        history_text = " ".join(str(m.content) for m in graph.calls[1][1])
        self.assertNotIn("tiểu đường", history_text)
        self.assertNotIn("đậu phộng", history_text)
        self.assertNotIn(private_email, history_text)

    async def test_concurrent_run_conflict_and_cancel(self) -> None:
        owner = _auth_user("user-cancel")
        gate = asyncio.Event()
        graph = _FakeGraph(gate=gate)
        service = self._service(graph)
        session = await service.create_session(owner, "Chat đang chạy")

        started = await service.start_run(
            owner,
            session.agent_session_id,
            AssistantRunRequest(
                content="Gợi ý hành lý",
                language="vi",
                client_turn_id="turn-live-0001",
            ),
        )
        self.assertEqual(started.status, "running")

        # Second active run in same session -> 409 Conflict.
        with self.assertRaises(HTTPException) as conflict:
            await service.start_run(
                owner,
                session.agent_session_id,
                AssistantRunRequest(
                    content="Câu hỏi thứ hai",
                    language="vi",
                    client_turn_id="turn-live-0002",
                ),
            )
        self.assertEqual(conflict.exception.status_code, 409)

        cancelled = await service.cancel_run(owner, session.agent_session_id, started.run_id)
        self.assertEqual(cancelled.status, "cancelled")
        gate.set()


class AssistantChatHttpRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.session_id = uuid4()
        self.run_id = uuid4()
        self.calls: list[tuple[str, Any]] = []
        now = datetime.now(UTC)

        def _sample(status: str = "running") -> AssistantRunResponse:
            return AssistantRunResponse(
                run_id=self.run_id,
                agent_session_id=self.session_id,
                status=status,  # type: ignore[arg-type]
                outcome="greeting" if status == "completed" else None,
                steps=[AssistantStepResponse(stage="queued", started_at=now)],
                user_message=MessageResponse(
                    message_id=uuid4(),
                    agent_session_id=self.session_id,
                    role="user",
                    content="Hello",
                    created_at=now,
                ),
            )

        calls = self.calls

        class _StubService:
            async def get_session_state(self, user, session_id):
                calls.append(("get_session_state", (user.user_id, session_id)))
                return AssistantSessionStateResponse(agent_session_id=session_id)

            async def start_run(
                self, user: AuthenticatedUser, session_id: UUID, body: AssistantRunRequest
            ) -> AssistantRunResponse:
                calls.append(("start_run", (user.user_id, session_id, body)))
                return _sample("running")

            async def get_run(
                self, user: AuthenticatedUser, session_id: UUID, run_id: UUID
            ) -> AssistantRunResponse:
                calls.append(("get_run", (user.user_id, session_id, run_id)))
                return _sample("completed")

            async def cancel_run(
                self, user: AuthenticatedUser, session_id: UUID, run_id: UUID
            ) -> AssistantRunResponse:
                calls.append(("cancel_run", (user.user_id, session_id, run_id)))
                return _sample("cancelled")

        app.dependency_overrides[get_assistant_chat_service] = lambda: _StubService()
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)
        self.headers = bearer_headers("user-a")

    def test_routes_require_auth(self) -> None:
        app.dependency_overrides.clear()
        base = f"/api/assistant-chat/sessions/{self.session_id}/runs"
        for method, url in (
            ("POST", base),
            ("GET", f"/api/assistant-chat/sessions/{self.session_id}"),
            ("GET", f"{base}/{self.run_id}"),
            ("POST", f"{base}/{self.run_id}/cancel"),
        ):
            with self.subTest(method=method, url=url):
                resp = self.client.request(method, url, json={})
                self.assertEqual(resp.status_code, 401)
                self.assertEqual(set(resp.json()), {"path", "timestamp", "detail"})

    def test_session_recovery_route_returns_public_state(self) -> None:
        response = self.client.get(
            f"/api/assistant-chat/sessions/{self.session_id}", headers=self.headers
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "agent_session_id": str(self.session_id),
                "selected_trip": None,
                "active_run": None,
            },
        )
        self.assertEqual(self.calls, [("get_session_state", ("user-a", self.session_id))])

    def test_start_poll_cancel_and_validation(self) -> None:
        base = f"/api/assistant-chat/sessions/{self.session_id}/runs"
        started = self.client.post(
            base,
            json={"content": "  Hello  ", "language": "auto", "client_turn_id": "turn-http-0001"},
            headers=self.headers,
        )
        self.assertEqual(started.status_code, 202, started.text)
        self.assertEqual(started.json()["status"], "running")

        polled = self.client.get(f"{base}/{self.run_id}", headers=self.headers)
        self.assertEqual(polled.status_code, 200, polled.text)
        self.assertEqual(polled.json()["outcome"], "greeting")

        cancelled = self.client.post(f"{base}/{self.run_id}/cancel", headers=self.headers)
        self.assertEqual(cancelled.status_code, 200, cancelled.text)
        self.assertEqual(cancelled.json()["status"], "cancelled")

        # Invalid payloads return 422 envelope (extra field, blank content, >1000 chars, short turn id).
        for bad_payload in (
            {"content": "   ", "client_turn_id": "turn-http-0002"},
            {"content": "x" * 1001, "client_turn_id": "turn-http-0002"},
            {"content": "Hello", "client_turn_id": "short"},
            {"content": "Hello", "client_turn_id": "turn-http-0002", "user_id": "spoof"},
        ):
            with self.subTest(payload=bad_payload):
                resp = self.client.post(base, json=bad_payload, headers=self.headers)
                self.assertEqual(resp.status_code, 422)
                self.assertEqual(set(resp.json()), {"path", "timestamp", "detail"})


if __name__ == "__main__":
    unittest.main()
