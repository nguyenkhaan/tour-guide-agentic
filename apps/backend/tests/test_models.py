import unittest

from src.models import (
    ApprovalRecordModel,
    Base,
    MemoryItemModel,
    TraceEventModel,
    TripStateModel,
)


def constraint_names(table) -> set[str]:
    return {constraint.name for constraint in table.constraints if constraint.name}


def index_names(table) -> set[str]:
    return {index.name for index in table.indexes}


class ModelMetadataTestCase(unittest.TestCase):
    def test_exactly_the_four_core_mvp_tables_are_mapped(self) -> None:
        self.assertEqual(
            set(Base.metadata.tables),
            {"trip_states", "memory_items", "approval_records", "trace_events"},
        )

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
        self.assertEqual(len(table.foreign_keys), 1)
        foreign_key = next(iter(table.foreign_keys))
        self.assertEqual(foreign_key.ondelete, "CASCADE")
        self.assertLessEqual(
            {
                "uq_approval_idempotency",
                "ck_approval_action",
                "ck_approval_target",
                "ck_approval_price_non_negative",
                "ck_approval_status",
            },
            constraint_names(table),
        )

    def test_trace_event_type_whitelist_is_enforced(self) -> None:
        table = TraceEventModel.__table__
        self.assertIn("ck_trace_event_type", constraint_names(table))
        self.assertIn("idx_trace_events_expiry", index_names(table))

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
