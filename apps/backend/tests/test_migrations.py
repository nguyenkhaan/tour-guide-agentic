import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from src.core.migrations import (
    MigrationRunner,
    discover_migrations,
    split_sql_statements,
)


class SplitSqlStatementsTestCase(unittest.TestCase):
    def test_splits_simple_statements(self) -> None:
        sql = "CREATE TABLE a (id INT); INSERT INTO a VALUES (1);"
        stmts = split_sql_statements(sql)
        self.assertEqual(stmts, ["CREATE TABLE a (id INT)", "INSERT INTO a VALUES (1)"])

    def test_ignores_single_line_comments(self) -> None:
        sql = """
        -- This is a comment
        CREATE TABLE b (id INT);
        -- Another comment
        SELECT 1;
        """
        stmts = split_sql_statements(sql)
        self.assertEqual(stmts, ["CREATE TABLE b (id INT)", "SELECT 1"])

    def test_respects_dollar_quoted_blocks(self) -> None:
        sql = """
        CREATE FUNCTION test_fn() RETURNS void AS $$
        BEGIN
            -- nested comment
            SELECT 1;
        END;
        $$ LANGUAGE plpgsql;
        SELECT 2;
        """
        stmts = split_sql_statements(sql)
        self.assertEqual(len(stmts), 2)
        self.assertIn("SELECT 1;", stmts[0])
        self.assertEqual(stmts[1], "SELECT 2")


class DiscoverMigrationsTestCase(unittest.TestCase):
    def test_discovers_and_pairs_up_and_down_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            dir_path = Path(tmpdir)
            (dir_path / "0001_init.sql").write_text("SELECT 1;", encoding="utf-8")
            (dir_path / "0001_init.down.sql").write_text("SELECT 2;", encoding="utf-8")
            (dir_path / "0002_add_field.sql").write_text("SELECT 3;", encoding="utf-8")
            (dir_path / "README.md").write_text("# Docs", encoding="utf-8")

            migrations = discover_migrations(dir_path)
            self.assertEqual(len(migrations), 2)
            self.assertEqual(migrations[0].version, "0001_init")
            self.assertEqual(migrations[0].up_file.name, "0001_init.sql")
            self.assertIsNotNone(migrations[0].down_file)
            self.assertEqual(migrations[0].down_file.name, "0001_init.down.sql")

            self.assertEqual(migrations[1].version, "0002_add_field")
            self.assertIsNone(migrations[1].down_file)

    def test_discovers_backend_migrations(self) -> None:
        backend_migrations_dir = Path(__file__).resolve().parent.parent / "migrations"
        migrations = discover_migrations(backend_migrations_dir)
        versions = [m.version for m in migrations]
        self.assertIn("0001_init", versions)
        self.assertIn("0002_supabase_rls_cron", versions)
        self.assertIn("0003_supabase_test_isolation", versions)
        self.assertIn("0004_empty_migration", versions)
        self.assertIn("0010_agent_session_kind", versions)
        kind = next(m for m in migrations if m.version == "0010_agent_session_kind")
        self.assertIsNotNone(kind.down_file)
        # Rollback must refuse to erase the kind of existing companion conversations.
        assert kind.down_file is not None
        first = split_sql_statements(kind.down_file.read_text())[0]
        self.assertIn("kind = 'trip_companion'", first)
        self.assertIn("RAISE EXCEPTION", first)
        reset = next(m for m in migrations if m.version == "0011_password_reset")
        self.assertIsNotNone(reset.down_file)
        assert reset.down_file is not None
        first = split_sql_statements(reset.down_file.read_text())[0]
        self.assertIn("password_reset_at IS NOT NULL", first)
        self.assertIn("RAISE EXCEPTION", first)
        assistant = next(m for m in migrations if m.version == "0013_assistant_chat_session_kind")
        self.assertIsNotNone(assistant.down_file)
        assert assistant.down_file is not None
        self.assertIn("ck_agent_sessions_assistant_no_trip", assistant.up_file.read_text())
        self.assertIn("ck_agent_sessions_assistant_no_trip", assistant.down_file.read_text())


