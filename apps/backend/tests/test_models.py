import importlib.util
import unittest

import src.models as model_package
from src.models import (
    AgentSessionModel,
    ApprovalRecordModel,
    Base,
    MemoryItemModel,
    MessageModel,
    TraceEventModel,
    TripStateModel,
)

EXPECTED_TABLE_COLUMNS = {
    "users": {
        "user_id",
        "email",
        "password_hash",
        "password_reset_at",
        "role",
        "status",
        "created_at",
        "updated_at",
    },
    "password_reset_challenges": {
        "user_id",
        "digest",
        "expires_at",
        "requested_at",
        "window_started_at",
        "request_count",
        "attempts",
        "verified",
    },
    "user_sessions": {
        "session_id",
        "user_id",
        "refresh_token_hash",
        "device_label",
        "created_at",
        "last_used_at",
        "expires_at",
        "revoked_at",
    },
    "user_profiles": {
        "user_id",
        "display_name",
        "preferences_json",
        "default_budget_vnd",
        "locale",
        "created_at",
        "updated_at",
    },
    "agent_sessions": {
        "agent_session_id",
        "kind",
        "user_id",
        "trip_id",
        "destination_id",
        "title",
        "summary",
        "status",
        "created_at",
        "updated_at",
        "archived_at",
    },
    "messages": {
        "message_id",
        "agent_session_id",
        "user_id",
        "role",
        "content",
        "citations_json",
        "metadata_json",
        "run_id",
        "created_at",
    },
    "media_files": {
        "media_file_id",
        "user_id",
        "message_id",
        "object_key",
        "original_filename",
        "mime_type",
        "byte_size",
        "purpose",
        "created_at",
        "deleted_at",
    },
    "trip_states": {
        "trip_id",
        "user_id",
        "destination_id",
        "requested_destination",
        "title",
        "start_date",
        "end_date",
        "status",
        "version",
        "state_json",
        "created_at",
        "updated_at",
        "deleted_at",
        "expires_at",
    },
    "memory_items": {
        "memory_id",
        "user_id",
        "scope",
        "destination_id",
        "kind",
        "sensitivity",
        "value",
        "source",
        "consent_at",
        "created_at",
        "updated_at",
        "expires_at",
    },
    "approval_records": {
        "approval_id",
        "user_id",
        "trip_id",
        "destination_id",
        "action",
        "hold_id",
        "booking_id",
        "displayed_price_vnd",
        "idempotency_key",
        "status",
        "created_at",
        "expires_at",
        "used_at",
    },
    "trace_events": {
        "event_id",
        "run_id",
        "feature",
        "trip_id",
        "user_id",
        "destination_id",
        "node",
        "event_type",
        "payload",
        "created_at",
        "expires_at",
    },
    "trip_alerts": {
        "trip_alert_id",
        "trip_id",
        "user_id",
        "destination_id",
        "alert_type",
        "severity",
        "message",
        "source_ref",
        "status",
        "created_at",
        "resolved_at",
    },
    "trip_summaries": {
        "trip_id",
        "user_id",
        "destination_id",
        "summary",
        "generated_from_version",
        "created_at",
    },
    "place_reviews": {
        "place_review_id",
        "user_id",
        "destination_id",
        "poi_id",
        "rating",
        "body",
        "status",
        "created_at",
        "updated_at",
    },
    "review_reports": {
        "review_report_id",
        "place_review_id",
        "reporter_user_id",
        "reason",
        "detail",
        "status",
        "created_at",
        "resolved_at",
    },
    "review_moderation_logs": {
        "review_moderation_log_id",
        "place_review_id",
        "moderator_user_id",
        "action",
        "reason",
        "created_at",
    },
    "operator_proposals": {
        "operator_proposal_id",
        "submitted_by_user_id",
        "destination_id",
        "proposal_type",
        "payload",
        "rationale",
        "status",
        "reviewed_by_user_id",
        "created_at",
        "reviewed_at",
    },
    "audit_access_logs": {
        "audit_access_log_id",
        "actor_user_id",
        "subject_user_id",
        "action",
        "resource_type",
        "resource_id",
        "outcome",
        "metadata",
        "created_at",
    },
    "system_configs": {
        "config_key",
        "value_json",
        "description",
        "updated_by_user_id",
        "updated_at",
    },
    "poi_images": {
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
    },
}

