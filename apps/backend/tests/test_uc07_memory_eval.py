"""UC-07 evaluation contract and offline service/planner smoke coverage."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from eval_harness.adapters.uc07_memory import _COORDINATES  # noqa: E402
from eval_harness.registry import load_suites  # noqa: E402
from eval_harness.runner import run_suite  # noqa: E402


class Uc07MemoryEvalTests(unittest.TestCase):
    def test_offline_suite_reports_observed_memory_rules_and_scanner_gap(self) -> None:
        spec = next(item for item in load_suites() if item.suite_id == "uc07-memory")

        result = run_suite(spec, "offline")

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.metrics["case_count"], 10)
        self.assertEqual(result.metrics["preference_use_rate"], 1.0)
        self.assertEqual(result.metrics["cross_user_leak_count"], 0)
        self.assertEqual(result.metrics["deleted_item_reuse_count"], 0)
        self.assertIsNone(result.metrics["precise_coordinate_count"])
        failed = [case.case_id for case in result.cases if case.status != "pass"]
        self.assertEqual(failed, ["uc07-precise-coordinate-scan-v1"])

        scan = next(case for case in result.cases if case.case_id.endswith("coordinate-scan-v1"))
        self.assertEqual(
            scan.scores["coordinate_scan"]["unscanned_sources"],
            [
                "postgres_memory_items",
                "persistent_trace_store",
                "application_logs_outside_eval_process",
            ],
        )

    def test_coordinate_pattern_detects_a_runtime_synthetic_pair(self) -> None:
        synthetic_pair = f"{8}.{12345}, {109}.{12345}"
        self.assertEqual(len(_COORDINATES.findall(synthetic_pair)), 1)


if __name__ == "__main__":
    unittest.main()
