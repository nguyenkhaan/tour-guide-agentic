import re
import unittest
from pathlib import Path

from src.core.migrations import split_sql_statements

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
UP_PATH = MIGRATIONS_DIR / "0006_auth_conversation_hardening.sql"
DOWN_PATH = MIGRATIONS_DIR / "0006_auth_conversation_hardening.down.sql"

P1_TABLES = ("trip_states", "memory_items", "approval_records", "trace_events")

EXPECTED_ADDED_CONSTRAINTS = {
    "ck_users_email_normalized",
    "ck_users_password_hash_length",
    "ck_users_timestamps",
    "ck_user_sessions_refresh_token_hash_length",
    "ck_user_sessions_expiry",
    "ck_user_sessions_revoked",
    "ck_user_sessions_last_used",
    "ck_agent_sessions_archived",
    "uq_agent_sessions_id_owner",
    "fk_messages_agent_session_owner",
    "ck_media_files_deleted",
    "fk_trip_states_user",
    "fk_memory_items_user",
    "fk_approval_records_user",
    "fk_trace_events_user",
}

ADD_CONSTRAINT = re.compile(r"add constraint ([a-z_]+)")
DROP_CONSTRAINT = re.compile(r"drop constraint (?:if exists )?([a-z_]+)")


def _function_body(statements: list[str]) -> str:
    return next(s for s in statements if s.startswith("create function purge_expired_records"))


class AuthConversationHardeningMigrationTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.assertTrue(UP_PATH.is_file(), "forward migration 0006 is required")
        self.assertTrue(DOWN_PATH.is_file(), "rollback migration 0006 is required")
        self.up = [s.lower() for s in split_sql_statements(UP_PATH.read_text(encoding="utf-8"))]
        self.down = [s.lower() for s in split_sql_statements(DOWN_PATH.read_text(encoding="utf-8"))]
        self.up_sql = "\n".join(self.up)
        self.down_sql = "\n".join(self.down)

    def test_no_supabase_auth_policy_or_grant(self) -> None:
        for name, sql in (("up", self.up_sql), ("down", self.down_sql)):
            with self.subTest(direction=name):
                self.assertNotIn("auth.uid()", sql)
                self.assertNotIn("create policy", sql)
                self.assertNotRegex(sql, r"\bgrant\b")

    def test_forward_adds_expected_constraints(self) -> None:
        self.assertEqual(set(ADD_CONSTRAINT.findall(self.up_sql)), EXPECTED_ADDED_CONSTRAINTS)

    def test_owner_foreign_keys_cascade_to_users_for_p1_tables(self) -> None:
        for table in P1_TABLES:
            with self.subTest(table=table):
                self.assertRegex(
                    self.up_sql,
                    rf"alter table {table}\s+add constraint fk_{table}_user\s+"
                    r"foreign key \(user_id\) references users \(user_id\) on delete cascade",
                )

    def test_forward_never_drops_or_retypes_tables_or_columns(self) -> None:
        self.assertNotRegex(self.up_sql, r"drop table|drop column|alter column|truncate")

    def test_rollback_removes_every_added_constraint(self) -> None:
        dropped = set(DROP_CONSTRAINT.findall(self.down_sql))
        self.assertLessEqual(EXPECTED_ADDED_CONSTRAINTS, dropped)
        # The 0005 single-column FK replaced by 0006 is restored on rollback.
        self.assertIn("add constraint fk_messages_agent_session\n", self.down_sql + "\n")

    def test_rollback_never_touches_p1_columns_or_rows(self) -> None:
        # The purge function body is only redefined here, not executed.
        executed = "\n".join(s for s in self.down if "purge_expired_records" not in s)
        self.assertNotRegex(
            executed, r"drop table|drop column|alter column|truncate|delete from|update "
        )
        for table in P1_TABLES:
            for statement in self.down:
                if statement.startswith(f"alter table {table} "):
                    with self.subTest(statement=statement):
                        self.assertRegex(
                            statement, rf"^alter table {table} drop constraint if exists fk_"
                        )

    def test_retention_purges_expired_sessions_only(self) -> None:
        body = _function_body(self.up)
        self.assertIn("purged_sessions int", body)
        self.assertIn("delete from user_sessions\n    where expires_at < p_now", body)
        for table in ("messages", "agent_sessions", "media_files", "user_profiles", "users "):
            with self.subTest(table=table):
                self.assertNotIn(f"delete from {table}", body)

    def test_rollback_restores_four_counter_purge_function(self) -> None:
        body = _function_body(self.down)
        self.assertNotIn("purged_sessions", body)
        self.assertNotIn("user_sessions", body)
        for column in ("purged_trips", "purged_memories", "purged_approvals", "purged_traces"):
            self.assertIn(column, body)

    def test_data_api_roles_and_public_lose_access(self) -> None:
        self.assertIn(
            "revoke all on function purge_expired_records(timestamptz) from public",
            self.up_sql,
        )
        for role in ("anon", "authenticated", "service_role"):
            self.assertIn(f"'{role}'", self.up_sql)
        self.assertIn("schema_migrations from %i", self.up_sql)
        self.assertIn("alter default privileges in schema %i revoke all on tables", self.up_sql)


if __name__ == "__main__":
    unittest.main()
