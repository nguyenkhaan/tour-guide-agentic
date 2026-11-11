import unittest
from pathlib import Path

from scripts.setup_test_db import (
    PUBLIC_SCHEMA_HARDENING,
    TEST_SCHEMA_MIGRATIONS,
    TEST_SCHEMA_TABLES,
    derive_test_database_url,
    pending_test_schema_migrations,
    split_sql_statements,
)

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"


class SetupTestDbTestCase(unittest.TestCase):
    def test_derive_test_database_url_pooler_mode(self) -> None:
        raw_url = "postgresql://postgres.myproject:mypassword@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"
        test_url = derive_test_database_url(raw_url, "test_password_123")
        self.assertIn("app_test_role.myproject:test_password_123@", test_url)
        self.assertIn(":5432/postgres", test_url)

    def test_derive_test_database_url_standard_mode(self) -> None:
        raw_url = "postgresql://postgres:mypassword@localhost:5432/postgres"
        test_url = derive_test_database_url(raw_url, "test_password_123")
        self.assertIn("app_test_role:test_password_123@", test_url)
        self.assertIn(":5432/postgres", test_url)

    def test_split_sql_statements_handles_dollar_quotes(self) -> None:
        sql = """
        -- Comment line
        CREATE TABLE t1 (id int);
        DO $$
        BEGIN
            IF true THEN
                NULL;
            END IF;
        END
        $$;
        CREATE TABLE t2 (name text);
        """
        stmts = split_sql_statements(sql)
        self.assertEqual(len(stmts), 3)
        self.assertEqual(stmts[0], "CREATE TABLE t1 (id int)")
        self.assertIn("DO $$", stmts[1])
        self.assertIn("END IF;", stmts[1])
        self.assertEqual(stmts[2], "CREATE TABLE t2 (name text)")

    def test_test_schema_replays_p13_migrations_in_order(self) -> None:
        self.assertEqual(
            TEST_SCHEMA_MIGRATIONS,
            ("0001_init", "0005_application_schema", "0006_auth_conversation_hardening"),
        )
        for version in TEST_SCHEMA_MIGRATIONS:
            with self.subTest(version=version):
                self.assertTrue((MIGRATIONS_DIR / f"{version}.sql").is_file())

    def test_test_schema_never_replays_supabase_auth_or_cron_migration(self) -> None:
        self.assertNotIn("0002_supabase_rls_cron", TEST_SCHEMA_MIGRATIONS)
        for version in TEST_SCHEMA_MIGRATIONS:
            raw_sql = (MIGRATIONS_DIR / f"{version}.sql").read_text(encoding="utf-8")
            sql = "\n".join(split_sql_statements(raw_sql)).lower()
            with self.subTest(version=version):
                self.assertNotIn("auth.uid()", sql)
                self.assertNotIn("cron.schedule", sql)

    def test_pending_migrations_skip_recorded_versions(self) -> None:
        self.assertEqual(
            pending_test_schema_migrations({"0001_init"}),
            ["0005_application_schema", "0006_auth_conversation_hardening"],
        )
        self.assertEqual(pending_test_schema_migrations(set(TEST_SCHEMA_MIGRATIONS)), [])

    def test_test_schema_tables_cover_p13_and_p1_groups(self) -> None:
        self.assertEqual(
            set(TEST_SCHEMA_TABLES),
            {
                "users",
                "user_sessions",
                "user_profiles",
                "agent_sessions",
                "messages",
                "media_files",
                "trip_states",
                "memory_items",
                "approval_records",
                "trace_events",
            },
        )

    def test_public_schema_stays_unwritable_for_test_role(self) -> None:
        joined = "\n".join(PUBLIC_SCHEMA_HARDENING)
        self.assertIn("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM app_test_role", joined)
        self.assertIn("REVOKE CREATE ON SCHEMA public FROM app_test_role", joined)
        self.assertIn(
            "ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM app_test_role",
            joined,
        )
        self.assertFalse(any("GRANT" in stmt for stmt in PUBLIC_SCHEMA_HARDENING))


if __name__ == "__main__":
    unittest.main()
