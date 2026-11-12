import unittest
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from src.app import app
from src.core.setting import get_settings
from src.db import build_connect_args, get_db, normalize_database_url
from tests.auth_helpers import SYNTHETIC_ACCESS_MATERIAL, make_access_token

# Synthetic stand-ins for stored hashes; real hashing belongs to the auth service.
SYNTHETIC_PASSWORD_HASH = "synthetic-password-hash-" + "0" * 40
SYNTHETIC_REFRESH_HASH_PREFIX = "synthetic-refresh-hash-"
TEST_SCHEMA_TABLES = (
    "users",
    "user_sessions",
    "user_profiles",
    "agent_sessions",
    "messages",
    "media_files",
    "trip_alerts",
    "trip_summaries",
    "trace_events",
    "approval_records",
    "memory_items",
    "trip_states",
)


class IsolatedSupabaseIntegrationTestCase(unittest.IsolatedAsyncioTestCase):
    """Base class for integration tests running against the isolated
    integration_test schema on Supabase shared dev.
    """

    expected_schema: str = "integration_test"
    test_engine: AsyncEngine | None = None
    test_sessionmaker: async_sessionmaker[AsyncSession] | None = None

    async def _verify_schema_safety(self, conn) -> None:
        """Safety Gate: Verify that the current database connection is strictly
        scoped to the test schema. Aborts immediately if pointing to public schema.
        """
        res = await conn.execute(text("SELECT current_schema(), current_user;"))
        row = res.fetchone()
        if not row:
            raise RuntimeError("SAFETY ABORT: Failed to verify current database schema.")
        schema, _user = row[0], row[1]
        if schema != self.expected_schema:
            raise RuntimeError(
                f"SAFETY ABORT: Current schema is {schema!r}, expected {self.expected_schema!r}. "
                "Aborting execution to prevent accidental writes to public schema!"
            )

    async def asyncSetUp(self) -> None:
        settings = get_settings()
        if not settings.test_database_url:
            raise unittest.SkipTest(
                "TEST_DATABASE_URL is not configured. Run scripts/setup_test_db.py or set it in .env to run integration tests."
            )

        self.test_engine = create_async_engine(
            normalize_database_url(settings.test_database_url),
            connect_args=build_connect_args(
                settings.test_database_url,
                schema=self.expected_schema,
            ),
            poolclass=NullPool,
        )

        # Safety Gate: check current schema before executing any truncate or writes
        async with self.test_engine.connect() as conn:
            await self._verify_schema_safety(conn)
            # Truncate the P1 and P1.3 tables in the isolated schema between tests
            qualified = ", ".join(f"{self.expected_schema}.{t}" for t in TEST_SCHEMA_TABLES)
            await conn.execute(text(f"TRUNCATE TABLE {qualified} RESTART IDENTITY CASCADE;"))
            await conn.commit()

        self.test_sessionmaker = async_sessionmaker(self.test_engine, expire_on_commit=False)
        app.dependency_overrides[get_db] = self._override_get_db

    async def _override_get_db(self) -> AsyncIterator[AsyncSession]:
        if not self.test_sessionmaker:
            raise RuntimeError("test_sessionmaker is not initialized")
        session = self.test_sessionmaker()
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

    async def asyncTearDown(self) -> None:
        app.dependency_overrides.pop(get_db, None)
        if self.test_engine is not None:
            await self.test_engine.dispose()
            self.test_engine = None

    async def create_test_users(self, *user_ids: str) -> None:
        """Insert owner rows; every user table has an FK to users (0006)."""
        if not self.test_sessionmaker:
            raise RuntimeError("test_sessionmaker is not initialized")
        now = datetime.now(UTC)
        async with self.test_sessionmaker() as session:
            for user_id in user_ids:
                await session.execute(
                    text(
                        "INSERT INTO users (user_id, email, password_hash, created_at, updated_at) "
                        "VALUES (:uid, :email, :hash, :now, :now)"
                    ),
                    {
                        "uid": user_id,
                        "email": f"{user_id}@example.test",
                        "hash": SYNTHETIC_PASSWORD_HASH,
                        "now": now,
                    },
                )
            await session.commit()

    def create_test_jwt(self, user_id: str, role: str = "user") -> str:
        """Create an access JWT signed with ACCESS_SECRET (or synthetic material) for a test user."""
        secret = get_settings().access_secret or SYNTHETIC_ACCESS_MATERIAL
        return make_access_token(user_id, role, secret=secret)
