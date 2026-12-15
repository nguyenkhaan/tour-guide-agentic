import re
import unittest
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from src.core.migrations import (
    MigrationRunner,
    discover_migrations,
    split_sql_statements,
)
from src.models import Base, PoiImageModel, PoiImageStatus
from src.models.base_model import PoiImageStatus as BasePoiImageStatus
from src.models.poi_images import PoiImageModel as DirectPoiImageModel

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
UP_PATH = MIGRATIONS_DIR / "0008_poi_images.sql"
DOWN_PATH = MIGRATIONS_DIR / "0008_poi_images.down.sql"

EXPECTED_COLUMNS = {
    "poi_image_id",
    "destination_id",
    "poi_id",
    "image_url",
    "object_key",
    "caption_vi",
    "caption_en",
    "source_url",
    "license",
    "attribution",
    "image_status",
    "verified_at",
    "is_primary",
    "display_order",
    "created_at",
    "updated_at",
}

EXPECTED_CONSTRAINTS = {
    "ck_poi_images_status",
    "ck_poi_images_verified_requires_source",
    "ck_poi_images_display_order",
}

EXPECTED_INDEXES = {
    "idx_poi_images_dest_poi",
    "uq_poi_images_primary_per_poi",
}


class _MockMigrationDbState:
    def __init__(self, initial_applied: dict[str, datetime] | None = None) -> None:
        self.applied: dict[str, datetime] = dict(initial_applied or {})
        self.executed_statements: list[str] = []

    def make_connection(self) -> AsyncMock:
        conn = AsyncMock()

        async def fake_execute(statement: Any, params: dict[str, Any] | None = None) -> MagicMock:
            sql = str(statement)
            self.executed_statements.append(sql.strip())

            if "SELECT version, applied_at FROM schema_migrations" in sql:
                rows = [(version, applied_at) for version, applied_at in self.applied.items()]
                mock_result = MagicMock()
                mock_result.fetchall.return_value = rows
                return mock_result

            if "INSERT INTO schema_migrations" in sql and params is not None:
                self.applied[str(params["ver"])] = params["at"]
                return MagicMock()

            if "DELETE FROM schema_migrations" in sql and params is not None:
                self.applied.pop(str(params["ver"]), None)
                return MagicMock()

            return MagicMock()

        conn.execute.side_effect = fake_execute
        return conn


class PoiImagesMigrationSqlTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.assertTrue(UP_PATH.is_file(), "forward migration 0008_poi_images.sql is required")
        self.assertTrue(
            DOWN_PATH.is_file(), "rollback migration 0008_poi_images.down.sql is required"
        )
        self.up_statements = split_sql_statements(UP_PATH.read_text(encoding="utf-8"))
        self.down_statements = split_sql_statements(DOWN_PATH.read_text(encoding="utf-8"))
        self.up_sql = "\n".join(self.up_statements).lower()
        self.down_sql = "\n".join(self.down_statements).lower()

    def test_discover_places_0008_sequentially_after_0007(self) -> None:
        migrations = discover_migrations(MIGRATIONS_DIR)
        versions = [migration.version for migration in migrations]
        self.assertIn("0007_trip_state_checkpoint", versions)
        self.assertIn("0008_poi_images", versions)
        idx_0007 = versions.index("0007_trip_state_checkpoint")
        idx_0008 = versions.index("0008_poi_images")
        self.assertEqual(idx_0008, idx_0007 + 1)

        migration_0008 = migrations[idx_0008]
        self.assertEqual(migration_0008.up_file.name, "0008_poi_images.sql")
        self.assertIsNotNone(migration_0008.down_file)
        assert migration_0008.down_file is not None
        self.assertEqual(migration_0008.down_file.name, "0008_poi_images.down.sql")

    def test_forward_migration_creates_only_poi_images_table_and_expected_columns(self) -> None:
        created_tables = {
            match.group(1).lower()
            for statement in self.up_statements
            if (
                match := re.match(
                    r"create\s+table\s+(?:if\s+not\s+exists\s+)?([a-z_]+)", statement, re.IGNORECASE
                )
            )
        }
        self.assertEqual(created_tables, {"poi_images"})

        for column in EXPECTED_COLUMNS:
            with self.subTest(column=column):
                self.assertRegex(self.up_sql, rf"\b{re.escape(column)}\b")

    def test_forward_migration_declares_truthfulness_constraints_and_indexes(self) -> None:
        for name in EXPECTED_CONSTRAINTS | EXPECTED_INDEXES:
            with self.subTest(name=name):
                self.assertIn(name, self.up_sql)

        self.assertRegex(
            self.up_sql,
            r"create\s+unique\s+index\s+(?:if\s+not\s+exists\s+)?uq_poi_images_primary_per_poi"
            r"[\s\S]*\bon\s+poi_images\b[\s\S]*\bwhere\b[\s\S]*\bis_primary\b",
        )
        self.assertRegex(
            self.up_sql,
            r"create\s+index\s+(?:if\s+not\s+exists\s+)?idx_poi_images_dest_poi"
            r"[\s\S]*\bon\s+poi_images\s*\(\s*destination_id\s*,\s*poi_id",
        )

        # Truthfulness constraint must gate 'verified' on source/license/media/verified_at
        ck_match = re.search(
            r"constraint\s+ck_poi_images_verified_requires_source\s+check\s*\(([\s\S]*?)\)\s*(?:,|\))",
            self.up_sql,
        )
        self.assertIsNotNone(
            ck_match, "ck_poi_images_verified_requires_source CHECK constraint must be defined"
        )
        assert ck_match is not None
        ck_body = ck_match.group(1)
        for token in (
            "verified",
            "image_url",
            "object_key",
            "source_url",
            "license",
            "verified_at",
        ):
            with self.subTest(token=token):
                self.assertIn(token, ck_body)

    def test_forward_migration_inserts_zero_fabricated_rows_and_revokes_data_api_roles(
        self,
    ) -> None:
        self.assertNotRegex(self.up_sql, r"\binsert\s+into\b")
        self.assertNotIn("auth.uid()", self.up_sql)
        self.assertNotIn("create policy", self.up_sql)
        self.assertNotRegex(self.up_sql, r"\bgrant\b")
        self.assertNotRegex(self.up_sql, r"drop\s+table|drop\s+column|truncate")

        self.assertRegex(
            self.up_sql,
            r"\brevoke\s+all(?:\s+privileges)?\s+on\s+(?:table\s+)?poi_images\s+from\s+"
            r"(?:anon\s*,\s*authenticated|authenticated\s*,\s*anon)",
        )

    def test_rollback_cleanly_drops_indexes_and_poi_images_only(self) -> None:
        self.assertIn("uq_poi_images_primary_per_poi", self.down_sql)
        self.assertIn("idx_poi_images_dest_poi", self.down_sql)

        dropped_tables = [
            match.group(1).lower()
            for statement in self.down_statements
            if (
                match := re.match(
                    r"drop\s+table\s+(?:if\s+exists\s+)?([a-z_]+)", statement, re.IGNORECASE
                )
            )
        ]
        self.assertEqual(dropped_tables, ["poi_images"])
        self.assertNotIn("auth.uid()", self.down_sql)
        self.assertNotIn("create policy", self.down_sql)
        self.assertNotRegex(self.down_sql, r"\bgrant\b")