class MockDbState:
    def __init__(self) -> None:
        self.applied: dict[str, datetime] = {}
        self.executed_statements: list[str] = []

    def make_connection(self) -> AsyncMock:
        conn = AsyncMock()

        async def fake_execute(statement, params=None):
            sql = str(statement)
            self.executed_statements.append(sql.strip())

            if "SELECT version, applied_at FROM schema_migrations" in sql:
                rows = [(v, at) for v, at in self.applied.items()]
                mock_result = MagicMock()
                mock_result.fetchall.return_value = rows
                return mock_result

            elif "INSERT INTO schema_migrations" in sql:
                ver = params["ver"]
                at = params["at"]
                self.applied[ver] = at
                return MagicMock()

            elif "DELETE FROM schema_migrations" in sql:
                ver = params["ver"]
                self.applied.pop(ver, None)
                return MagicMock()

            return MagicMock()

        conn.execute.side_effect = fake_execute
        return conn


class MigrationRunnerLifecycleTestCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.migrations_dir = Path(self.temp_dir.name)

        (self.migrations_dir / "0001_first.sql").write_text(
            "CREATE TABLE t1 (id INT);", encoding="utf-8"
        )
        (self.migrations_dir / "0001_first.down.sql").write_text("DROP TABLE t1;", encoding="utf-8")
        (self.migrations_dir / "0002_empty.sql").write_text(
            "-- empty migration\nSELECT 1;", encoding="utf-8"
        )
        (self.migrations_dir / "0002_empty.down.sql").write_text(
            "-- empty rollback\nSELECT 1;", encoding="utf-8"
        )

        self.db_state = MockDbState()
        self.mock_engine = MagicMock()
        self.mock_engine.dialect.name = "postgresql"

        mock_conn = self.db_state.make_connection()

        # Engine context manager support
        class AsyncContextManager:
            async def __aenter__(self):
                return mock_conn

            async def __aexit__(self, exc_type, exc_val, exc_tb):
                pass

        self.mock_engine.begin.side_effect = lambda: AsyncContextManager()
        self.mock_engine.connect.side_effect = lambda: AsyncContextManager()

        self.runner = MigrationRunner(self.mock_engine, self.migrations_dir)

    async def asyncTearDown(self) -> None:
        self.temp_dir.cleanup()

    async def test_full_upgrade_and_downgrade_lifecycle(self) -> None:
        # Initial status: both pending
        status_before = await self.runner.status()
        self.assertEqual(len(status_before), 2)
        self.assertFalse(status_before[0].applied)
        self.assertFalse(status_before[1].applied)

        # Upgrade all
        applied = await self.runner.upgrade()
        self.assertEqual(applied, ["0001_first", "0002_empty"])
        self.assertIn("0001_first", self.db_state.applied)
        self.assertIn("0002_empty", self.db_state.applied)

        # Status: both applied
        status_after = await self.runner.status()
        self.assertTrue(status_after[0].applied)
        self.assertTrue(status_after[1].applied)

        # Downgrade 1 step (empty migration)
        rolled_back = await self.runner.downgrade(steps=1)
        self.assertEqual(rolled_back, ["0002_empty"])
        self.assertNotIn("0002_empty", self.db_state.applied)
        self.assertIn("0001_first", self.db_state.applied)

        # Status: 0001_first applied, 0002_empty pending
        status_mid = await self.runner.status()
        self.assertTrue(status_mid[0].applied)
        self.assertFalse(status_mid[1].applied)

        # Downgrade remaining step (first migration)
        rolled_back_first = await self.runner.downgrade(steps=1)
        self.assertEqual(rolled_back_first, ["0001_first"])
        self.assertNotIn("0001_first", self.db_state.applied)

        # Status: all pending
        status_final = await self.runner.status()
        self.assertFalse(status_final[0].applied)
        self.assertFalse(status_final[1].applied)

    async def test_upgrade_to_target_version(self) -> None:
        applied = await self.runner.upgrade(target_version="0001_first")
        self.assertEqual(applied, ["0001_first"])

        status = await self.runner.status()
        self.assertTrue(status[0].applied)
        self.assertFalse(status[1].applied)

        self.assertEqual(await self.runner.upgrade(target_version="0001_first"), [])
        self.assertNotIn("0002_empty", self.db_state.applied)

    async def test_downgrade_fails_when_down_file_missing(self) -> None:
        (self.migrations_dir / "0003_no_down.sql").write_text("SELECT 1;", encoding="utf-8")
        await self.runner.upgrade()

        with self.assertRaises(FileNotFoundError):
            await self.runner.downgrade(steps=1)


