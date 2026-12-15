"""Integration tests for profile, conversation sessions/messages, isolation, and rollback.

Runs against the isolated ``integration_test`` schema via ``IsolatedSupabaseIntegrationTestCase``.
"""

import unittest
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import UUID

import httpx
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from src.app import app
from src.core.setting import get_settings
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.models.trip_states import TripStateModel
from src.models.user_profiles import UserProfileModel
from tests.auth_helpers import (
    SYNTHETIC_ACCESS_MATERIAL,
    SYNTHETIC_REFRESH_MATERIAL,
    make_access_token,
)
from tests.integration.base import IsolatedSupabaseIntegrationTestCase


class ProfileConversationIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.user_a = f"user-a-{uuid.uuid4().hex[:8]}"
        self.user_b = f"user-b-{uuid.uuid4().hex[:8]}"
        await self.create_test_users(self.user_a, self.user_b)

        settings = replace(
            get_settings(),
            access_secret=SYNTHETIC_ACCESS_MATERIAL,
            refresh_secret=SYNTHETIC_REFRESH_MATERIAL,
        )
        self.settings_patch = patch(
            "src.modules.auth.auth_service.get_settings", return_value=settings
        )
        self.settings_patch.start()
        self.middleware_settings_patch = patch("src.app.get_settings", return_value=settings)
        self.middleware_settings_patch.start()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        self.middleware_settings_patch.stop()
        self.settings_patch.stop()
        await super().asyncTearDown()

    def headers(self, subject: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {make_access_token(subject, 'user')}"}

    async def test_profile_auto_provision_patch_redaction_and_isolation(self) -> None:
        unauth = await self.client.get("/api/profile")
        self.assertEqual(unauth.status_code, 401)
        self.assertEqual(set(unauth.json()), {"path", "timestamp", "detail"})

        # First GET auto-provisions default profile row in PostgreSQL.
        get_a = await self.client.get("/api/profile", headers=self.headers(self.user_a))
        self.assertEqual(get_a.status_code, 200, get_a.text)
        body_a = get_a.json()
        self.assertNotIn("user_id", body_a)
        self.assertEqual(body_a["preferences_json"], {})
        self.assertIsNone(body_a["default_budget_vnd"])
        self.assertIsNone(body_a["locale"])

        # PATCH profile with budget + sensitive preference fields -> redacted in DB, budget kept.
        secret_key_name = "api" + "_key"
        bearer_val = "Bearer " + "synthetic.token.xyz789"
        patch_a = await self.client.patch(
            "/api/profile",
            headers=self.headers(self.user_a),
            json={
                "display_name": "Nguyen Van A",
                "default_budget_vnd": 5_000_000,
                "locale": "vi",
                "preferences_json": {
                    "pace": "relaxed",
                    "budget_vnd": 5_000_000,
                    secret_key_name: "synthetic-secret-value",
                    "note": f"{bearer_val} phone 0901234567",
                },
            },
        )
        self.assertEqual(patch_a.status_code, 200, patch_a.text)
        updated_a = patch_a.json()
        self.assertEqual(updated_a["display_name"], "Nguyen Van A")
        self.assertEqual(updated_a["default_budget_vnd"], 5_000_000)
        self.assertEqual(updated_a["preferences_json"][secret_key_name], "[REDACTED]")
        self.assertEqual(updated_a["preferences_json"]["budget_vnd"], 5_000_000)
        self.assertNotIn("synthetic.token.xyz789", updated_a["preferences_json"]["note"])
        self.assertNotIn("0901234567", updated_a["preferences_json"]["note"])

        # Invalid negative budget returns 422 and preserves DB state.
        bad_patch = await self.client.patch(
            "/api/profile",
            headers=self.headers(self.user_a),
            json={"default_budget_vnd": -1},
        )
        self.assertEqual(bad_patch.status_code, 422)

        # User B gets a separate isolated default profile.
        get_b = await self.client.get("/api/profile", headers=self.headers(self.user_b))
        self.assertEqual(get_b.status_code, 200)
        self.assertIsNone(get_b.json()["display_name"])

        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            row_a = await session.get(UserProfileModel, self.user_a)
            row_b = await session.get(UserProfileModel, self.user_b)
            self.assertIsNotNone(row_a)
            self.assertIsNotNone(row_b)
            assert row_a is not None
            assert row_b is not None
            self.assertEqual(row_a.default_budget_vnd, 5_000_000)
            self.assertEqual(row_a.preferences_json[secret_key_name], "[REDACTED]")
            self.assertIsNone(row_b.display_name)

    async def test_session_isolation_archive_delete_cascade_and_trip_state_preservation(
        self,
    ) -> None:
        # Unsupported destination rejected with 422
        bad_dest = await self.client.post(
            "/api/agent-sessions",
            headers=self.headers(self.user_a),
            json={"destination_id": "bangkok", "title": "Invalid"},
        )
        self.assertEqual(bad_dest.status_code, 422)

        # Create two sessions for user_a (da-lat + nha-trang) and one for user_b
        create_a = await self.client.post(
            "/api/agent-sessions",
            headers=self.headers(self.user_a),
            json={"destination_id": "da-lat", "title": "Chuyến đi Đà Lạt"},
        )
        self.assertEqual(create_a.status_code, 201, create_a.text)
        sid_a = create_a.json()["agent_session_id"]

        create_a2 = await self.client.post(
            "/api/agent-sessions",
            headers=self.headers(self.user_a),
            json={"destination_id": "nha-trang", "title": "Chuyến đi Nha Trang"},
        )
        self.assertEqual(create_a2.status_code, 201, create_a2.text)
        sid_a2 = create_a2.json()["agent_session_id"]

        create_b = await self.client.post(
            "/api/agent-sessions",
            headers=self.headers(self.user_b),
            json={"destination_id": "nha-trang", "title": "Nha Trang"},
        )
        self.assertEqual(create_b.status_code, 201)
        sid_b = create_b.json()["agent_session_id"]

        # List is owner-scoped, supports destination_id filter, and paginates deterministically
        list_page1 = await self.client.get(
            "/api/agent-sessions?limit=1", headers=self.headers(self.user_a)
        )
        self.assertEqual(list_page1.status_code, 200)
        lp1 = list_page1.json()
        self.assertTrue(lp1["has_more"])
        self.assertEqual([item["agent_session_id"] for item in lp1["items"]], [sid_a2])

        list_page2 = await self.client.get(
            f"/api/agent-sessions?limit=1&cursor={lp1['next_cursor']}",
            headers=self.headers(self.user_a),
        )
        self.assertEqual(list_page2.status_code, 200)
        lp2 = list_page2.json()
        self.assertFalse(lp2["has_more"])
        self.assertEqual([item["agent_session_id"] for item in lp2["items"]], [sid_a])

        filtered_dl = await self.client.get(
            "/api/agent-sessions?destination_id=da-lat", headers=self.headers(self.user_a)
        )
        self.assertEqual(filtered_dl.status_code, 200)
        self.assertEqual(
            [item["agent_session_id"] for item in filtered_dl.json()["items"]], [sid_a]
        )

        # Cross-user access returns 404 (not 403)
        for method, path, payload in (
            ("GET", f"/api/agent-sessions/{sid_a}", None),
            ("PATCH", f"/api/agent-sessions/{sid_a}", {"title": "Hijacked"}),
            ("DELETE", f"/api/agent-sessions/{sid_a}", None),
            ("POST", f"/api/agent-sessions/{sid_a}/messages", {"content": "Hijacked"}),
            ("GET", f"/api/agent-sessions/{sid_a}/messages", None),
        ):
            with self.subTest(method=method, path=path):
                resp = await self.client.request(
                    method, path, headers=self.headers(self.user_b), json=payload
                )
                self.assertEqual(resp.status_code, 404)
                self.assertEqual(set(resp.json()), {"path", "timestamp", "detail"})

        # Archive sets archived_at in DB and blocks new messages with 409
        archived = await self.client.patch(
            f"/api/agent-sessions/{sid_a}",
            headers=self.headers(self.user_a),
            json={"status": "archived"},
        )
        self.assertEqual(archived.status_code, 200)
        self.assertEqual(archived.json()["status"], "archived")
        self.assertIsNotNone(archived.json()["archived_at"])

        archived_filtered = await self.client.get(
            "/api/agent-sessions?status=archived", headers=self.headers(self.user_a)
        )
        self.assertEqual(archived_filtered.status_code, 200)
        self.assertEqual(
            [item["agent_session_id"] for item in archived_filtered.json()["items"]],
            [sid_a],
        )

        blocked_post = await self.client.post(
            f"/api/agent-sessions/{sid_a}/messages",
            headers=self.headers(self.user_a),
            json={"content": "Should fail"},
        )
        self.assertEqual(blocked_post.status_code, 409)

        # Reactivate clears archived_at and allows messages
        reactivated = await self.client.patch(
            f"/api/agent-sessions/{sid_a}",
            headers=self.headers(self.user_a),
            json={"status": "active"},
        )
        self.assertEqual(reactivated.status_code, 200)
        self.assertIsNone(reactivated.json()["archived_at"])

        # Seed message + unrelated trip_state for user_a
        msg_resp = await self.client.post(
            f"/api/agent-sessions/{sid_a}/messages",
            headers=self.headers(self.user_a),
            json={"content": "Gợi ý quán ăn trưa"},
        )
        self.assertEqual(msg_resp.status_code, 201)

        assert self.test_sessionmaker is not None
        trip_id = uuid.uuid4()
        now = datetime.now(UTC)
        async with self.test_sessionmaker() as session:
            session.add(
                TripStateModel(
                    trip_id=trip_id,
                    user_id=self.user_a,
                    destination_id="da-lat",
                    status="draft",
                    version=1,
                    state_json={"note": "keep me"},
                    created_at=now,
                    updated_at=now,
                    expires_at=now + timedelta(days=30),
                )
            )
            await session.commit()

        # Delete session -> 204, messages cascaded, trip_states preserved, user_b untouched
        deleted = await self.client.delete(
            f"/api/agent-sessions/{sid_a}", headers=self.headers(self.user_a)
        )
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(deleted.content, b"")

        async with self.test_sessionmaker() as session:
            self.assertIsNone(await session.get(AgentSessionModel, UUID(sid_a)))
            msg_count = (
                await session.execute(
                    text("SELECT COUNT(*) FROM messages WHERE agent_session_id = :sid"),
                    {"sid": UUID(sid_a)},
                )
            ).scalar_one()
            self.assertEqual(msg_count, 0)
            kept_trip = await session.get(TripStateModel, trip_id)
            self.assertIsNotNone(kept_trip)
            kept_session_b = await session.get(AgentSessionModel, UUID(sid_b))
            self.assertIsNotNone(kept_session_b)

    async def test_messages_redaction_and_cursor_pagination_stability(self) -> None:
        create_resp = await self.client.post(
            "/api/agent-sessions",
            headers=self.headers(self.user_a),
            json={"destination_id": "da-lat", "title": "Pagination Test"},
        )
        self.assertEqual(create_resp.status_code, 201)
        sid = create_resp.json()["agent_session_id"]

        # Create 4 initial messages including one with sensitive PII/token data
        bearer_str = "Bearer " + "synthetic.jwt.value123"
        contents = [
            ("user", "Msg 1 ngân sách 5000000 VND"),
            ("user", f"Msg 2 {bearer_str} traveler@example.com 11.9404, 108.4583"),
            ("user", "Msg 3"),
            ("user", "Msg 4"),
        ]
        created_ids: list[str] = []
        for role, content in contents:
            resp = await self.client.post(
                f"/api/agent-sessions/{sid}/messages",
                headers=self.headers(self.user_a),
                json={"role": role, "content": content},
            )
            self.assertEqual(resp.status_code, 201, resp.text)
            created_ids.append(resp.json()["message_id"])

        # Verify persisted DB redaction on message 2 while preserving message 1 VND integer
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            m1_row = await session.get(MessageModel, UUID(created_ids[0]))
            m2_row = await session.get(MessageModel, UUID(created_ids[1]))
            assert m1_row is not None and m2_row is not None
            self.assertIn("5000000", m1_row.content)
            self.assertEqual(m1_row.metadata_json, {})
            self.assertNotIn("synthetic.jwt.value123", m2_row.content)
            self.assertNotIn("traveler@example.com", m2_row.content)
            self.assertNotIn("11.9404", m2_row.content)
            self.assertIn("[REDACTED]", m2_row.content)
            self.assertEqual(m2_row.metadata_json, {"redacted": True})

        # Fetch page 1 (limit=2)
        p1 = await self.client.get(
            f"/api/agent-sessions/{sid}/messages?limit=2",
            headers=self.headers(self.user_a),
        )
        self.assertEqual(p1.status_code, 200)
        p1_json = p1.json()
        self.assertTrue(p1_json["has_more"])
        self.assertEqual([i["message_id"] for i in p1_json["items"]], created_ids[:2])

        # Concurrent message appended after page 1 cursor issued
        concurrent = await self.client.post(
            f"/api/agent-sessions/{sid}/messages",
            headers=self.headers(self.user_a),
            json={"content": "Msg 5 concurrent"},
        )
        self.assertEqual(concurrent.status_code, 201)
        created_ids.append(concurrent.json()["message_id"])

        p2 = await self.client.get(
            f"/api/agent-sessions/{sid}/messages?limit=2&cursor={p1_json['next_cursor']}",
            headers=self.headers(self.user_a),
        )
        self.assertEqual(p2.status_code, 200)
        p2_json = p2.json()
        self.assertTrue(p2_json["has_more"])
        self.assertEqual([i["message_id"] for i in p2_json["items"]], created_ids[2:4])

        p3 = await self.client.get(
            f"/api/agent-sessions/{sid}/messages?limit=2&cursor={p2_json['next_cursor']}",
            headers=self.headers(self.user_a),
        )
        self.assertEqual(p3.status_code, 200)
        p3_json = p3.json()
        self.assertFalse(p3_json["has_more"])
        self.assertEqual([i["message_id"] for i in p3_json["items"]], created_ids[4:5])

    async def test_database_error_rolls_back_transaction_without_orphan_rows(self) -> None:
        created = await self.client.post(
            "/api/agent-sessions",
            headers=self.headers(self.user_a),
            json={"destination_id": "da-lat", "title": "Rollback Guard"},
        )
        self.assertEqual(created.status_code, 201)
        sid = created.json()["agent_session_id"]
        original_updated_at = datetime.fromisoformat(created.json()["updated_at"])

        error_client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        )
        try:
            with patch.object(
                AsyncSession,
                "commit",
                autospec=True,
                side_effect=SQLAlchemyError("simulated commit failure"),
            ):
                failed_msg = await error_client.post(
                    f"/api/agent-sessions/{sid}/messages",
                    headers=self.headers(self.user_a),
                    json={"content": "Must roll back cleanly"},
                )
                self.assertEqual(failed_msg.status_code, 500)
                self.assertEqual(
                    failed_msg.json()["detail"], "The server could not complete the request"
                )

                failed_session = await error_client.post(
                    "/api/agent-sessions",
                    headers=self.headers(self.user_a),
                    json={"destination_id": "nha-trang", "title": "Orphan Session"},
                )
                self.assertEqual(failed_session.status_code, 500)
        finally:
            await error_client.aclose()

        # Verify PostgreSQL contains zero orphan messages, only the original session, and unchanged updated_at
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            sessions = (await session.execute(select(AgentSessionModel))).scalars().all()
            messages = (await session.execute(select(MessageModel))).scalars().all()
            self.assertEqual(len(sessions), 1)
            self.assertEqual(str(sessions[0].agent_session_id), sid)
            self.assertEqual(sessions[0].updated_at, original_updated_at)
            self.assertEqual(len(messages), 0)

    async def test_assistant_chat_session_crud_isolation_and_db_constraints(self) -> None:
        created = await self.client.post(
            "/api/assistant-chat/sessions",
            headers=self.headers(self.user_a),
            json={"title": "Hỏi du lịch Đà Lạt"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        body = created.json()
        sid = body["agent_session_id"]
        self.assertEqual(body["kind"], "assistant_chat")
        self.assertIsNone(body["trip_id"])
        self.assertIsNone(body["destination_id"])

        # Cross-owner isolation returns 404.
        other_get = await self.client.get(
            f"/api/agent-sessions/{sid}", headers=self.headers(self.user_b)
        )
        self.assertEqual(other_get.status_code, 404)

        # Cannot PATCH kind, trip_id, destination_id or summary.
        for bad_patch in (
            {"kind": "place_qa"},
            {"trip_id": str(uuid.uuid4())},
            {"destination_id": "da-lat"},
            {"summary": "forged"},
        ):
            rejected = await self.client.patch(
                f"/api/agent-sessions/{sid}",
                headers=self.headers(self.user_a),
                json=bad_patch,
            )
            self.assertEqual(rejected.status_code, 422)

        # Generic place_qa message writer rejects assistant_chat session.
        generic_msg = await self.client.post(
            f"/api/agent-sessions/{sid}/messages",
            headers=self.headers(self.user_a),
            json={"content": "Hello"},
        )
        self.assertEqual(generic_msg.status_code, 404)

        # Database CHECK constraint rejects assistant_chat with non-null destination_id.
        assert self.test_sessionmaker is not None
        now = datetime.now(UTC)
        async with self.test_sessionmaker() as session:
            with self.assertRaises(IntegrityError):
                await session.execute(
                    text(
                        "INSERT INTO agent_sessions "
                        "(agent_session_id, user_id, destination_id, trip_id, kind, status, created_at, updated_at) "
                        "VALUES (:sid, :uid, 'da-lat', NULL, 'assistant_chat', 'active', :now, :now)"
                    ),
                    {"sid": uuid.uuid4(), "uid": self.user_a, "now": now},
                )
            await session.rollback()

        # Database CHECK constraint for trip_companion still requires non-null trip_id.
        async with self.test_sessionmaker() as session:
            with self.assertRaises(IntegrityError):
                await session.execute(
                    text(
                        "INSERT INTO agent_sessions "
                        "(agent_session_id, user_id, destination_id, trip_id, kind, status, created_at, updated_at) "
                        "VALUES (:sid, :uid, 'da-lat', NULL, 'trip_companion', 'active', :now, :now)"
                    ),
                    {"sid": uuid.uuid4(), "uid": self.user_a, "now": now},
                )
            await session.rollback()

        # Owner can list, rename and delete the assistant_chat session.
        listed = await self.client.get("/api/agent-sessions", headers=self.headers(self.user_a))
        self.assertEqual(listed.status_code, 200)
        self.assertTrue(
            any(
                item["agent_session_id"] == sid and item["kind"] == "assistant_chat"
                for item in listed.json()["items"]
            )
        )
        deleted = await self.client.delete(
            f"/api/agent-sessions/{sid}", headers=self.headers(self.user_a)
        )
        self.assertEqual(deleted.status_code, 204)


if __name__ == "__main__":
    unittest.main()