class PoiImagesMigrationLifecycleTestCase(unittest.IsolatedAsyncioTestCase):
    async def test_runner_upgrade_downgrade_and_reupgrade_latest_pair(self) -> None:
        migrations = discover_migrations(MIGRATIONS_DIR)
        prior_applied = {
            migration.version: datetime(2026, 11, 12, 0, 0, 0)
            for migration in migrations
            if migration.version < "0008_poi_images"
        }
        db_state = _MockMigrationDbState(prior_applied)
        mock_engine = MagicMock()
        mock_engine.dialect.name = "postgresql"
        mock_conn = db_state.make_connection()

        class _AsyncContextManager:
            async def __aenter__(self) -> AsyncMock:
                return mock_conn

            async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
                return None

        mock_engine.begin.side_effect = lambda: _AsyncContextManager()
        mock_engine.connect.side_effect = lambda: _AsyncContextManager()

        runner = MigrationRunner(mock_engine, MIGRATIONS_DIR)

        applied = await runner.upgrade()
        expected = [
            "0008_poi_images",
            "0009_trip_scoped_agent_sessions",
            "0010_agent_session_kind",
            "0011_password_reset",
            "0012_eval_history",
            "0013_assistant_chat_session_kind",
            "0014_trace_feature",
        ]
        self.assertEqual(applied, expected)
        self.assertIn("0008_poi_images", db_state.applied)
        self.assertIn("0009_trip_scoped_agent_sessions", db_state.applied)

        # Idempotent re-run applies nothing
        self.assertEqual(await runner.upgrade(target_version="0009_trip_scoped_agent_sessions"), [])

        # Downgrade the migrations in reverse order.
        rolled_back = await runner.downgrade(steps=len(expected))
        self.assertEqual(rolled_back, list(reversed(expected)))
        self.assertNotIn("0008_poi_images", db_state.applied)
        self.assertNotIn("0009_trip_scoped_agent_sessions", db_state.applied)

        # Re-upgrade applies the migrations again cleanly.
        reapplied = await runner.upgrade()
        self.assertEqual(reapplied, expected)
        self.assertIn("0008_poi_images", db_state.applied)
        self.assertIn("0009_trip_scoped_agent_sessions", db_state.applied)


class PoiImageModelMetadataTestCase(unittest.TestCase):
    def test_poi_image_status_enum_is_exported_with_expected_values(self) -> None:
        self.assertIs(PoiImageStatus, BasePoiImageStatus)
        self.assertEqual(
            {member.value for member in PoiImageStatus},
            {"verified", "unverified", "unavailable"},
        )

    def test_poi_image_model_metadata_matches_migration_0008(self) -> None:
        self.assertIs(PoiImageModel, DirectPoiImageModel)
        self.assertIn("poi_images", Base.metadata.tables)
        table = Base.metadata.tables["poi_images"]
        self.assertIs(table, PoiImageModel.__table__)

        self.assertEqual({col.name for col in table.columns}, EXPECTED_COLUMNS)
        self.assertEqual([col.name for col in table.primary_key], ["poi_image_id"])

        constraint_names = {c.name for c in table.constraints if c.name}
        self.assertLessEqual(EXPECTED_CONSTRAINTS, constraint_names)

        ck_verified = next(
            c for c in table.constraints if c.name == "ck_poi_images_verified_requires_source"
        )
        ck_sql = str(ck_verified.sqltext).lower()
        for token in (
            "verified",
            "image_url",
            "object_key",
            "source_url",
            "license",
            "verified_at",
        ):
            with self.subTest(token=token):
                self.assertIn(token, ck_sql)

        index_by_name = {index.name: index for index in table.indexes}
        self.assertLessEqual(EXPECTED_INDEXES, set(index_by_name))

        primary_uq = index_by_name["uq_poi_images_primary_per_poi"]
        self.assertTrue(primary_uq.unique)
        self.assertEqual(
            [col.name for col in primary_uq.columns],
            ["destination_id", "poi_id"],
        )
        where_clause = str(primary_uq.dialect_options["postgresql"]["where"]).lower()
        self.assertIn("is_primary", where_clause)


if __name__ == "__main__":
    unittest.main()