class MigrationCliTestCase(unittest.TestCase):
    @patch("scripts.migrate.get_engine")
    @patch("scripts.migrate.get_settings")
    @patch("scripts.migrate.MigrationRunner")
    def test_cli_status_command(
        self,
        mock_runner_cls: MagicMock,
        mock_get_settings: MagicMock,
        mock_get_engine: MagicMock,
    ) -> None:
        from scripts.migrate import main_cli

        mock_get_settings.return_value.database_url = (
            "postgresql+asyncpg://user:pass@localhost:5432/db"
        )
        mock_get_settings.return_value.test_db_schema = "integration_test"

        mock_runner = MagicMock()
        mock_runner.status = AsyncMock(return_value=[])
        mock_runner_cls.return_value = mock_runner

        code = main_cli(["status"])
        self.assertEqual(code, 0)
        mock_runner.status.assert_called_once()
        self.assertIsNone(mock_runner_cls.call_args.kwargs["schema"])

    @patch("scripts.migrate.get_engine")
    @patch("scripts.migrate.get_settings")
    @patch("scripts.migrate.MigrationRunner")
    def test_cli_upgrade_command(
        self,
        mock_runner_cls: MagicMock,
        mock_get_settings: MagicMock,
        mock_get_engine: MagicMock,
    ) -> None:
        from scripts.migrate import main_cli

        mock_get_settings.return_value.database_url = (
            "postgresql+asyncpg://user:pass@localhost:5432/db"
        )
        mock_get_settings.return_value.test_db_schema = None

        mock_runner = MagicMock()
        mock_runner.upgrade = AsyncMock(return_value=["0001_first"])
        mock_runner_cls.return_value = mock_runner

        code = main_cli(["upgrade", "--target", "0001_first"])
        self.assertEqual(code, 0)
        mock_runner.upgrade.assert_called_once_with(target_version="0001_first")

    @patch("scripts.migrate.get_engine")
    @patch("scripts.migrate.get_settings")
    @patch("scripts.migrate.MigrationRunner")
    def test_cli_downgrade_command(
        self,
        mock_runner_cls: MagicMock,
        mock_get_settings: MagicMock,
        mock_get_engine: MagicMock,
    ) -> None:
        from scripts.migrate import main_cli

        mock_get_settings.return_value.database_url = (
            "postgresql+asyncpg://user:pass@localhost:5432/db"
        )
        mock_get_settings.return_value.test_db_schema = None

        mock_runner = MagicMock()
        mock_runner.downgrade = AsyncMock(return_value=["0001_first"])
        mock_runner_cls.return_value = mock_runner

        code = main_cli(["downgrade", "--steps", "2"])
        self.assertEqual(code, 0)
        mock_runner.downgrade.assert_called_once_with(steps=2, target_version=None)

    @patch("scripts.migrate.get_settings")
    def test_cli_fails_when_database_url_not_configured(
        self,
        mock_get_settings: MagicMock,
    ) -> None:
        from scripts.migrate import main_cli

        mock_get_settings.return_value.database_url = None

        code = main_cli(["status"])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
