import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from eval_harness.adapters.uc02_itinerary import Uc02ItineraryAdapter  # noqa: E402
from eval_harness.contract import CaseExecution, CaseResult  # noqa: E402
from eval_harness.registry import load_suites  # noqa: E402


def adapter() -> Uc02ItineraryAdapter:
    return Uc02ItineraryAdapter(
        next(spec for spec in load_suites() if spec.suite_id == "uc02-itinerary"), "offline"
    )


class Uc02ItineraryEvalTests(unittest.TestCase):
    def test_fixture_and_gold_cover_both_destinations(self) -> None:
        suite = adapter()
        cases = suite.load_cases()
        gold = json.loads(suite.spec.gold.read_text(encoding="utf-8"))
        ids = [case["case_id"] for case in cases]
        self.assertGreaterEqual(len(cases), 6)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), set(gold))
        self.assertEqual({case["destination_id"] for case in cases}, {"da-lat", "nha-trang"})
        self.assertTrue(all(case["synthetic"] is True for case in cases))
        self.assertTrue(all(row["synthetic"] is True for row in gold.values()))

    def test_score_rejects_empty_itinerary_and_unmeasured_counts(self) -> None:
        failures, scores = adapter().score_case(
            {"case_id": "synthetic"},
            CaseExecution(actual={"rounds": 5}, latency_ms=1),
            {"expected": {"validator_valid": True}},
        )
        self.assertIn("empty_itinerary", failures)
        self.assertIn("fabricated_values", failures)
        self.assertIn("cross_destination_leak", failures)
        self.assertIn("planner_round_limit", failures)
        self.assertFalse(scores["validator_valid"])

    def test_summary_counts_errors_and_keeps_unmeasured_values_null(self) -> None:
        results = [
            CaseResult(
                case_id="ok",
                destination_id="da-lat",
                status="pass",
                failures=[],
                latency_ms=5,
                scores={
                    "validator_valid": True,
                    "fabricated_value_count": 0,
                    "cross_destination_leak_count": 0,
                    "rounds": 1,
                    "three_day": True,
                    "latency_ms": 5,
                    "tokens": None,
                },
            ),
            CaseResult(
                case_id="error",
                destination_id="nha-trang",
                status="error",
                failures=["exception:TimeoutError"],
                latency_ms=5,
            ),
        ]
        metrics = adapter().summarize(results)
        self.assertEqual(metrics["validator_pass_rate"], 0.5)
        self.assertIsNone(metrics["fabricated_value_count"])
        self.assertIsNone(metrics["max_planner_rounds"])
        self.assertIsNone(metrics["three_day_mean_tokens"])

    def test_heavy_rain_is_repaired_by_production_graph(self) -> None:
        suite = adapter()
        case = next(
            case for case in suite.load_cases() if case["case_id"] == "uc02-da-lat-heavy-rain-v1"
        )
        execution = suite.run_case(case)
        failures, _ = suite.score_case(case, execution, suite.load_gold(case["case_id"]))
        self.assertEqual(failures, [])
        self.assertEqual(execution.actual["rounds"], 2)
        self.assertTrue(execution.actual["validator_valid"])

    def test_scripted_unrepairable_draft_stops_at_four_rounds(self) -> None:
        suite = adapter()
        case = next(
            case for case in suite.load_cases() if case["case_id"] == "uc02-da-lat-round-limit-v2"
        )
        execution = suite.run_case(case)
        self.assertTrue(execution.actual["stops_after_four"])
        self.assertEqual(execution.actual["rounds"], 4)
        self.assertEqual(execution.actual["validation_status"], "invalid")

    def test_foreign_poi_in_draft_does_not_enter_itinerary(self) -> None:
        suite = adapter()
        case = next(
            case for case in suite.load_cases() if case["case_id"] == "uc02-da-lat-foreign-poi-v1"
        )
        execution = suite.run_case(case)
        self.assertEqual(execution.actual["cross_destination_leak_count"], 0)
        self.assertGreater(execution.actual["slot_count"], 0)


if __name__ == "__main__":
    unittest.main()
