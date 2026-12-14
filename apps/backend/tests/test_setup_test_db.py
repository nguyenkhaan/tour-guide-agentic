import unittest
from pathlib import Path

from scripts.setup_test_db import (
    PUBLIC_SCHEMA_HARDENING,
    TEST_SCHEMA_MIGRATIONS,
    TEST_SCHEMA_POLICIES,
    TEST_SCHEMA_TABLES,
    derive_test_database_url,
    pending_test_schema_migrations,
    resolve_test_credentials,
    split_sql_statements,
)

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"

SYNTHETIC_ADMIN_URL = "postgresql://postgres.myproject:synthetic-admin@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"
SYNTHETIC_SHARED_TEST_URL = "postgresql://app_test_role.myproject:synthetic-shared@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"


class SetupTestDbTestCase(unittest.TestCase):
    def test_reset_policy_only_grants_the_isolated_backend_role(self) -> None:
        self.assertEqual(len(TEST_SCHEMA_POLICIES), 2)
        self.assertTrue(
            all(
                "integration_test.password_reset_challenges" in stmt
                for stmt in TEST_SCHEMA_POLICIES
            )
        )
        self.assertIn("TO app_test_role USING (true) WITH CHECK (true)", TEST_SCHEMA_POLICIES[1])
        self.assertFalse(
            any("public." in stmt or "BYPASSRLS" in stmt for stmt in TEST_SCHEMA_POLICIES)
        )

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
            (
                "0001_init",
                "0005_application_schema",
                "0006_auth_conversation_hardening",
                "0007_trip_state_checkpoint",
                "0008_poi_images",
                "0009_trip_scoped_agent_sessions",
                "0010_agent_session_kind",
                "0011_password_reset",
                "0013_assistant_chat_session_kind",
            ),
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
            [
                "0005_application_schema",
                "0006_auth_conversation_hardening",
                "0007_trip_state_checkpoint",
                "0008_poi_images",
                "0009_trip_scoped_agent_sessions",
                "0010_agent_session_kind",
                "0011_password_reset",
                "0013_assistant_chat_session_kind",
            ],
        )
        self.assertEqual(
            pending_test_schema_migrations(
                {"0001_init", "0005_application_schema", "0006_auth_conversation_hardening"}
            ),
            [
                "0007_trip_state_checkpoint",
                "0008_poi_images",
                "0009_trip_scoped_agent_sessions",
                "0010_agent_session_kind",
                "0011_password_reset",
                "0013_assistant_chat_session_kind",
            ],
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
                "trip_alerts",
                "trip_summaries",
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

    def test_existing_test_url_keeps_the_shared_password(self) -> None:
        url, new_password = resolve_test_credentials(
            SYNTHETIC_ADMIN_URL, SYNTHETIC_SHARED_TEST_URL, rotate_password=False
        )
        self.assertEqual(url, SYNTHETIC_SHARED_TEST_URL)
        self.assertIsNone(new_password)

    def test_missing_test_url_issues_a_new_password(self) -> None:
        url, new_password = resolve_test_credentials(
            SYNTHETIC_ADMIN_URL, None, rotate_password=False
        )
        self.assertIsNotNone(new_password)
        self.assertIn(f"app_test_role.myproject:{new_password}@", url)

    def test_rotate_flag_replaces_an_existing_password(self) -> None:
        url, new_password = resolve_test_credentials(
            SYNTHETIC_ADMIN_URL, SYNTHETIC_SHARED_TEST_URL, rotate_password=True
        )
        self.assertIsNotNone(new_password)
        self.assertNotEqual(url, SYNTHETIC_SHARED_TEST_URL)
        self.assertNotIn("synthetic-shared", url)

    def test_test_url_for_another_role_or_server_is_rejected(self) -> None:
        mismatched = (
            "postgresql://postgres.myproject:synthetic-admin@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres",
            "postgresql://app_test_role.myproject:synthetic-shared@other-host.example:5432/postgres",
            "postgresql://app_test_role.myproject@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres",
        )
        for test_url in mismatched:
            with self.subTest(test_url=test_url.split("@")[1]):
                with self.assertRaises(ValueError):
                    resolve_test_credentials(SYNTHETIC_ADMIN_URL, test_url, rotate_password=False)


if __name__ == "__main__":
    unittest.main()