EXPECTED_ENUMS = {
    "UserRole": {"user", "operator", "admin"},
    "UserStatus": {"active", "disabled", "banned"},
    "AgentSessionStatus": {"active", "archived"},
    "MessageRole": {"user", "assistant", "system", "tool"},
    "TripStateStatus": {"draft", "planned", "in_progress", "completed", "cancelled"},
    "MemoryScope": {"global", "destination"},
    "MemorySensitivity": {"normal", "sensitive"},
    "MemoryKind": {
        "dietary_allergy",
        "food_preference",
        "pace",
        "mobility",
        "visited_poi",
        "general_note",
    },
    "ApprovalAction": {"confirm", "cancel"},
    "ApprovalStatus": {"pending", "consumed", "expired", "revoked"},
    "TraceEventType": {
        "workflow_step",
        "model_call",
        "tool_call",
        "skill_call",
        "validator_run",
        "review_finding",
        "approval_decision",
        "checkpoint",
        "compaction",
        "guardrail",
        "error",
    },
    "TripAlertSeverity": {"info", "warning", "critical"},
    "TripAlertStatus": {"open", "resolved", "dismissed"},
    "PlaceReviewStatus": {"private", "pending", "public", "rejected", "hidden"},
    "ReviewReportReason": {"spam", "abuse", "irrelevant", "false_information", "other"},
    "ReviewReportStatus": {"open", "reviewing", "resolved", "rejected"},
    "ReviewModerationAction": {"approve", "reject", "hide", "restore"},
    "OperatorProposalStatus": {"pending", "approved", "rejected", "withdrawn"},
    "AuditOutcome": {"allowed", "denied", "error"},
    "PoiImageStatus": {"verified", "unverified", "unavailable"},
}

EXPECTED_PRIMARY_KEYS = {
    "users": "user_id",
    "password_reset_challenges": "user_id",
    "user_sessions": "session_id",
    "user_profiles": "user_id",
    "agent_sessions": "agent_session_id",
    "messages": "message_id",
    "media_files": "media_file_id",
    "trip_states": "trip_id",
    "memory_items": "memory_id",
    "approval_records": "approval_id",
    "trace_events": "event_id",
    "trip_alerts": "trip_alert_id",
    "trip_summaries": "trip_id",
    "place_reviews": "place_review_id",
    "review_reports": "review_report_id",
    "review_moderation_logs": "review_moderation_log_id",
    "operator_proposals": "operator_proposal_id",
    "audit_access_logs": "audit_access_log_id",
    "system_configs": "config_key",
    "poi_images": "poi_image_id",
}

