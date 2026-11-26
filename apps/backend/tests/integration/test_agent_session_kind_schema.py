"""D-27: migration 0010 against real PostgreSQL (integration_test schema)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from src.core.migrations import split_sql_statements
from src.core.setting import get_settings
from src.db import build_connect_args, normalize_database_url
from tests.integration.base import IsolatedSupabaseIntegrationTestCase

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"
OWNER = "kind-schema-user"


class AgentSessionKindSchemaTests(IsolatedSupabaseIntegrationTestCase):
    async def _trip(self) -> str:
        trip_id = str(uuid4())
        now = datetime.now(UTC)
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            await session.execute(
                text(
                    "INSERT INTO trip_states (trip_id, user_id, destination_id, expires_at) "
                    "VALUES (CAST(:trip AS uuid), :owner, 'da-lat', :expires)"
                ),
                {"trip": trip_id, "owner": OWNER, "expires": now + timedelta(days=30)},
            )
            await session.commit()
        return trip_id

    async def _insert_session(self, *, kind: str | None, trip_id: str | None) -> None:
        now = datetime.now(UTC)
        columns = (
            "agent_session_id, user_id, destination_id, trip_id, status, created_at, updated_at"
        )
        values = "CAST(:sid AS uuid), :owner, 'da-lat', CAST(:trip AS uuid), 'active', :now, :now"
        if kind is not None:
            columns += ", kind"
            values += ", :kind"
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            await session.execute(
                text(f"INSERT INTO agent_sessions ({columns}) VALUES ({values})"),
                {"sid": str(uuid4()), "owner": OWNER, "trip": trip_id, "now": now, "kind": kind},
            )
            await session.commit()

    async def test_existing_rows_default_to_place_qa(self) -> None:
        await self.create_test_users(OWNER)
        trip_id = await self._trip()

        await self._insert_session(kind=None, trip_id=trip_id)

        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            kinds = (await session.execute(text("SELECT kind FROM agent_sessions"))).scalars().all()
        self.assertEqual(kinds, ["place_qa"])

    async def test_one_active_companion_per_trip(self) -> None:
        await self.create_test_users(OWNER)
        trip_id = await self._trip()
        await self._insert_session(kind="trip_companion", trip_id=trip_id)

        with self.assertRaises(IntegrityError):
            await self._insert_session(kind="trip_companion", trip_id=trip_id)
        # Place Q&A sessions on the same trip are not limited.
        await self._insert_session(kind="place_qa", trip_id=trip_id)
        await self._insert_session(kind="place_qa", trip_id=trip_id)

    async def test_companion_requires_trip_and_known_kind(self) -> None:
        await self.create_test_users(OWNER)

        with self.assertRaises(IntegrityError):
            await self._insert_session(kind="trip_companion", trip_id=None)
        with self.assertRaises(IntegrityError):
            await self._insert_session(kind="mystery", trip_id=None)

    async def test_down_then_up_round_trips_inside_a_transaction(self) -> None:
        down = (MIGRATIONS / "0010_agent_session_kind.down.sql").read_text()
        up = (MIGRATIONS / "0010_agent_session_kind.sql").read_text()
        column = text(
            "SELECT count(*) FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = 'agent_sessions' "
            "AND column_name = 'kind'"
        )
        index = text(
            "SELECT count(*) FROM pg_indexes WHERE schemaname = current_schema() "
            "AND indexname = 'uq_agent_sessions_trip_companion_active'"
        )
        # DDL needs the table owner, i.e. the migration runner's connection (DATABASE_URL)
        # pinned to the isolated test schema exactly like `scripts/migrate.py`.
        database_url = get_settings().database_url
        if not database_url:
            self.skipTest("DATABASE_URL is not configured")
        owner_engine = create_async_engine(
            normalize_database_url(database_url),
            connect_args=build_connect_args(database_url, schema=self.expected_schema),
            poolclass=NullPool,
        )
        self.addAsyncCleanup(owner_engine.dispose)
        async with owner_engine.connect() as conn:
            await self._verify_schema_safety(conn)
            await conn.rollback()  # end the autobegun safety-check transaction
            transaction = await conn.begin()
            try:
                for statement in split_sql_statements(down):
                    await conn.execute(text(statement))
                self.assertEqual((await conn.execute(column)).scalar(), 0)
                self.assertEqual((await conn.execute(index)).scalar(), 0)
                for statement in split_sql_statements(up):
                    await conn.execute(text(statement))
                self.assertEqual((await conn.execute(column)).scalar(), 1)
                self.assertEqual((await conn.execute(index)).scalar(), 1)
            finally:
                # DDL is transactional in PostgreSQL: leave the shared test schema untouched.
                await transaction.rollback()
