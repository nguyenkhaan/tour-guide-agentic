"""Offline unit tests for D-29 assistant_chat session kind, actor permissions, and trace scope."""

import unittest
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import cast
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.booking.tools import BookingToolSet
from src.agentic.tools.memory.tools import MemoryToolSet
from src.agentic.tools.registry import REVIEWER_ACTORS, AgentToolRegistry
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.app import app
from src.core.migrations import split_sql_statements
from src.db import get_db
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.modules.assistant_chat.assistant_chat_service import AssistantChatService
from src.modules.booking.booking_service import BookingService
from src.modules.mocks.mock_booking import mock_booking_gateway
from src.services.destination_registry import DestinationRegistry
from tests.auth_helpers import make_access_token, use_synthetic_auth
from tests.test_conversation_api import _InMemoryConversationAsyncSession

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"


def _auth_user(user_id: str = "user-a") -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=user_id,
        role="user",
        jti="synthetic-jti-task2",
        expires_at=datetime.now(UTC),
    )


class AssistantChatSessionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.db = _InMemoryConversationAsyncSession()

        async def _override_db() -> AsyncIterator[AsyncSession]:
            yield cast(AsyncSession, self.db)

        app.dependency_overrides[get_db] = _override_db
        self.addCleanup(app.dependency_overrides.pop, get_db, None)
        self.client = TestClient(app)

    def _headers(self, user_id: str = "user-a") -> dict[str, str]:
        return {"Authorization": f"Bearer {make_access_token(user_id)}"}

    async def test_assistant_session_is_unpinned(self) -> None:
        service = AssistantChatService(cast(AsyncSession, self.db))
        response = await service.create_session(_auth_user("user-a"), "Lên kế hoạch du lịch")

        self.assertEqual(response.kind, "assistant_chat")
        self.assertIsNone(response.trip_id)
        self.assertIsNone(response.destination_id)
        self.assertEqual(response.status, "active")
        self.assertEqual(response.title, "Lên kế hoạch du lịch")
        self.assertIsNone(response.summary)

        # HTTP entry point: only accepts optional title, rejects extra fields with 422.
        created = self.client.post(
            "/api/assistant-chat/sessions",
            json={"title": "Hỏi du lịch user@example.com"},
            headers=self._headers("user-a"),
        )
        self.assertEqual(created.status_code, 201)
        body = created.json()
        self.assertEqual(body["kind"], "assistant_chat")
        self.assertIsNone(body["trip_id"])
        self.assertIsNone(body["destination_id"])
        self.assertNotIn("user@example.com", body["title"])

        # Empty body with default title is valid.
        empty = self.client.post(
            "/api/assistant-chat/sessions",
            json={},
            headers=self._headers("user-a"),
        )
        self.assertEqual(empty.status_code, 201)
        self.assertEqual(empty.json()["kind"], "assistant_chat")
        self.assertIsNone(empty.json()["trip_id"])
        self.assertIsNone(empty.json()["destination_id"])

        # Missing auth returns 401 with D-17 error envelope.
        unauth = self.client.post("/api/assistant-chat/sessions", json={})
        self.assertEqual(unauth.status_code, 401)
        self.assertEqual(set(unauth.json()), {"path", "timestamp", "detail"})

        # Extra fields (kind, destination_id, trip_id, user_id) are rejected with 422.
        for extra_payload in (
            {"kind": "place_qa"},
            {"destination_id": "da-lat"},
            {"trip_id": str(uuid4())},
            {"user_id": "user-b"},
            {"title": "   "},
        ):
            with self.subTest(payload=extra_payload):
                rejected = self.client.post(
                    "/api/assistant-chat/sessions",
                    json=extra_payload,
                    headers=self._headers("user-a"),
                )
                self.assertEqual(rejected.status_code, 422)
                self.assertEqual(set(rejected.json()), {"path", "timestamp", "detail"})

    async def test_cannot_patch_kind_or_trip(self) -> None:
        service = AssistantChatService(cast(AsyncSession, self.db))
        created = await service.create_session(_auth_user("user-a"), "Chat du lịch")
        session_id = created.agent_session_id

        for forbidden_patch in (
            {"kind": "place_qa"},
            {"kind": "trip_companion"},
            {"trip_id": str(uuid4())},
            {"destination_id": "da-lat"},
            {"summary": "client-forged-compaction"},
        ):
            with self.subTest(payload=forbidden_patch):
                resp = self.client.patch(
                    f"/api/agent-sessions/{session_id}",
                    json=forbidden_patch,
                    headers=self._headers("user-a"),
                )
                self.assertEqual(resp.status_code, 422)
                self.assertEqual(set(resp.json()), {"path", "timestamp", "detail"})

        # Generic place_qa message endpoint must reject assistant_chat sessions.
        generic_msg = self.client.post(
            f"/api/agent-sessions/{session_id}/messages",
            json={"role": "user", "content": "Hello"},
            headers=self._headers("user-a"),
        )
        self.assertEqual(generic_msg.status_code, 404)

        # Valid PATCH (title/archive) keeps kind and NULL bindings intact.
        renamed = self.client.patch(
            f"/api/agent-sessions/{session_id}",
            json={"title": "Chuyến đi tháng 12", "status": "archived"},
            headers=self._headers("user-a"),
        )
        self.assertEqual(renamed.status_code, 200)
        patched = renamed.json()
        self.assertEqual(patched["kind"], "assistant_chat")
        self.assertIsNone(patched["trip_id"])
        self.assertIsNone(patched["destination_id"])
        self.assertEqual(patched["status"], "archived")
        self.assertEqual(patched["title"], "Chuyến đi tháng 12")

        stored = self.db.committed_sessions[session_id]
        self.assertEqual(stored.kind, "assistant_chat")
        self.assertIsNone(stored.trip_id)
        self.assertIsNone(stored.destination_id)

    async def test_reviewers_keep_read_only(self) -> None:
        mock_session = MagicMock(spec=AsyncSession)
        booking_tools = BookingToolSet(BookingService(mock_session, mock_booking_gateway))
        memory_service = MagicMock()
        memory_tools = MemoryToolSet(memory_service)
        registry = AgentToolRegistry(
            DestinationRegistry(),
            AsyncMock(),
            AsyncMock(),
            session=mock_session,
            booking=booking_tools,
            memory=memory_tools,
        )
        forbidden_write_tools = {
            "memory_write",
            "hold_booking",
            "confirm_booking",
            "cancel_booking",
            "search_availability",
        }
        for actor in REVIEWER_ACTORS:
            context = AuthenticatedRunContext(
                user_id="user-a",
                trip_id=uuid4(),
                destination_id="da-lat",
                actor=actor,  # type: ignore[arg-type]
            )
            tool_names = {tool.name for tool in registry.for_context(context)}
            with self.subTest(actor=actor):
                self.assertFalse(tool_names & forbidden_write_tools)
                for write_tool in ("memory_write", "confirm_booking", "hold_booking"):
                    with self.assertRaises(ToolError) as denied:
                        registry.require(write_tool, context)
                    self.assertEqual(denied.exception.code, "permission_denied")

        # assistant_chat with a verified destination also has no commit/booking/memory_write tools.
        assistant_scoped = AuthenticatedRunContext(
            user_id="user-a",
            agent_session_id=uuid4(),
            trip_id=None,
            destination_id="da-lat",
            actor="assistant_chat",
        )
        assistant_tools = {tool.name for tool in registry.for_context(assistant_scoped)}
        self.assertFalse(assistant_tools & forbidden_write_tools)
        self.assertNotIn("validate_itinerary_candidate", assistant_tools)
        self.assertIn("search_poi", assistant_tools)
        self.assertIn("get_poi", assistant_tools)
        for write_tool in ("memory_write", "confirm_booking", "cancel_booking", "hold_booking"):
            with self.assertRaises(ToolError) as denied:
                registry.require(write_tool, assistant_scoped)
            self.assertEqual(denied.exception.code, "permission_denied")

    async def test_null_scope_cannot_call_destination_tool(self) -> None:
        scoped_tool = AsyncMock()
        weather_tool = AsyncMock()
        travel_tool = AsyncMock()
        knowledge_tool = MagicMock()
        registry = AgentToolRegistry(
            DestinationRegistry(),
            scoped_tool,
            weather_tool,
            knowledge=knowledge_tool,
            travel=travel_tool,
            session=MagicMock(spec=AsyncSession),
        )
        null_context = AuthenticatedRunContext(
            user_id="user-a",
            agent_session_id=uuid4(),
            trip_id=None,
            destination_id=None,
            actor="assistant_chat",
        )
        self.assertEqual(registry.for_context(null_context), ())

        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        trace = TraceRecorder(null_context, sink)

        for tool_name, args in (
            ("search_poi", {"query": "chợ"}),
            ("get_poi", {"poi_id": "da-lat:poi:001"}),
            ("get_weather_forecast", {"date": "2026-12-20"}),
            (
                "get_travel_time",
                {"from_poi_id": "da-lat:poi:001", "to_poi_id": "da-lat:poi:002", "mode": "walking"},
            ),
            ("retrieve_knowledge", {"query": "Lịch sử Đà Lạt"}),
            ("get_trip_context", {}),
        ):
            with self.subTest(tool=tool_name):
                with self.assertRaises(ToolError) as raised:
                    await registry.invoke(
                        tool_name,
                        args,
                        context=null_context,
                        trace=trace,
                        node="assistant_chat",
                    )
                self.assertEqual(raised.exception.code, "permission_denied")

        scoped_tool.assert_not_called()
        weather_tool.assert_not_called()
        travel_tool.assert_not_called()
        knowledge_tool.bind.assert_not_called()
        self.assertTrue(events)
        self.assertTrue(all(ev.event_type == "guardrail" for ev in events))
        self.assertTrue(all(ev.trip_id is None and ev.destination_id is None for ev in events))
        self.assertTrue(all(ev.payload.code == "permission_denied" for ev in events))

        # Other actors must NOT gain null-destination orchestration permission.
        for actor in ("planner", "trip_companion", "local_reviewer"):
            other_null = AuthenticatedRunContext(
                user_id="user-a",
                trip_id=None,
                destination_id=None,
                actor=actor,  # type: ignore[arg-type]
            )
            with self.subTest(actor=actor):
                with self.assertRaises(ToolError) as raised:
                    registry.for_context(other_null)
                self.assertEqual(raised.exception.code, "invalid_data")

        # Social/general orchestration traces allow trip_id=None and destination_id=None.
        social_events: list[TraceEvent] = []

        async def social_sink(event: TraceEvent) -> None:
            social_events.append(event)

        social_trace = TraceRecorder(null_context, social_sink)
        await social_trace.record(
            node="assistant_chat",
            event_type="workflow_step",
            started=perf_counter(),
            status="success",
            metadata={"decision": "greeting"},
        )
        self.assertEqual(len(social_events), 1)
        self.assertIsNone(social_events[0].trip_id)
        self.assertIsNone(social_events[0].destination_id)

        # Data-query tool_call traces must require a real destination_id.
        with self.assertRaises(ToolError) as trace_denied:
            await social_trace.record(
                node="assistant_chat",
                event_type="tool_call",
                started=perf_counter(),
                status="success",
                metadata={"tool_name": "search_poi", "permission": "read"},
            )
        self.assertEqual(trace_denied.exception.code, "permission_denied")

    def test_migration_0013_sql_and_orm_constraints_offline(self) -> None:
        up_file = MIGRATIONS_DIR / "0013_assistant_chat_session_kind.sql"
        down_file = MIGRATIONS_DIR / "0013_assistant_chat_session_kind.down.sql"
        self.assertTrue(up_file.is_file())
        self.assertTrue(down_file.is_file())

        up_sql = up_file.read_text(encoding="utf-8")
        self.assertIn("ck_agent_sessions_kind", up_sql)
        self.assertIn("'assistant_chat'", up_sql)
        self.assertIn("ck_agent_sessions_assistant_no_trip", up_sql)
        self.assertIn("trip_id IS NULL AND destination_id IS NULL", up_sql)

        down_stmts = split_sql_statements(down_file.read_text(encoding="utf-8"))
        self.assertIn("kind = 'assistant_chat'", down_stmts[0])
        self.assertIn("RAISE EXCEPTION", down_stmts[0])
        self.assertNotIn(
            "DELETE FROM agent_sessions", down_file.read_text(encoding="utf-8").upper()
        )

        constraint_names = {
            getattr(item, "name", None) for item in AgentSessionModel.__table_args__
        }
        self.assertIn("ck_agent_sessions_kind", constraint_names)
        self.assertIn("ck_agent_sessions_assistant_no_trip", constraint_names)
        self.assertIn("ck_agent_sessions_companion_trip", constraint_names)
        self.assertIn("uq_agent_sessions_trip_companion_active", constraint_names)


if __name__ == "__main__":
    unittest.main()