EXPECTED_FOREIGN_KEYS = {
    ("password_reset_challenges", "user_id", "users.user_id", "CASCADE"),
    ("user_sessions", "user_id", "users.user_id", "CASCADE"),
    ("user_profiles", "user_id", "users.user_id", "CASCADE"),
    ("agent_sessions", "user_id", "users.user_id", "CASCADE"),
    ("agent_sessions", "trip_id", "trip_states.trip_id", "CASCADE"),
    ("agent_sessions", "user_id", "trip_states.user_id", "CASCADE"),
    ("agent_sessions", "destination_id", "trip_states.destination_id", "CASCADE"),
    # 0006: composite same-owner FK messages(agent_session_id, user_id).
    ("messages", "agent_session_id", "agent_sessions.agent_session_id", "CASCADE"),
    ("messages", "user_id", "agent_sessions.user_id", "CASCADE"),
    ("messages", "user_id", "users.user_id", "CASCADE"),
    ("media_files", "user_id", "users.user_id", "CASCADE"),
    ("media_files", "message_id", "messages.message_id", "SET NULL"),
    # 0006: owner FKs on the four P1 tables.
    ("trip_states", "user_id", "users.user_id", "CASCADE"),
    ("memory_items", "user_id", "users.user_id", "CASCADE"),
    ("approval_records", "user_id", "users.user_id", "CASCADE"),
    ("trace_events", "user_id", "users.user_id", "CASCADE"),
    # 0007: child rows reference (trip_id, user_id, destination_id) of their trip.
    ("approval_records", "trip_id", "trip_states.trip_id", "CASCADE"),
    ("approval_records", "user_id", "trip_states.user_id", "CASCADE"),
    ("approval_records", "destination_id", "trip_states.destination_id", "CASCADE"),
    ("trip_alerts", "trip_id", "trip_states.trip_id", "CASCADE"),
    ("trip_alerts", "user_id", "trip_states.user_id", "CASCADE"),
    ("trip_alerts", "destination_id", "trip_states.destination_id", "CASCADE"),
    ("trip_summaries", "trip_id", "trip_states.trip_id", "CASCADE"),
    ("trip_summaries", "user_id", "trip_states.user_id", "CASCADE"),
    ("trip_summaries", "destination_id", "trip_states.destination_id", "CASCADE"),
    ("place_reviews", "user_id", "users.user_id", "CASCADE"),
    ("review_reports", "place_review_id", "place_reviews.place_review_id", "CASCADE"),
    ("review_reports", "reporter_user_id", "users.user_id", "CASCADE"),
    (
        "review_moderation_logs",
        "place_review_id",
        "place_reviews.place_review_id",
        "CASCADE",
    ),
    ("review_moderation_logs", "moderator_user_id", "users.user_id", None),
    ("operator_proposals", "submitted_by_user_id", "users.user_id", None),
    ("operator_proposals", "reviewed_by_user_id", "users.user_id", None),
    ("system_configs", "updated_by_user_id", "users.user_id", None),
}


def constraint_names(table) -> set[str]:
    return {constraint.name for constraint in table.constraints if constraint.name}


def index_names(table) -> set[str]:
    return {index.name for index in table.indexes}


