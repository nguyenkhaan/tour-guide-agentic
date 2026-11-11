"""PS1.3.2 constraint tests for auth, profile and conversation tables (0005 + 0006).

Runs against the isolated ``integration_test`` schema as ``app_test_role``.
"""

import unittest
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from tests.integration.base import (
    SYNTHETIC_PASSWORD_HASH,
    SYNTHETIC_REFRESH_HASH_PREFIX,
    IsolatedSupabaseIntegrationTestCase,
)

INSERT_USER = (
    "INSERT INTO users (user_id, email, password_hash, created_at, updated_at) "
    "VALUES (:uid, :email, :hash, :now, :now)"
)
INSERT_SESSION = (
    "INSERT INTO user_sessions "
    "(session_id, user_id, refresh_token_hash, created_at, expires_at, revoked_at) "
    "VALUES (:sid, :uid, :hash, :created, :expires, :revoked)"
)
INSERT_AGENT_SESSION = (
    "INSERT INTO agent_sessions "
    "(agent_session_id, user_id, status, created_at, updated_at, archived_at) "
    "VALUES (:sid, :uid, :status, :now, :now, :archived)"
)
INSERT_MESSAGE = (
    "INSERT INTO messages (message_id, agent_session_id, user_id, role, content, created_at) "
    "VALUES (:mid, :sid, :uid, 'user', :content, :created)"
)


def refresh_hash(label: str) -> str:
    return f"{SYNTHETIC_REFRESH_HASH_PREFIX}{label}-" + "0" * 32


