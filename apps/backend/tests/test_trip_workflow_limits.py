# Kiểm tra giới hạn vòng dùng chung của graph điều phối trip (spec PS2.3.2).
import unittest

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.trip.limits import (
    MAX_PLANNER_ROUNDS,
    MAX_REVIEW_ROUNDS,
    MAX_SCHEMA_REPAIRS,
    ensure_round_available,
)


class TripWorkflowLimitsTests(unittest.TestCase):
    def test_limits_match_spec(self) -> None:
        self.assertEqual(MAX_SCHEMA_REPAIRS, 2)
        self.assertEqual(MAX_PLANNER_ROUNDS, 4)
        self.assertEqual(MAX_REVIEW_ROUNDS, 2)

    def test_planner_round_guard_allows_four_rounds_then_rejects(self) -> None:
        ensure_round_available("planner", 3)
        with self.assertRaises(ToolError) as caught:
            ensure_round_available("planner", 4)
        self.assertEqual(caught.exception.code, "invalid_data")
        self.assertEqual(caught.exception.source, "planner_round_limit")

    def test_review_round_guard_rejects_third_round(self) -> None:
        ensure_round_available("review", 1)
        with self.assertRaises(ToolError) as caught:
            ensure_round_available("review", 2)
        self.assertEqual(caught.exception.source, "review_round_limit")


if __name__ == "__main__":
    unittest.main()