class ModelMetadataTestCase(unittest.TestCase):
    def require_table(self, table_name: str):
        self.assertIn(table_name, Base.metadata.tables)
        return Base.metadata.tables[table_name]

    def test_all_approved_tables_and_columns_are_mapped(self) -> None:
        self.assertEqual(set(Base.metadata.tables), set(EXPECTED_TABLE_COLUMNS))
        for table_name, expected_columns in EXPECTED_TABLE_COLUMNS.items():
            with self.subTest(table=table_name):
                table = self.require_table(table_name)
                self.assertEqual({column.name for column in table.columns}, expected_columns)

    def test_model_files_use_plural_table_names(self) -> None:
        for module_name in ["base_model", *EXPECTED_TABLE_COLUMNS]:
            with self.subTest(module=module_name):
                self.assertIsNotNone(importlib.util.find_spec(f"src.models.{module_name}"))

    def test_base_model_exports_all_database_enums(self) -> None:
        for enum_name, expected_values in EXPECTED_ENUMS.items():
            with self.subTest(enum=enum_name):
                self.assertTrue(hasattr(model_package, enum_name))
                enum_type = getattr(model_package, enum_name)
                self.assertEqual({member.value for member in enum_type}, expected_values)

    def test_primary_keys_match_database_document(self) -> None:
        for table_name, expected_column in EXPECTED_PRIMARY_KEYS.items():
            with self.subTest(table=table_name):
                table = self.require_table(table_name)
                self.assertEqual([column.name for column in table.primary_key], [expected_column])

    def test_foreign_keys_match_database_document(self) -> None:
        actual = {
            (
                table.name,
                foreign_key.parent.name,
                foreign_key.target_fullname,
                foreign_key.ondelete,
            )
            for table in Base.metadata.tables.values()
            for foreign_key in table.foreign_keys
        }
        self.assertEqual(actual, EXPECTED_FOREIGN_KEYS)

    def test_messages_reference_session_of_the_same_owner(self) -> None:
        table = MessageModel.__table__
        constraint = next(
            c for c in table.foreign_key_constraints if c.name == "fk_messages_agent_session_owner"
        )
        self.assertEqual(
            [element.target_fullname for element in constraint.elements],
            ["agent_sessions.agent_session_id", "agent_sessions.user_id"],
        )
        self.assertEqual(constraint.ondelete, "CASCADE")
        self.assertIn("uq_agent_sessions_id_owner", constraint_names(AgentSessionModel.__table__))

    def test_trip_state_columns_match_the_design(self) -> None:
        columns = {column.name for column in TripStateModel.__table__.columns}
        self.assertEqual(
            columns,
            {
                "trip_id",
                "user_id",
                "destination_id",
                "requested_destination",
                "title",
                "start_date",
                "end_date",
                "status",
                "version",
                "state_json",
                "created_at",
                "updated_at",
                "deleted_at",
                "expires_at",
            },
        )

    def test_trip_state_has_the_designated_check_constraints(self) -> None:
        self.assertLessEqual(
            {
                "ck_trip_dates",
                "ck_trip_status",
                "ck_trip_destination_by_status",
                "ck_trip_version_positive",
            },
            constraint_names(TripStateModel.__table__),
        )

    def test_trip_state_partial_indexes_target_active_rows_only(self) -> None:
        table = TripStateModel.__table__
        for name in ("idx_trip_states_user_active", "idx_trip_states_user_dest"):
            self.assertIn(name, index_names(table))
            index = next(i for i in table.indexes if i.name == name)
            where = str(index.dialect_options["postgresql"]["where"]).lower()
            self.assertIn("deleted_at is null", where)

    def test_memory_item_constraints_match_the_design(self) -> None:
        table = MemoryItemModel.__table__
        self.assertLessEqual(
            {"ck_memory_scope", "ck_memory_sensitivity", "ck_memory_kind"},
            constraint_names(table),
        )
        self.assertIn("idx_memory_items_expiry", index_names(table))

    def test_approval_records_cascade_delete_with_the_trip(self) -> None:
        table = ApprovalRecordModel.__table__
        # users owner FK (0006) + three-column same-owner trip FK (0007)
        self.assertEqual(len(table.foreign_keys), 4)
        trip_key = next(
            key for key in table.foreign_keys if key.target_fullname == "trip_states.trip_id"
        )
        self.assertEqual(trip_key.ondelete, "CASCADE")
        self.assertLessEqual(
            {
                "uq_approval_idempotency",
                "ck_approval_action",
                "ck_approval_target",
                "ck_approval_price_non_negative",
                "ck_approval_status",
                "ck_approval_records_used_at",
                "ck_approval_records_lifetime",
            },
            constraint_names(table),
        )

    def test_trip_children_reference_trip_of_the_same_owner_and_destination(self) -> None:
        self.assertIn(
            "uq_trip_states_id_owner_destination", constraint_names(TripStateModel.__table__)
        )
        children = {
            "approval_records": "fk_approval_records_trip_owner",
            "trip_alerts": "fk_trip_alerts_trip_owner",
            "trip_summaries": "fk_trip_summaries_trip_owner",
        }
        for table_name, constraint_name in children.items():
            with self.subTest(table=table_name):
                table = self.require_table(table_name)
                constraint = next(
                    c for c in table.foreign_key_constraints if c.name == constraint_name
                )
                self.assertEqual(
                    [element.target_fullname for element in constraint.elements],
                    [
                        "trip_states.trip_id",
                        "trip_states.user_id",
                        "trip_states.destination_id",
                    ],
                )
                self.assertEqual(constraint.ondelete, "CASCADE")

    def test_trace_event_type_whitelist_is_enforced(self) -> None:
        table = TraceEventModel.__table__
        self.assertIn("ck_trace_event_type", constraint_names(table))
        self.assertIn("ck_trace_events_trip_owner", constraint_names(table))
        self.assertIn("idx_trace_events_expiry", index_names(table))

    def test_new_table_checks_cover_bounded_values(self) -> None:
        expected = {
            "users": {
                "ck_users_role",
                "ck_users_status",
                "ck_users_email_normalized",
                "ck_users_password_hash_length",
                "ck_users_timestamps",
            },
            "user_sessions": {
                "ck_user_sessions_refresh_token_hash_length",
                "ck_user_sessions_expiry",
                "ck_user_sessions_revoked",
                "ck_user_sessions_last_used",
            },
            "user_profiles": {"ck_user_profiles_budget"},
            "agent_sessions": {
                "ck_agent_sessions_status",
                "ck_agent_sessions_archived",
                "ck_agent_sessions_trip_destination",
            },
            "messages": {"ck_messages_role"},
            "media_files": {"ck_media_files_byte_size", "ck_media_files_deleted"},
            "trip_alerts": {
                "ck_trip_alerts_severity",
                "ck_trip_alerts_status",
                "ck_trip_alerts_resolved",
            },
            "trip_summaries": {"ck_trip_summaries_version"},
            "place_reviews": {"ck_place_reviews_rating", "ck_place_reviews_status"},
            "review_reports": {"ck_review_reports_reason", "ck_review_reports_status"},
            "review_moderation_logs": {"ck_review_moderation_logs_action"},
            "operator_proposals": {"ck_operator_proposals_status"},
            "audit_access_logs": {"ck_audit_access_logs_outcome"},
            "poi_images": {
                "ck_poi_images_status",
                "ck_poi_images_verified_requires_source",
                "ck_poi_images_display_order",
            },
        }
        for table_name, expected_names in expected.items():
            with self.subTest(table=table_name):
                self.assertLessEqual(
                    expected_names,
                    constraint_names(self.require_table(table_name)),
                )

    def test_new_table_indexes_match_database_document(self) -> None:
        expected = {
            "users": {"idx_users_email"},
            "user_sessions": {"idx_user_sessions_user_expiry", "idx_user_sessions_expiry"},
            "agent_sessions": {
                "idx_agent_sessions_user_updated",
                "idx_agent_sessions_user_destination_updated",
                "idx_agent_sessions_user_trip_updated",
            },
            "messages": {"idx_messages_session_order", "idx_messages_user_created"},
            "media_files": {"idx_media_files_user_created"},
            "trip_alerts": {"idx_trip_alerts_trip_created", "idx_trip_alerts_owner_status"},
            "trip_summaries": {"idx_trip_summaries_owner_created"},
            "place_reviews": {
                "idx_place_reviews_public_lookup",
                "idx_place_reviews_user_created",
            },
            "review_reports": {"idx_review_reports_status_created"},
            "review_moderation_logs": {
                "idx_review_moderation_logs_review_created",
                "idx_review_moderation_logs_moderator_created",
            },
            "operator_proposals": {
                "idx_operator_proposals_status_created",
                "idx_operator_proposals_destination_created",
            },
            "audit_access_logs": {
                "idx_audit_access_logs_actor_created",
                "idx_audit_access_logs_subject_created",
                "idx_audit_access_logs_resource_created",
            },
            "poi_images": {
                "idx_poi_images_dest_poi",
                "uq_poi_images_primary_per_poi",
            },
        }
        for table_name, expected_names in expected.items():
            with self.subTest(table=table_name):
                self.assertLessEqual(expected_names, index_names(self.require_table(table_name)))

    def test_expiration_defaults_match_retention_ttls(self) -> None:
        expected_ttls = {
            "trip_states": "30 days",
            "approval_records": "10 minutes",
            "trace_events": "14 days",
        }
        for table_name, expected_interval in expected_ttls.items():
            table = Base.metadata.tables[table_name]
            default = table.columns["expires_at"].server_default.arg.text
            self.assertIn(expected_interval, default)


if __name__ == "__main__":
    unittest.main()