class AuthConversationSchemaTestCase(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.now = datetime.now(UTC)
        self.user_a = f"user-a-{uuid.uuid4().hex[:8]}"
        self.user_b = f"user-b-{uuid.uuid4().hex[:8]}"
        await self.create_test_users(self.user_a, self.user_b)

    async def execute(self, sql: str, params: dict[str, Any] | None = None) -> Any:
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            result = await session.execute(text(sql), params or {})
            await session.commit()
            return result

    async def assert_rejected(self, sql: str, params: dict[str, Any], constraint: str) -> None:
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            with self.assertRaises(IntegrityError) as ctx:
                await session.execute(text(sql), params)
                await session.flush()
            await session.rollback()
        self.assertIn(constraint, str(ctx.exception))

    def user_params(self, email: str, password_hash: str = SYNTHETIC_PASSWORD_HASH) -> dict:
        return {
            "uid": f"user-{uuid.uuid4().hex[:8]}",
            "email": email,
            "hash": password_hash,
            "now": self.now,
        }

    def session_params(self, **overrides: Any) -> dict:
        params = {
            "sid": uuid.uuid4(),
            "uid": self.user_a,
            "hash": refresh_hash(uuid.uuid4().hex[:6]),
            "created": self.now,
            "expires": self.now + timedelta(days=30),
            "revoked": None,
        }
        params.update(overrides)
        return params

    async def create_agent_session(self, owner: str) -> uuid.UUID:
        session_id = uuid.uuid4()
        await self.execute(
            INSERT_AGENT_SESSION,
            {
                "sid": session_id,
                "uid": owner,
                "status": "active",
                "now": self.now,
                "archived": None,
            },
        )
        return session_id

    # -- users ---------------------------------------------------------------

    async def test_email_must_be_normalized(self) -> None:
        for email in ("Mixed@Example.test", " padded@example.test", "no-at-sign"):
            with self.subTest(email=email):
                await self.assert_rejected(
                    INSERT_USER, self.user_params(email), "ck_users_email_normalized"
                )

    async def test_normalized_email_is_unique(self) -> None:
        await self.execute(INSERT_USER, self.user_params("dup@example.test"))
        await self.assert_rejected(
            INSERT_USER, self.user_params("dup@example.test"), "uq_users_email"
        )

    async def test_password_and_refresh_token_are_stored_only_as_hashes(self) -> None:
        await self.assert_rejected(
            INSERT_USER,
            self.user_params("plain@example.test", password_hash="hunter2"),
            "ck_users_password_hash_length",
        )
        await self.assert_rejected(
            INSERT_SESSION,
            self.session_params(hash="raw-refresh"),
            "ck_user_sessions_refresh_token_hash_length",
        )

    # -- user_sessions -------------------------------------------------------

    async def test_session_lifetime_is_coherent(self) -> None:
        await self.assert_rejected(
            INSERT_SESSION,
            self.session_params(expires=self.now - timedelta(seconds=1)),
            "ck_user_sessions_expiry",
        )
        await self.assert_rejected(
            INSERT_SESSION,
            self.session_params(revoked=self.now - timedelta(days=1)),
            "ck_user_sessions_revoked",
        )

    async def test_retention_purges_expired_sessions_and_keeps_live_revoked_ones(self) -> None:
        expired = self.session_params(
            created=self.now - timedelta(days=40), expires=self.now - timedelta(days=10)
        )
        revoked_live = self.session_params(revoked=self.now)
        active = self.session_params()
        for params in (expired, revoked_live, active):
            await self.execute(INSERT_SESSION, params)

        result = await self.execute("SELECT * FROM purge_expired_records(:now)", {"now": self.now})
        summary = result.mappings().one()
        self.assertEqual(summary["purged_sessions"], 1)

        rows = await self.execute(
            "SELECT session_id FROM user_sessions WHERE user_id = :uid", {"uid": self.user_a}
        )
        remaining = {row[0] for row in rows.fetchall()}
        self.assertEqual(remaining, {revoked_live["sid"], active["sid"]})

    # -- owner foreign keys --------------------------------------------------

    async def test_p1_tables_require_an_existing_owner(self) -> None:
        cases = {
            "fk_trip_states_user": (
                "INSERT INTO trip_states (user_id) VALUES (:uid)",
                {"uid": "ghost-user"},
            ),
            "fk_memory_items_user": (
                "INSERT INTO memory_items (user_id, scope, kind, value, source, expires_at) "
                "VALUES (:uid, 'global', 'pace', '{}'::jsonb, 'test', :exp)",
                {"uid": "ghost-user", "exp": self.now + timedelta(days=90)},
            ),
            "fk_trace_events_user": (
                "INSERT INTO trace_events (run_id, user_id, node, event_type) "
                "VALUES ('run-1', :uid, 'node', 'error')",
                {"uid": "ghost-user"},
            ),
        }
        for constraint, (sql, params) in cases.items():
            with self.subTest(constraint=constraint):
                await self.assert_rejected(sql, params, constraint)

    async def test_application_tables_require_an_existing_owner(self) -> None:
        await self.assert_rejected(
            INSERT_AGENT_SESSION,
            {
                "sid": uuid.uuid4(),
                "uid": "ghost-user",
                "status": "active",
                "now": self.now,
                "archived": None,
            },
            "agent_sessions",
        )
        await self.assert_rejected(
            INSERT_SESSION, self.session_params(uid="ghost-user"), "user_sessions"
        )

    async def test_message_owner_must_match_session_owner(self) -> None:
        session_a = await self.create_agent_session(self.user_a)
        await self.assert_rejected(
            INSERT_MESSAGE,
            {
                "mid": uuid.uuid4(),
                "sid": session_a,
                "uid": self.user_b,
                "content": "x",
                "created": self.now,
            },
            "fk_messages_agent_session_owner",
        )

    async def test_archived_session_requires_archived_at(self) -> None:
        await self.assert_rejected(
            INSERT_AGENT_SESSION,
            {
                "sid": uuid.uuid4(),
                "uid": self.user_a,
                "status": "archived",
                "now": self.now,
                "archived": None,
            },
            "ck_agent_sessions_archived",
        )

    # -- cascade -------------------------------------------------------------

    async def test_deleting_a_user_cascades_to_owned_rows_only(self) -> None:
        session_a = await self.create_agent_session(self.user_a)
        session_b = await self.create_agent_session(self.user_b)
        await self.execute(INSERT_SESSION, self.session_params())
        for owner, session_id in ((self.user_a, session_a), (self.user_b, session_b)):
            await self.execute(
                INSERT_MESSAGE,
                {
                    "mid": uuid.uuid4(),
                    "sid": session_id,
                    "uid": owner,
                    "content": "hi",
                    "created": self.now,
                },
            )
            await self.execute("INSERT INTO trip_states (user_id) VALUES (:uid)", {"uid": owner})

        await self.execute("DELETE FROM users WHERE user_id = :uid", {"uid": self.user_a})

        counts_sql = (
            "SELECT "
            "(SELECT COUNT(*) FROM user_sessions WHERE user_id = :uid), "
            "(SELECT COUNT(*) FROM agent_sessions WHERE user_id = :uid), "
            "(SELECT COUNT(*) FROM messages WHERE user_id = :uid), "
            "(SELECT COUNT(*) FROM trip_states WHERE user_id = :uid)"
        )
        gone = (await self.execute(counts_sql, {"uid": self.user_a})).one()
        kept = (await self.execute(counts_sql, {"uid": self.user_b})).one()
        self.assertEqual(tuple(gone), (0, 0, 0, 0))
        self.assertEqual(tuple(kept), (0, 1, 1, 1))

    async def test_deleting_an_agent_session_keeps_trip_state_and_detaches_media(self) -> None:
        session_a = await self.create_agent_session(self.user_a)
        message_id = uuid.uuid4()
        await self.execute(
            INSERT_MESSAGE,
            {
                "mid": message_id,
                "sid": session_a,
                "uid": self.user_a,
                "content": "x",
                "created": self.now,
            },
        )
        media_id = uuid.uuid4()
        await self.execute(
            "INSERT INTO media_files (media_file_id, user_id, message_id, object_key, mime_type, "
            "byte_size, purpose, created_at) "
            "VALUES (:fid, :uid, :mid, :key, 'image/jpeg', 10, 'attachment', :now)",
            {
                "fid": media_id,
                "uid": self.user_a,
                "mid": message_id,
                "key": f"test/{media_id}",
                "now": self.now,
            },
        )
        await self.execute("INSERT INTO trip_states (user_id) VALUES (:uid)", {"uid": self.user_a})

        await self.execute(
            "DELETE FROM agent_sessions WHERE agent_session_id = :sid", {"sid": session_a}
        )

        row = (
            await self.execute(
                "SELECT "
                "(SELECT COUNT(*) FROM messages WHERE agent_session_id = :sid), "
                "(SELECT message_id FROM media_files WHERE media_file_id = :fid), "
                "(SELECT COUNT(*) FROM trip_states WHERE user_id = :uid)",
                {"sid": session_a, "fid": media_id, "uid": self.user_a},
            )
        ).one()
        self.assertEqual(row[0], 0)
        self.assertIsNone(row[1])
        self.assertEqual(row[2], 1)

    # -- ordering ------------------------------------------------------------

    async def test_messages_have_a_stable_order(self) -> None:
        session_a = await self.create_agent_session(self.user_a)
        same_time = self.now
        tied_ids = sorted(uuid.uuid4() for _ in range(3))
        later_id = uuid.uuid4()
        rows = [(tied_ids[2], same_time), (later_id, same_time + timedelta(seconds=1))]
        rows += [(tied_ids[0], same_time), (tied_ids[1], same_time)]
        for message_id, created in rows:
            await self.execute(
                INSERT_MESSAGE,
                {
                    "mid": message_id,
                    "sid": session_a,
                    "uid": self.user_a,
                    "content": "m",
                    "created": created,
                },
            )

        result = await self.execute(
            "SELECT message_id FROM messages WHERE agent_session_id = :sid AND user_id = :uid "
            "ORDER BY created_at, message_id",
            {"sid": session_a, "uid": self.user_a},
        )
        self.assertEqual([r[0] for r in result.fetchall()], [*tied_ids, later_id])

    # -- privileges ----------------------------------------------------------

    async def test_test_role_cannot_write_public_application_tables(self) -> None:
        try:
            exists = (await self.execute("SELECT to_regclass('public.users') IS NOT NULL")).scalar()
        except DBAPIError as error:
            # Without USAGE on schema public the role cannot even look the table up,
            # which is a stricter form of the isolation this test asserts.
            self.assertIn("permission denied for schema public", str(error).lower())
            return
        if not exists:
            raise unittest.SkipTest("public.users not migrated yet")
        assert self.test_engine is not None
        async with self.test_engine.connect() as conn:
            with self.assertRaises(DBAPIError) as ctx:
                await conn.execute(
                    text(
                        "INSERT INTO public.users (user_id, email, password_hash, created_at, "
                        "updated_at) VALUES ('intruder', 'x@example.test', :hash, now(), now())"
                    ),
                    {"hash": SYNTHETIC_PASSWORD_HASH},
                )
        self.assertIn("permission denied", str(ctx.exception).lower())


if __name__ == "__main__":
    unittest.main()
