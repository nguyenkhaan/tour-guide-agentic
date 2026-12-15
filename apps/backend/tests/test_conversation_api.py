import base64
import json
import unittest
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from operator import and_, eq, gt, lt, or_
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.sql import operators
from sqlalchemy.sql.elements import BinaryExpression, BooleanClauseList, Grouping, UnaryExpression

from src.app import app
from src.db import get_db
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.models.trip_states import TripStateModel
from src.modules.conversation.conversation_dto import (
    AgentSessionPageResponse,
    AgentSessionResponse,
    CreateAgentSessionRequest,
    CreateMessageRequest,
    MessagePageResponse,
    MessageResponse,
    UpdateAgentSessionRequest,
)
from src.modules.conversation.conversation_service import ConversationService, redact_sensitive_text
from tests.auth_helpers import make_access_token, use_synthetic_auth

BACKEND_ROOT = Path(__file__).resolve().parents[1]
MOBILE_ROOT = BACKEND_ROOT.parent / "mobile"


def _clone_session(row: AgentSessionModel) -> AgentSessionModel:
    return AgentSessionModel(
        agent_session_id=row.agent_session_id,
        user_id=row.user_id,
        destination_id=row.destination_id,
        trip_id=row.trip_id,
        kind=getattr(row, "kind", None) or "place_qa",
        title=row.title,
        summary=row.summary,
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
        archived_at=row.archived_at,
    )


def _clone_message(row: MessageModel) -> MessageModel:
    return MessageModel(
        message_id=row.message_id,
        agent_session_id=row.agent_session_id,
        user_id=row.user_id,
        role=row.role,
        content=row.content,
        citations_json=list(row.citations_json or []),
        metadata_json=dict(row.metadata_json or {}),
        run_id=row.run_id,
        created_at=row.created_at,
    )


def _clone_trip(row: TripStateModel) -> TripStateModel:
    return TripStateModel(
        trip_id=row.trip_id,
        user_id=row.user_id,
        destination_id=row.destination_id,
        requested_destination=row.requested_destination,
        title=row.title,
        start_date=row.start_date,
        end_date=row.end_date,
        status=row.status,
        version=row.version,
        state_json=dict(row.state_json or {}),
        created_at=row.created_at,
        updated_at=row.updated_at,
        deleted_at=row.deleted_at,
        expires_at=row.expires_at,
    )


def _eval_clause(clause: Any, row: Any) -> bool:
    if clause is None:
        return True
    if isinstance(clause, Grouping):
        return _eval_clause(clause.element, row)
    if isinstance(clause, BooleanClauseList):
        if clause.operator is and_:
            return all(_eval_clause(c, row) for c in clause.clauses)
        if clause.operator is or_:
            return any(_eval_clause(c, row) for c in clause.clauses)
        raise NotImplementedError(f"Unsupported BooleanClauseList operator: {clause.operator}")
    if isinstance(clause, BinaryExpression):
        col_name = clause.left.key
        actual = getattr(row, col_name)
        expected = clause.right.value
        if clause.operator is eq:
            return bool(actual == expected)
        if clause.operator is lt:
            return bool(actual < expected)
        if clause.operator is gt:
            return bool(actual > expected)
        raise NotImplementedError(f"Unsupported BinaryExpression operator: {clause.operator}")
    raise NotImplementedError(f"Unsupported clause node: {type(clause)}")


class _ScalarCollection:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)


class _ExecuteResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalar_one_or_none(self) -> Any | None:
        return self._rows[0] if self._rows else None

    def scalars(self) -> _ScalarCollection:
        return _ScalarCollection(self._rows)


class _InMemoryConversationAsyncSession:
    """In-memory AsyncSession double executing real SQLAlchemy Select ASTs and staging commits."""

    def __init__(self) -> None:
        self.committed_sessions: dict[UUID, AgentSessionModel] = {}
        self.committed_messages: dict[UUID, MessageModel] = {}
        self.committed_trips: dict[UUID, TripStateModel] = {}
        self.working_sessions: dict[UUID, AgentSessionModel] | None = None
        self.working_messages: dict[UUID, MessageModel] | None = None
        self.rollback_calls = 0
        self.commit_calls = 0
        self.fail_on_flush: Exception | None = None
        self.fail_on_commit: Exception | None = None

    def _ensure_working(self) -> tuple[dict[UUID, AgentSessionModel], dict[UUID, MessageModel]]:
        if self.working_sessions is None:
            self.working_sessions = {
                sid: _clone_session(row) for sid, row in self.committed_sessions.items()
            }
        if self.working_messages is None:
            self.working_messages = {
                mid: _clone_message(row) for mid, row in self.committed_messages.items()
            }
        return self.working_sessions, self.working_messages

    async def execute(self, statement: Any) -> _ExecuteResult:
        sessions, messages = self._ensure_working()
        table_name = statement.get_final_froms()[0].name
        if table_name == "agent_sessions":
            rows: list[Any] = list(sessions.values())
        elif table_name == "messages":
            rows = list(messages.values())
        else:
            raise NotImplementedError(f"Unexpected table in test double: {table_name}")

        where = getattr(statement, "whereclause", None)
        rows = [row for row in rows if _eval_clause(where, row)]

        order_clauses = getattr(statement, "_order_by_clauses", ())
        for ob in reversed(order_clauses):
            if isinstance(ob, UnaryExpression):
                col_key = ob.element.key
                reverse = ob.modifier is operators.desc_op
                rows.sort(key=lambda r, k=col_key: getattr(r, k), reverse=reverse)

        limit = getattr(statement, "_limit", None)
        if limit is not None:
            rows = rows[:limit]
        return _ExecuteResult(rows)

    def add(self, row: Any) -> None:
        sessions, messages = self._ensure_working()
        if isinstance(row, AgentSessionModel):
            sessions[row.agent_session_id] = row
        elif isinstance(row, MessageModel):
            messages[row.message_id] = row
        elif isinstance(row, TripStateModel):
            self.committed_trips[row.trip_id] = _clone_trip(row)
        else:
            raise TypeError(f"Unsupported model {type(row)}")

    async def delete(self, row: Any) -> None:
        sessions, messages = self._ensure_working()
        if isinstance(row, AgentSessionModel):
            sessions.pop(row.agent_session_id, None)
            # Simulate DB FK ON DELETE CASCADE on messages (while trip_states remain untouched).
            cascade_ids = [
                mid for mid, msg in messages.items() if msg.agent_session_id == row.agent_session_id
            ]
            for mid in cascade_ids:
                messages.pop(mid, None)
        else:
            raise TypeError(f"Unsupported delete {type(row)}")

    async def flush(self) -> None:
        if self.fail_on_flush is not None:
            exc = self.fail_on_flush
            self.fail_on_flush = None
            raise exc

    async def commit(self) -> None:
        self.commit_calls += 1
        if self.fail_on_commit is not None:
            exc = self.fail_on_commit
            self.fail_on_commit = None
            raise exc
        if self.working_sessions is not None:
            self.committed_sessions = {
                sid: _clone_session(row) for sid, row in self.working_sessions.items()
            }
            self.working_sessions = None
        if self.working_messages is not None:
            self.committed_messages = {
                mid: _clone_message(row) for mid, row in self.working_messages.items()
            }
            self.working_messages = None

    async def rollback(self) -> None:
        self.rollback_calls += 1
        self.working_sessions = None
        self.working_messages = None

    async def close(self) -> None:
        self.working_sessions = None
        self.working_messages = None


