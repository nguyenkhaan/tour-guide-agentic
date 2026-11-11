import re
import unittest
from pathlib import Path

from src.core.migrations import split_sql_statements


MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
UP_PATH = MIGRATIONS_DIR / "0005_application_schema.sql"
DOWN_PATH = MIGRATIONS_DIR / "0005_application_schema.down.sql"

NEW_TABLES = {
    "users",
    "user_sessions",
    "user_profiles",
    "agent_sessions",
    "messages",
    "media_files",
    "trip_alerts",
    "trip_summaries",
    "place_reviews",
    "review_reports",
    "review_moderation_logs",
    "operator_proposals",
    "audit_access_logs",
    "system_configs",
}


class ApplicationSchemaMigrationTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.assertTrue(UP_PATH.is_file(), "forward migration 0005 is required")
        self.assertTrue(DOWN_PATH.is_file(), "rollback migration 0005 is required")
        self.up_statements = split_sql_statements(UP_PATH.read_text(encoding="utf-8"))
        self.down_statements = split_sql_statements(DOWN_PATH.read_text(encoding="utf-8"))

    def test_forward_migration_creates_the_fourteen_new_tables(self) -> None:
        created_tables = set()
        for statement in self.up_statements:
            match = re.match(r"CREATE TABLE ([a-z_]+)", statement, re.IGNORECASE)
            if match:
                created_tables.add(match.group(1).lower())
        self.assertEqual(created_tables, NEW_TABLES)

    def test_forward_migration_removes_supabase_auth_policies(self) -> None:
        normalized = "\n".join(self.up_statements).lower()
        for table_name in (
            "trip_states",
            "memory_items",
            "approval_records",
            "trace_events",
        ):
            with self.subTest(table=table_name):
                self.assertIn(f"alter table {table_name} disable row level security", normalized)
        self.assertNotIn("auth.uid()", normalized)

    def test_forward_migration_declares_expected_constraints_and_indexes(self) -> None:
        normalized = "\n".join(self.up_statements).lower()
        expected_names = {
            "ck_users_role",
            "ck_users_status",
            "ck_user_profiles_budget",
            "ck_messages_role",
            "ck_media_files_byte_size",
            "ck_trip_alerts_severity",
            "ck_trip_summaries_version",
            "ck_place_reviews_rating",
            "uq_review_reports_review_reporter",
            "ck_review_moderation_logs_action",
            "ck_operator_proposals_status",
            "ck_audit_access_logs_outcome",
            "idx_user_sessions_user_expiry",
            "idx_agent_sessions_user_destination_updated",
            "idx_messages_session_created",
            "idx_trip_alerts_owner_status",
            "idx_place_reviews_public_lookup",
            "idx_audit_access_logs_resource_created",
        }
        for name in expected_names:
            with self.subTest(name=name):
                self.assertIn(name, normalized)

    def test_rollback_drops_only_the_fourteen_new_tables(self) -> None:
        dropped_tables = []
        for statement in self.down_statements:
            match = re.match(r"DROP TABLE ([a-z_]+)", statement, re.IGNORECASE)
            if match:
                dropped_tables.append(match.group(1).lower())
        self.assertEqual(set(dropped_tables), NEW_TABLES)
        self.assertEqual(len(dropped_tables), len(NEW_TABLES))


if __name__ == "__main__":
    unittest.main()
