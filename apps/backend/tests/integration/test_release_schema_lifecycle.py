"""Replay application DDL in a disposable schema inside a rolled-back transaction."""

import unittest
from pathlib import Path
from uuid import uuid4

from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from scripts.setup_test_db import TEST_SCHEMA_MIGRATIONS
from src.core.migrations import split_sql_statements
from src.core.setting import get_settings
from src.db import build_connect_args, normalize_database_url
from src.models import Base

BASELINE_TABLES = set(Base.metadata.tables) - {"poi_images", "password_reset_challenges"}


async def baseline_catalog(connection, schema):
    rows = await connection.execute(
        text("""
        WITH tables AS (
            SELECT c.* FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = :schema AND c.relname = ANY(CAST(:names AS text[]))
        )
        SELECT t.relname, 'table', t.relrowsecurity::text || ':' || t.relforcerowsecurity::text
        FROM tables t
        UNION ALL
        SELECT t.relname, 'constraint', c.conname || ':' || c.convalidated::text || ':' ||
            replace(pg_get_constraintdef(c.oid), :schema || '.', '')
        FROM tables t JOIN pg_constraint c ON c.conrelid = t.oid
        UNION ALL
        SELECT t.relname, 'index', i.indisvalid::text || ':' || i.indisready::text || ':' ||
            replace(pg_get_indexdef(i.indexrelid), :schema || '.', '')
        FROM tables t JOIN pg_index i ON i.indrelid = t.oid
        UNION ALL
        SELECT t.relname, 'policy', p.policyname || ':' || p.permissive || ':' ||
            p.roles::text || ':' || p.cmd || ':' || coalesce(p.qual, '') || ':' ||
            coalesce(p.with_check, '')
        FROM tables t JOIN pg_policies p ON p.schemaname = :schema AND p.tablename = t.relname
        UNION ALL
        SELECT t.relname, 'api privilege', r.rolname || ':' || p.priv
        FROM tables t CROSS JOIN pg_roles r
        CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER']) p(priv)
        WHERE r.rolname IN ('anon','authenticated','service_role')
          AND has_table_privilege(r.oid, t.oid, p.priv)
        UNION ALL
        SELECT t.relname, 'api column privilege', r.rolname || ':' || a.attname || ':' || p.priv
        FROM tables t JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum > 0 AND NOT a.attisdropped
        CROSS JOIN pg_roles r CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','REFERENCES']) p(priv)
        WHERE r.rolname IN ('anon','authenticated','service_role')
          AND has_column_privilege(r.oid, t.oid, a.attnum, p.priv)
        UNION ALL
        SELECT t.relname, 'public privilege', acl.privilege_type
        FROM tables t CROSS JOIN LATERAL aclexplode(coalesce(t.relacl, acldefault('r', t.relowner))) acl
        WHERE acl.grantee = 0
        UNION ALL
        SELECT t.relname, 'public column privilege', a.attname || ':' || acl.privilege_type
        FROM tables t JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum > 0 AND NOT a.attisdropped
        CROSS JOIN LATERAL aclexplode(a.attacl) acl WHERE acl.grantee = 0
        """),
        {"schema": schema, "names": sorted(BASELINE_TABLES)},
    )
    return {tuple(row) for row in rows}


class ReleaseSchemaLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_upgrade_downgrade_reupgrade_preserves_baseline(self):
        url = get_settings().database_url
        if not url:
            self.skipTest("DATABASE_URL is required for disposable schema DDL")
        engine = create_async_engine(
            normalize_database_url(url), connect_args=build_connect_args(url), poolclass=NullPool
        )
        schema = "rc70_lifecycle_" + uuid4().hex
        migrations = Path(__file__).resolve().parents[2] / "migrations"
        try:
            async with engine.connect() as connection:
                transaction = await connection.begin()
                try:
                    self.assertTrue(
                        await connection.scalar(
                            text(
                                "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname='pgcrypto')"
                            )
                        )
                    )
                    await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
                    await connection.execute(
                        text(f'SET LOCAL search_path TO "{schema}", extensions')
                    )
                    self.assertEqual(
                        await connection.scalar(text("SELECT current_schema()")), schema
                    )
                    await connection.execute(
                        text(
                            "CREATE TABLE schema_migrations (version varchar(255) PRIMARY KEY, applied_at timestamptz DEFAULT now())"
                        )
                    )

                    async def apply(filename):
                        for statement in split_sql_statements(
                            (migrations / filename).read_text(encoding="utf-8")
                        ):
                            await connection.execute(text(statement))

                    for version in TEST_SCHEMA_MIGRATIONS:
                        await apply(version + ".sql")
                        await connection.execute(
                            text("INSERT INTO schema_migrations(version) VALUES (:version)"),
                            {"version": version},
                        )
                    actual = await connection.run_sync(
                        lambda sync: set(inspect(sync).get_table_names(schema=schema))
                    )
                    self.assertTrue(set(Base.metadata.tables) <= actual)
                    self.assertEqual(len(BASELINE_TABLES), 18)
                    shared = await baseline_catalog(connection, "public")
                    replay = await baseline_catalog(connection, schema)
                    self.assertEqual(
                        {row[0] for row in shared if row[1] == "table"}, BASELINE_TABLES
                    )
                    self.assertEqual(shared, replay)
                    self.assertFalse(
                        [row for row in shared if "privilege" in row[1]],
                        "D-18 prohibits direct Data API and PUBLIC access",
                    )
                    await connection.execute(
                        text(
                            "INSERT INTO users (user_id,email,password_hash,created_at,updated_at) "
                            "VALUES (:owner,'lifecycle@example.test',:hash,now(),now())"
                        ),
                        {"owner": schema, "hash": "synthetic-lifecycle-hash-" + "0" * 64},
                    )
                    trip_id = await connection.scalar(
                        text(
                            "INSERT INTO trip_states(user_id,destination_id,expires_at) "
                            "VALUES (:owner,'da-lat',now()+interval '30 days') RETURNING trip_id"
                        ),
                        {"owner": schema},
                    )
                    await apply("0011_password_reset.down.sql")
                    await apply("0011_password_reset.sql")
                    self.assertEqual(
                        await connection.scalar(text("SELECT trip_id FROM trip_states")), trip_id
                    )
                    self.assertEqual(
                        await connection.scalar(text("SELECT user_id FROM users")), schema
                    )
                    # Reverting a used reset marker must never resurrect old refresh credentials.
                    async with connection.begin_nested() as savepoint:
                        await connection.execute(text("UPDATE users SET password_reset_at=now()"))
                        with self.assertRaises(DBAPIError):
                            await apply("0011_password_reset.down.sql")
                        await savepoint.rollback()
                finally:
                    await transaction.rollback()
                self.assertFalse(
                    await connection.scalar(
                        text(
                            "SELECT EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name=:schema)"
                        ),
                        {"schema": schema},
                    )
                )
        finally:
            await engine.dispose()