class ConversationRedactionTests(unittest.TestCase):
    def test_labeled_exact_coordinates_are_redacted(self) -> None:
        cases = (
            ("lat=10.123456 lon=100.654321", ("10.123456", "100.654321")),
            ("lat 10.223456 lon 100.754321", ("10.223456", "100.754321")),
            ("lat 10.123456, long 100.654321", ("10.123456", "100.654321")),
            ("latitude: 10.323456, longitude: 100.854321", ("10.323456", "100.854321")),
            ("latitude: 10.423456", ("10.423456",)),
            ("lat 10.523456", ("10.523456",)),
            ("lon=100.954321", ("100.954321",)),
            ("lng: 101.054321", ("101.054321",)),
            ("long 100.654321", ("100.654321",)),
            ("long=100.654321", ("100.654321",)),
            ("long 101.154321", ("101.154321",)),
            ("longitude=101.254321", ("101.254321",)),
            ("geo:10.623456,101.354321", ("10.623456", "101.354321")),
        )

        for content, coordinates in cases:
            with self.subTest(content=content):
                redacted = redact_sensitive_text(content)
                self.assertIn("[REDACTED]", redacted)
                for coordinate in coordinates:
                    self.assertNotIn(coordinate, redacted)

    def test_non_coordinate_numbers_and_prose_are_preserved(self) -> None:
        content = "We drove 12.5 km using v1.2, paid 250000 VND on 2026-12-14 at 10:30."

        self.assertEqual(redact_sensitive_text(content), content)

    def test_ambiguous_long_prose_is_preserved(self) -> None:
        for content in (
            "I have a long 10 day trip.",
            "It was a long 12 hour flight.",
            "long 10.5 hike",
        ):
            with self.subTest(content=content):
                self.assertEqual(redact_sensitive_text(content), content)


