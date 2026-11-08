import unittest
from collections.abc import AsyncIterator

import jwt
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from src.app import app
from src.configs.setting import get_settings
from src.db import build_connect_args, get_db, normalize_database_url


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
            # Truncate all 4 test tables in the isolated schema between test runs
            await conn.execute(
                text(
                    f"TRUNCATE TABLE {self.expected_schema}.trace_events, "
                    f"{self.expected_schema}.approval_records, "
                    f"{self.expected_schema}.memory_items, "
                    f"{self.expected_schema}.trip_states "
                    "RESTART IDENTITY CASCADE;"
                )
            )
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

    def create_test_jwt(self, user_id: str) -> str:
        """Create a signed JWT token with sub claim for test user identity."""
        settings = get_settings()
        secret = settings.jwt_secret or "test-only-secret-with-at-least-32-bytes"
        return jwt.encode({"sub": user_id}, secret, algorithm=settings.jwt_algorithm)