class ConversationDtoAndOpenApiTests(unittest.TestCase):
    def test_session_and_message_dtos_enforce_contracts(self) -> None:
        now = datetime.now(UTC)
        sid = uuid4()
        mid = uuid4()

        req = CreateAgentSessionRequest(destination_id="da-lat", title="Da Lat Trip")
        self.assertEqual(req.destination_id, "da-lat")

        for bad_session in (
            {"destination_id": "bangkok"},
            {"destination_id": ""},
            {"title": "   "},
            {"title": "x" * 256},
            {"user_id": "user-a", "destination_id": "da-lat"},
        ):
            with self.subTest(bad_session=bad_session), self.assertRaises(ValidationError):
                CreateAgentSessionRequest.model_validate(bad_session)

        for bad_update in (
            {"status": "deleted"},
            {"title": ""},
            {"user_id": "user-b"},
        ):
            with self.subTest(bad_update=bad_update), self.assertRaises(ValidationError):
                UpdateAgentSessionRequest.model_validate(bad_update)

        for bad_msg in (
            {"content": ""},
            {"content": "   "},
            {"content": "hi", "role": "moderator"},
            {"content": "hi", "role": "assistant"},
            {"content": "hi", "role": "system"},
            {"content": "hi", "role": "tool"},
            {"content": "hi", "user_id": "user-a"},
        ):
            with self.subTest(bad_msg=bad_msg), self.assertRaises(ValidationError):
                CreateMessageRequest.model_validate(bad_msg)

        session_resp = AgentSessionResponse(
            agent_session_id=sid,
            destination_id="nha-trang",
            status="active",
            created_at=now,
            updated_at=now,
        )
        self.assertNotIn("user_id", session_resp.model_dump())

        session_page = AgentSessionPageResponse(
            items=[session_resp], next_cursor=None, has_more=False
        )
        self.assertEqual(len(session_page.items), 1)

        msg_resp = MessageResponse(
            message_id=mid,
            agent_session_id=sid,
            role="user",
            content="Xin chao",
            created_at=now,
        )
        self.assertNotIn("user_id", msg_resp.model_dump())

        msg_page = MessagePageResponse(items=[msg_resp], next_cursor=None, has_more=False)
        self.assertEqual(len(msg_page.items), 1)

    def test_conversation_routes_and_mobile_openapi_contract_stay_synced(self) -> None:
        live_schema = app.openapi()
        paths = live_schema["paths"]
        expected_ops = [
            ("/api/agent-sessions", "post", "201", "AgentSessionResponse"),
            ("/api/agent-sessions", "get", "200", "AgentSessionPageResponse"),
            ("/api/agent-sessions/{agent_session_id}", "get", "200", "AgentSessionResponse"),
            ("/api/agent-sessions/{agent_session_id}", "patch", "200", "AgentSessionResponse"),
            ("/api/agent-sessions/{agent_session_id}/messages", "post", "201", "MessageResponse"),
            (
                "/api/agent-sessions/{agent_session_id}/messages",
                "get",
                "200",
                "MessagePageResponse",
            ),
            (
                "/api/agent-sessions/{agent_session_id}/plan-state",
                "get",
                "200",
                "SessionPlanStateResponse",
            ),
        ]
        for path, method, ok_code, resp_schema in expected_ops:
            with self.subTest(path=path, method=method):
                op = paths[path][method]
                self.assertTrue(op["security"])
                ref = op["responses"][ok_code]["content"]["application/json"]["schema"]["$ref"]
                self.assertEqual(ref.rsplit("/", 1)[-1], resp_schema)
                for err_code in ("401", "404", "409", "422", "503"):
                    self.assertIn(err_code, op["responses"])

        delete_op = paths["/api/agent-sessions/{agent_session_id}"]["delete"]
        self.assertTrue(delete_op["security"])
        self.assertIn("204", delete_op["responses"])

        mobile_openapi_text = (MOBILE_ROOT / "openapi.json").read_text(encoding="utf-8")
        self.assertNotIn("<<<<<<<", mobile_openapi_text)
        self.assertNotIn(">>>>>>>", mobile_openapi_text)
        mobile_openapi = json.loads(mobile_openapi_text)
        for path in (
            "/api/agent-sessions",
            "/api/agent-sessions/{agent_session_id}",
            "/api/agent-sessions/{agent_session_id}/messages",
            "/api/agent-sessions/{agent_session_id}/plan-state",
            "/api/trips",
            "/api/trips/{trip_id}",
            "/api/trips/{trip_id}/alerts",
            "/api/trips/{trip_id}/alerts/{trip_alert_id}/resolve",
            "/api/trips/{trip_id}/summary",
        ):
            self.assertIn(path, mobile_openapi["paths"])

        generated_ts = (MOBILE_ROOT / "src/api/generated/schema.ts").read_text(encoding="utf-8")
        self.assertNotIn("<<<<<<<", generated_ts)
        self.assertNotIn(">>>>>>>", generated_ts)
        self.assertIn('"/api/agent-sessions"', generated_ts)
        self.assertIn('"/api/agent-sessions/{agent_session_id}"', generated_ts)
        self.assertIn('"/api/agent-sessions/{agent_session_id}/messages"', generated_ts)
        self.assertIn('"/api/trips"', generated_ts)
        self.assertIn("AgentSessionPageResponse", generated_ts)
        self.assertIn("MessagePageResponse", generated_ts)


class ConversationApiHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.fake_db = _InMemoryConversationAsyncSession()

        async def _override_get_db() -> AsyncIterator[Any]:
            try:
                yield self.fake_db
            except Exception:
                await self.fake_db.rollback()
                raise
            finally:
                await self.fake_db.close()

        app.dependency_overrides[get_db] = _override_get_db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.pop(get_db, None)

    def _headers(self, subject: str) -> dict[str, str]:
        token = make_access_token(subject)
        return {"Authorization": f"Bearer {token}"}

    def test_all_conversation_endpoints_require_authentication(self) -> None:
        sid = uuid4()
        calls = [
            ("POST", "/api/agent-sessions", {"destination_id": "da-lat"}),
            ("GET", "/api/agent-sessions", None),
            ("GET", f"/api/agent-sessions/{sid}", None),
            ("PATCH", f"/api/agent-sessions/{sid}", {"title": "New"}),
            ("DELETE", f"/api/agent-sessions/{sid}", None),
            ("POST", f"/api/agent-sessions/{sid}/messages", {"content": "Hello"}),
            ("GET", f"/api/agent-sessions/{sid}/messages", None),
        ]
        for method, url, payload in calls:
            with self.subTest(method=method, url=url):
                resp = self.client.request(method, url, json=payload)
                self.assertEqual(resp.status_code, 401)
                self.assertEqual(set(resp.json()), {"path", "timestamp", "detail"})

                bad_auth = self.client.request(
                    method,
                    url,
                    headers={"Authorization": "Bearer invalid.jwt.token"},
                    json=payload,
                )
                self.assertEqual(bad_auth.status_code, 401)
                self.assertEqual(set(bad_auth.json()), {"path", "timestamp", "detail"})

    def test_create_list_detail_archive_and_delete_session_lifecycle(self) -> None:
        headers_a = self._headers("user_a")
        headers_b = self._headers("user_b")

        # Create Da Lat session
        created = self.client.post(
            "/api/agent-sessions",
            headers=headers_a,
            json={"destination_id": "da-lat", "title": "Chuyến đi Đà Lạt"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        body = created.json()
        sid = body["agent_session_id"]
        UUID(sid)
        self.assertEqual(body["destination_id"], "da-lat")
        self.assertEqual(body["title"], "Chuyến đi Đà Lạt")
        self.assertEqual(body["status"], "active")
        self.assertIsNone(body["archived_at"])
        self.assertNotIn("user_id", body)

        # Create Nha Trang and destination-less sessions
        created_nt = self.client.post(
            "/api/agent-sessions",
            headers=headers_a,
            json={"destination_id": "nha-trang"},
        )
        self.assertEqual(created_nt.status_code, 201)
        created_null = self.client.post("/api/agent-sessions", headers=headers_a, json={})
        self.assertEqual(created_null.status_code, 201)
        self.assertIsNone(created_null.json()["destination_id"])

        # Unsupported destination rejected with 422
        bad_dest = self.client.post(
            "/api/agent-sessions",
            headers=headers_a,
            json={"destination_id": "bangkok", "title": "Trip"},
        )
        self.assertEqual(bad_dest.status_code, 422)
        self.assertEqual(set(bad_dest.json()), {"path", "timestamp", "detail"})

        # Create session for user_b to ensure strict owner scoping
        created_b = self.client.post(
            "/api/agent-sessions",
            headers=headers_b,
            json={"destination_id": "da-lat", "title": "User B secret"},
        )
        self.assertEqual(created_b.status_code, 201)

        # User A lists sessions: sees only User A's 3 sessions
        listed_a = self.client.get("/api/agent-sessions?limit=10", headers=headers_a)
        self.assertEqual(listed_a.status_code, 200)
        listed_a_json = listed_a.json()
        self.assertEqual(len(listed_a_json["items"]), 3)
        self.assertFalse(listed_a_json["has_more"])
        self.assertIsNone(listed_a_json["next_cursor"])
        returned_ids = {item["agent_session_id"] for item in listed_a_json["items"]}
        self.assertNotIn(created_b.json()["agent_session_id"], returned_ids)

        # Filter by destination_id and invalid destination_id filter
        filtered_nt = self.client.get(
            "/api/agent-sessions?destination_id=nha-trang", headers=headers_a
        )
        self.assertEqual(filtered_nt.status_code, 200)
        self.assertEqual(len(filtered_nt.json()["items"]), 1)
        self.assertEqual(
            filtered_nt.json()["items"][0]["agent_session_id"],
            created_nt.json()["agent_session_id"],
        )

        bad_filter = self.client.get(
            "/api/agent-sessions?destination_id=bangkok", headers=headers_a
        )
        self.assertEqual(bad_filter.status_code, 422)

        # Owner GET detail -> 200; Cross-user GET detail -> 404 (not 403!)
        detail_a = self.client.get(f"/api/agent-sessions/{sid}", headers=headers_a)
        self.assertEqual(detail_a.status_code, 200)
        self.assertEqual(detail_a.json()["agent_session_id"], sid)

        detail_b = self.client.get(f"/api/agent-sessions/{sid}", headers=headers_b)
        self.assertEqual(detail_b.status_code, 404)

        # Archive session -> archived_at populated; unarchive -> archived_at cleared
        archived = self.client.patch(
            f"/api/agent-sessions/{sid}",
            headers=headers_a,
            json={"status": "archived"},
        )
        self.assertEqual(archived.status_code, 200)
        self.assertEqual(archived.json()["status"], "archived")
        self.assertIsNotNone(archived.json()["archived_at"])
        first_archived_at = archived.json()["archived_at"]

        # Updating title while already archived keeps original archived_at
        archived_title = self.client.patch(
            f"/api/agent-sessions/{sid}",
            headers=headers_a,
            json={"status": "archived", "title": "Updated archived"},
        )
        self.assertEqual(archived_title.status_code, 200)
        self.assertEqual(archived_title.json()["archived_at"], first_archived_at)

        # Filter by status=archived
        archived_list = self.client.get("/api/agent-sessions?status=archived", headers=headers_a)
        self.assertEqual(archived_list.status_code, 200)
        self.assertEqual(
            [item["agent_session_id"] for item in archived_list.json()["items"]], [sid]
        )

        # Posting to archived session returns 409 Conflict
        blocked_msg = self.client.post(
            f"/api/agent-sessions/{sid}/messages",
            headers=headers_a,
            json={"content": "Should fail while archived"},
        )
        self.assertEqual(blocked_msg.status_code, 409)

        # Reactivate session
        reactivated = self.client.patch(
            f"/api/agent-sessions/{sid}",
            headers=headers_a,
            json={"status": "active"},
        )
        self.assertEqual(reactivated.status_code, 200)
        self.assertEqual(reactivated.json()["status"], "active")
        self.assertIsNone(reactivated.json()["archived_at"])

        # Cross-user PATCH and DELETE return 404 and do not mutate user_a's session
        self.assertEqual(
            self.client.patch(
                f"/api/agent-sessions/{sid}", headers=headers_b, json={"title": "Hacked"}
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.delete(f"/api/agent-sessions/{sid}", headers=headers_b).status_code,
            404,
        )

        # Add a message and an unrelated trip_state for user_a before DELETE
        msg_resp = self.client.post(
            f"/api/agent-sessions/{sid}/messages",
            headers=headers_a,
            json={"content": "Gợi ý quán ăn trưa"},
        )
        self.assertEqual(msg_resp.status_code, 201)
        trip_id = uuid4()
        now = datetime.now(UTC)
        self.fake_db.committed_trips[trip_id] = TripStateModel(
            trip_id=trip_id,
            user_id="user_a",
            destination_id="da-lat",
            status="draft",
            version=1,
            state_json={},
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=30),
        )

        # Owner DELETE -> 204 No Content, cascades messages, keeps trip_states intact
        deleted = self.client.delete(f"/api/agent-sessions/{sid}", headers=headers_a)
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(deleted.content, b"")
        self.assertEqual(
            self.client.get(f"/api/agent-sessions/{sid}", headers=headers_a).status_code,
            404,
        )
        self.assertEqual(len(self.fake_db.committed_messages), 0)
        self.assertIn(trip_id, self.fake_db.committed_trips)

    def test_messages_crud_redaction_and_cross_user_isolation(self) -> None:
        headers_a = self._headers("user_a")
        headers_b = self._headers("user_b")

        created = self.client.post(
            "/api/agent-sessions",
            headers=headers_a,
            json={"destination_id": "da-lat", "title": "Auth sk-secretkey123456"},
        )
        self.assertEqual(created.status_code, 201)
        sid = created.json()["agent_session_id"]
        self.assertNotIn("sk-secretkey123456", created.json()["title"])
        self.assertIn("[REDACTED]", created.json()["title"])

        # Normal message preserves budget numbers and uses default role "user"
        m1 = self.client.post(
            f"/api/agent-sessions/{sid}/messages",
            headers=headers_a,
            json={"content": "Gợi ý quán ăn trưa ngân sách 5000000 VND"},
        )
        self.assertEqual(m1.status_code, 201, m1.text)
        m1_json = m1.json()
        self.assertEqual(m1_json["role"], "user")
        self.assertEqual(m1_json["content"], "Gợi ý quán ăn trưa ngân sách 5000000 VND")
        self.assertEqual(m1_json["citations_json"], [])
        self.assertEqual(m1_json["metadata_json"], {})
        self.assertIsNone(m1_json["run_id"])
        self.assertNotIn("user_id", m1_json)

        # Sensitive content in message and session summary gets redacted before persistence
        bearer_str = "Bearer " + "synthetic.token.abc123"
        m2 = self.client.post(
            f"/api/agent-sessions/{sid}/messages",
            headers=headers_a,
            json={
                "role": "user",
                "content": (
                    f"Using {bearer_str} mail me@example.com phone 0901234567 at 11.9404, 108.4583"
                ),
            },
        )
        self.assertEqual(m2.status_code, 201)
        m2_json = m2.json()
        self.assertEqual(m2_json["role"], "user")
        self.assertNotIn("synthetic.token.abc123", m2_json["content"])
        self.assertNotIn("me@example.com", m2_json["content"])
        self.assertNotIn("0901234567", m2_json["content"])
        self.assertNotIn("11.9404", m2_json["content"])
        self.assertIn("[REDACTED]", m2_json["content"])
        self.assertEqual(m2_json["metadata_json"], {"redacted": True})

        patched = self.client.patch(
            f"/api/agent-sessions/{sid}",
            headers=headers_a,
            json={"summary": f"Authorization: {bearer_str} traveler@example.com"},
        )
        self.assertEqual(patched.status_code, 200)
        self.assertNotIn("synthetic.token.abc123", patched.json()["summary"])
        self.assertNotIn("traveler@example.com", patched.json()["summary"])
        self.assertIn("[REDACTED]", patched.json()["summary"])

        # Cross-user POST and GET messages return 404 (not 403)
        self.assertEqual(
            self.client.post(
                f"/api/agent-sessions/{sid}/messages",
                headers=headers_b,
                json={"content": "Intrude"},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                f"/api/agent-sessions/{sid}/messages",
                headers=headers_b,
            ).status_code,
            404,
        )

    def test_cursor_pagination_stability_tie_breaking_and_cursor_validation(self) -> None:
        headers_a = self._headers("user_a")
        base_ts = datetime(2026, 11, 12, 1, 0, 0, tzinfo=UTC)

        # Seed 5 sessions for user_a (including two with identical created_at timestamps)
        session_ids = sorted(uuid4() for _ in range(5))
        session_timestamps = [
            base_ts,
            base_ts + timedelta(seconds=1),
            base_ts + timedelta(seconds=1),
            base_ts + timedelta(seconds=2),
            base_ts + timedelta(seconds=3),
        ]
        # Deterministic expected order: (created_at DESC, agent_session_id DESC)
        tied_pair = sorted([session_ids[1], session_ids[2]], reverse=True)
        seeded_pairs = [
            (session_ids[0], session_timestamps[0]),
            (tied_pair[1], session_timestamps[1]),
            (tied_pair[0], session_timestamps[2]),
            (session_ids[3], session_timestamps[3]),
            (session_ids[4], session_timestamps[4]),
        ]
        for idx, (sid, ts) in enumerate(seeded_pairs):
            self.fake_db.committed_sessions[sid] = AgentSessionModel(
                agent_session_id=sid,
                user_id="user_a",
                destination_id="da-lat",
                title=f"Session {idx}",
                status="active",
                created_at=ts,
                updated_at=ts,
            )

        page1 = self.client.get("/api/agent-sessions?limit=2", headers=headers_a)
        self.assertEqual(page1.status_code, 200)
        p1 = page1.json()
        self.assertTrue(p1["has_more"])
        self.assertIsNotNone(p1["next_cursor"])
        self.assertEqual(
            [item["agent_session_id"] for item in p1["items"]],
            [str(session_ids[4]), str(session_ids[3])],
        )

        # Insert a brand new session concurrently after page 1 is fetched
        newer_sid = uuid4()
        newer_ts = base_ts + timedelta(seconds=10)
        self.fake_db.committed_sessions[newer_sid] = AgentSessionModel(
            agent_session_id=newer_sid,
            user_id="user_a",
            destination_id="da-lat",
            title="Concurrent New Session",
            status="active",
            created_at=newer_ts,
            updated_at=newer_ts,
        )

        page2 = self.client.get(
            f"/api/agent-sessions?limit=2&cursor={p1['next_cursor']}",
            headers=headers_a,
        )
        self.assertEqual(page2.status_code, 200)
        p2 = page2.json()
        self.assertTrue(p2["has_more"])
        self.assertEqual(
            [item["agent_session_id"] for item in p2["items"]],
            [str(tied_pair[0]), str(tied_pair[1])],
        )

        page3 = self.client.get(
            f"/api/agent-sessions?limit=2&cursor={p2['next_cursor']}",
            headers=headers_a,
        )
        self.assertEqual(page3.status_code, 200)
        p3 = page3.json()
        self.assertFalse(p3["has_more"])
        self.assertIsNone(p3["next_cursor"])
        self.assertEqual(
            [item["agent_session_id"] for item in p3["items"]],
            [str(session_ids[0])],
        )

        # Seed 5 messages (two tied at same timestamp) and verify chronological ASC stability
        target_sid = session_ids[4]
        msg_ids = sorted(uuid4() for _ in range(5))
        msg_rows = [
            (msg_ids[0], base_ts),
            (msg_ids[2], base_ts + timedelta(seconds=1)),
            (msg_ids[1], base_ts + timedelta(seconds=1)),
            (msg_ids[3], base_ts + timedelta(seconds=2)),
            (msg_ids[4], base_ts + timedelta(seconds=3)),
        ]
        for idx, (mid, ts) in enumerate(msg_rows):
            self.fake_db.committed_messages[mid] = MessageModel(
                message_id=mid,
                agent_session_id=target_sid,
                user_id="user_a",
                role="user",
                content=f"msg-{idx}",
                citations_json=[],
                metadata_json={},
                created_at=ts,
            )

        mp1 = self.client.get(
            f"/api/agent-sessions/{target_sid}/messages?limit=2", headers=headers_a
        )
        self.assertEqual(mp1.status_code, 200)
        mp1_json = mp1.json()
        self.assertTrue(mp1_json["has_more"])
        self.assertEqual(
            [item["message_id"] for item in mp1_json["items"]],
            [str(msg_ids[0]), str(msg_ids[1])],
        )

        # Concurrent message appended after page 1 is fetched
        late_mid = uuid4()
        self.fake_db.committed_messages[late_mid] = MessageModel(
            message_id=late_mid,
            agent_session_id=target_sid,
            user_id="user_a",
            role="assistant",
            content="late-reply",
            citations_json=[],
            metadata_json={},
            created_at=base_ts + timedelta(seconds=20),
        )

        mp2 = self.client.get(
            f"/api/agent-sessions/{target_sid}/messages?limit=2&cursor={mp1_json['next_cursor']}",
            headers=headers_a,
        )
        self.assertEqual(mp2.status_code, 200)
        mp2_json = mp2.json()
        self.assertTrue(mp2_json["has_more"])
        self.assertEqual(
            [item["message_id"] for item in mp2_json["items"]],
            [str(msg_ids[2]), str(msg_ids[3])],
        )

        mp3 = self.client.get(
            f"/api/agent-sessions/{target_sid}/messages?limit=2&cursor={mp2_json['next_cursor']}",
            headers=headers_a,
        )
        self.assertEqual(mp3.status_code, 200)
        mp3_json = mp3.json()
        self.assertFalse(mp3_json["has_more"])
        self.assertEqual(
            [item["message_id"] for item in mp3_json["items"]],
            [str(msg_ids[4]), str(late_mid)],
        )

        # Invalid & cross-kind cursors rejected with 422
        naive_cursor = base64.urlsafe_b64encode(
            json.dumps({"k": "messages", "ts": "2026-11-12T01:00:00", "id": str(uuid4())}).encode()
        ).decode()
        for bad_cursor in ("invalid-token!", p1["next_cursor"], naive_cursor):
            with self.subTest(bad_cursor=bad_cursor):
                bad = self.client.get(
                    f"/api/agent-sessions/{target_sid}/messages?cursor={bad_cursor}",
                    headers=headers_a,
                )
                self.assertEqual(bad.status_code, 422)

    def test_empty_lists_filters_limits_nonexistent_ids_roles_and_db_503(self) -> None:
        headers_a = self._headers("user_a")

        # Empty sessions list returns canonical empty page
        empty_sessions = self.client.get("/api/agent-sessions", headers=headers_a)
        self.assertEqual(empty_sessions.status_code, 200)
        self.assertEqual(
            empty_sessions.json(), {"items": [], "next_cursor": None, "has_more": False}
        )

        # Create session and verify empty messages list
        created = self.client.post(
            "/api/agent-sessions",
            headers=headers_a,
            json={"destination_id": "da-lat", "title": "Empty Messages"},
        )
        self.assertEqual(created.status_code, 201)
        sid = created.json()["agent_session_id"]

        empty_msgs = self.client.get(f"/api/agent-sessions/{sid}/messages", headers=headers_a)
        self.assertEqual(empty_msgs.status_code, 200)
        self.assertEqual(
            empty_msgs.json(),
            {"items": [], "next_cursor": None, "last_cursor": None, "has_more": False},
        )

        # Combined destination_id + status=active filters and invalid query params
        active_dl = self.client.get(
            "/api/agent-sessions?destination_id=da-lat&status=active&limit=1",
            headers=headers_a,
        )
        self.assertEqual(active_dl.status_code, 200)
        self.assertEqual([item["agent_session_id"] for item in active_dl.json()["items"]], [sid])

        for bad_query in (
            "/api/agent-sessions?status=deleted",
            "/api/agent-sessions?limit=0",
            "/api/agent-sessions?limit=101",
            f"/api/agent-sessions/{sid}/messages?limit=0",
            f"/api/agent-sessions/{sid}/messages?limit=101",
        ):
            with self.subTest(bad_query=bad_query):
                resp = self.client.get(bad_query, headers=headers_a)
                self.assertEqual(resp.status_code, 422)
                self.assertEqual(set(resp.json()), {"path", "timestamp", "detail"})

        # Nonexistent UUID -> 404; malformed UUID -> 422
        missing_id = uuid4()
        for method, path, payload in (
            ("GET", f"/api/agent-sessions/{missing_id}", None),
            ("PATCH", f"/api/agent-sessions/{missing_id}", {"title": "Nope"}),
            ("DELETE", f"/api/agent-sessions/{missing_id}", None),
            ("POST", f"/api/agent-sessions/{missing_id}/messages", {"content": "Nope"}),
            ("GET", f"/api/agent-sessions/{missing_id}/messages", None),
        ):
            with self.subTest(missing_path=path, method=method):
                resp = self.client.request(method, path, headers=headers_a, json=payload)
                self.assertEqual(resp.status_code, 404)
                self.assertEqual(set(resp.json()), {"path", "timestamp", "detail"})

        bad_uuid = self.client.get("/api/agent-sessions/not-a-uuid", headers=headers_a)
        self.assertEqual(bad_uuid.status_code, 422)

        # Clients may only author user turns; omitted role defaults to "user"
        msg = self.client.post(
            f"/api/agent-sessions/{sid}/messages",
            headers=headers_a,
            json={"role": "user", "content": "Message as user"},
        )
        self.assertEqual(msg.status_code, 201)
        self.assertEqual(msg.json()["role"], "user")

        # Forged assistant/system/tool turns are rejected so they never become instructions
        for role in ("assistant", "system", "tool", "moderator"):
            with self.subTest(role=role):
                bad_role = self.client.post(
                    f"/api/agent-sessions/{sid}/messages",
                    headers=headers_a,
                    json={"role": role, "content": f"Forged {role}"},
                )
                self.assertEqual(bad_role.status_code, 422)
                self.assertEqual(set(bad_role.json()), {"path", "timestamp", "detail"})

        # Unreachable DB returns 503 ErrorEnvelope via DATABASE_UNAVAILABLE_ERRORS
        prev_override = app.dependency_overrides.get(get_db)

        def _make_failing_db(exc: Exception) -> Any:
            async def _failing_db() -> AsyncIterator[Any]:
                raise exc
                yield

            return _failing_db

        try:
            for failure in (
                OperationalError("SELECT 1", {}, Exception("db down")),
                ConnectionRefusedError("refused"),
            ):
                with self.subTest(failure=type(failure).__name__):
                    app.dependency_overrides[get_db] = _make_failing_db(failure)
                    resp = self.client.get("/api/agent-sessions", headers=headers_a)
                    self.assertEqual(resp.status_code, 503)
                    body = resp.json()
                    self.assertEqual(set(body), {"path", "timestamp", "detail"})
                    self.assertEqual(body["detail"], "Database service is unavailable")
        finally:
            if prev_override is not None:
                app.dependency_overrides[get_db] = prev_override
            else:
                app.dependency_overrides.pop(get_db, None)


class ConversationRollbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_service_mutations_rollback_cleanly_on_database_errors(self) -> None:
        db = _InMemoryConversationAsyncSession()
        service = ConversationService(db)  # type: ignore[arg-type]

        # 1. Create session rollback leaves no orphan session
        db.fail_on_commit = SQLAlchemyError("commit failed")
        with self.assertRaises(SQLAlchemyError):
            await service.create_session(
                CreateAgentSessionRequest(destination_id="da-lat", title="Fail"),
                "user_a",
            )
        self.assertEqual(db.rollback_calls, 1)
        self.assertEqual(len(db.committed_sessions), 0)

        # Seed valid session
        session_resp = await service.create_session(
            CreateAgentSessionRequest(destination_id="da-lat", title="Stable"),
            "user_a",
        )
        sid = session_resp.agent_session_id
        initial_updated_at = session_resp.updated_at

        # 2. Update session rollback preserves original session
        db.fail_on_flush = SQLAlchemyError("flush failed")
        with self.assertRaises(SQLAlchemyError):
            await service.update_session(
                sid, UpdateAgentSessionRequest(title="Broken", status="archived"), "user_a"
            )
        self.assertEqual(db.rollback_calls, 2)
        self.assertEqual(db.committed_sessions[sid].title, "Stable")
        self.assertEqual(db.committed_sessions[sid].status, "active")

        # 3. Create message rollback leaves no orphan message & preserves session.updated_at
        db.fail_on_commit = SQLAlchemyError("message commit failed")
        with self.assertRaises(SQLAlchemyError):
            await service.create_message(sid, CreateMessageRequest(content="Orphan?"), "user_a")
        self.assertEqual(db.rollback_calls, 3)
        self.assertEqual(len(db.committed_messages), 0)
        self.assertEqual(db.committed_sessions[sid].updated_at, initial_updated_at)

        # 4. Delete session rollback leaves session intact
        db.fail_on_commit = SQLAlchemyError("delete commit failed")
        with self.assertRaises(SQLAlchemyError):
            await service.delete_session(sid, "user_a")
        self.assertEqual(db.rollback_calls, 4)
        self.assertIn(sid, db.committed_sessions)


if __name__ == "__main__":
    unittest.main()


class ConversationPlanStateHistoryTests(unittest.TestCase):
    @staticmethod
    def _proposal() -> dict[str, Any]:
        return {
            "proposal_id": str(uuid4()),
            "status": "awaiting_approval",
            "plan_count": 1,
            "plans": [
                {
                    "plan_index": 1,
                    "destination_id": "da-lat",
                    "destination_name": "Đà Lạt",
                    "start_date": "2099-12-20",
                    "end_date": "2099-12-21",
                    "adults": 2,
                    "budget_total_vnd": 5000000,
                }
            ],
        }

    def _row(self, state: dict[str, Any]) -> MessageModel:
        proposal = self._proposal()
        return MessageModel(
            message_id=uuid4(),
            agent_session_id=uuid4(),
            user_id="history-owner",
            role="assistant",
            content="summary",
            citations_json=[],
            metadata_json={"plan_proposal": proposal, "plan_chat_state": state},
            created_at=datetime.now(UTC),
        )

    def test_history_marks_expired_v2_proposal(self) -> None:
        now = datetime.now(UTC)
        base = {
            "version": 2,
            "draft": {},
            "draft_expires_at": (now + timedelta(hours=1)).isoformat(),
        }
        expired = ConversationService._to_message_response(
            self._row({**base, "proposal_expires_at": (now - timedelta(seconds=1)).isoformat()})
        )
        live = ConversationService._to_message_response(
            self._row({**base, "proposal_expires_at": (now + timedelta(minutes=5)).isoformat()})
        )
        assert expired.plan_proposal is not None and live.plan_proposal is not None
        self.assertEqual(expired.plan_proposal.status, "expired")
        self.assertEqual(live.plan_proposal.status, "awaiting_approval")

    def test_history_keeps_legacy_proposal_card_as_expired(self) -> None:
        legacy = {
            "intake": {"intent": "planning", "plan_count": 2, "plans": [{}, {}]},
            "expires_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
        }
        response = ConversationService._to_message_response(self._row(legacy))
        assert response.plan_proposal is not None
        self.assertEqual(response.plan_proposal.status, "expired")
        self.assertNotIn("plan_chat_state", response.metadata_json)


class ConversationIncrementalSyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_list_messages_returns_last_cursor_and_fetches_only_newer_messages(self) -> None:
        db = _InMemoryConversationAsyncSession()
        service = ConversationService(db)  # type: ignore[arg-type]
        session = await service.create_session(
            CreateAgentSessionRequest(destination_id="da-lat", title="Long chat"),
            "user_a",
        )
        m1 = await service.create_message(
            session.agent_session_id, CreateMessageRequest(content="First"), "user_a"
        )
        m2 = await service.create_message(
            session.agent_session_id, CreateMessageRequest(content="Second"), "user_a"
        )

        initial = await service.list_messages(session.agent_session_id, "user_a", limit=100)
        self.assertFalse(initial.has_more)
        self.assertIsNone(initial.next_cursor)
        self.assertIsNotNone(initial.last_cursor)
        self.assertEqual([m.message_id for m in initial.items], [m1.message_id, m2.message_id])

        # No new messages since last_cursor keeps the watermark cursor and returns empty items.
        empty_delta = await service.list_messages(
            session.agent_session_id, "user_a", limit=100, cursor=initial.last_cursor
        )
        self.assertEqual(empty_delta.items, [])
        self.assertEqual(empty_delta.last_cursor, initial.last_cursor)
        self.assertFalse(empty_delta.has_more)

        m3 = await service.create_message(
            session.agent_session_id, CreateMessageRequest(content="Third"), "user_a"
        )
        delta = await service.list_messages(
            session.agent_session_id, "user_a", limit=100, cursor=initial.last_cursor
        )
        self.assertEqual([m.message_id for m in delta.items], [m3.message_id])
        self.assertIsNotNone(delta.last_cursor)
        self.assertNotEqual(delta.last_cursor, initial.last_cursor)

    async def test_get_session_plan_state_returns_only_plan_metadata_and_enforces_owner(
        self,
    ) -> None:
        session_id = uuid4()
        trip_id = uuid4()
        proposal_msg_id = uuid4()
        plan_msg_id = uuid4()
        now = datetime.now(UTC)

        session_row = AgentSessionModel(
            agent_session_id=session_id,
            user_id="user_a",
            destination_id="da-lat",
            kind="place_qa",
            status="active",
            created_at=now,
            updated_at=now,
        )
        proposal_row = MessageModel(
            message_id=proposal_msg_id,
            agent_session_id=session_id,
            user_id="user_a",
            role="assistant",
            content="Proposal",
            citations_json=[],
            metadata_json={
                "plan_proposal": ConversationPlanStateHistoryTests._proposal(),
                "plan_chat_state": {
                    "version": 2,
                    "draft": {},
                    "draft_expires_at": (now + timedelta(hours=1)).isoformat(),
                    "proposal_expires_at": (now - timedelta(seconds=5)).isoformat(),
                },
            },
            created_at=now,
        )
        plan_row = MessageModel(
            message_id=plan_msg_id,
            agent_session_id=session_id,
            user_id="user_a",
            role="assistant",
            content="Created plan",
            citations_json=[],
            metadata_json={
                "created_plans": [
                    {
                        "trip_id": str(trip_id),
                        "destination_id": "da-lat",
                        "title": "Old title",
                        "status": "draft",
                        "created_at": now.isoformat(),
                    }
                ]
            },
            created_at=now + timedelta(seconds=1),
        )
        trip_row = TripStateModel(
            trip_id=trip_id,
            user_id="user_a",
            destination_id="da-lat",
            title="Renamed Da Lat Trip",
            status="planned",
            version=2,
            state_json={},
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=30),
        )

        class _PlanStateDb:
            def __init__(self, owned: bool) -> None:
                self._owned = owned
                self._call = 0

            async def execute(self, _stmt: Any) -> Any:
                self._call += 1
                if self._call == 1:
                    return _ExecuteResult([session_row] if self._owned else [])
                return _ExecuteResult([proposal_row, plan_row])

            async def scalars(self, _stmt: Any) -> Any:
                return [trip_row]

        state = await ConversationService(_PlanStateDb(owned=True)).get_session_plan_state(  # type: ignore[arg-type]
            session_id, "user_a"
        )
        self.assertEqual(len(state.proposals), 1)
        self.assertEqual(state.proposals[0].message_id, proposal_msg_id)
        self.assertEqual(state.proposals[0].plan_proposal.status, "expired")
        self.assertEqual(len(state.created_plans), 1)
        self.assertEqual(state.created_plans[0].message_id, plan_msg_id)
        self.assertEqual(state.created_plans[0].created_plans[0].title, "Renamed Da Lat Trip")
        self.assertEqual(state.created_plans[0].created_plans[0].status, "planned")

        with self.assertRaises(HTTPException) as denied:
            await ConversationService(_PlanStateDb(owned=False)).get_session_plan_state(  # type: ignore[arg-type]
                session_id, "user_b"
            )
        self.assertEqual(denied.exception.status_code, 404)
