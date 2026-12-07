import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from eval_harness.adapters.uc04_incident import Uc04IncidentAdapter  # noqa: E402
from eval_harness.contract import CaseExecution, CaseResult  # noqa: E402
from eval_harness.registry import load_suites  # noqa: E402


def adapter() -> Uc04IncidentAdapter:
    return Uc04IncidentAdapter(
        next(spec for spec in load_suites() if spec.suite_id == "uc04-incident"), "offline"
    )


ACCEPTED = {
    "http_status": None,
    "status": "awaiting_user",
    "option_count": 2,
    "options_valid": [True, True],
    "changed_days": [1],
    "protected_violations": 0,
    "cross_destination_leaks": 0,
    "model_option_accepted": True,
    "itinerary_unchanged_until_choice": True,
    "checkpoint_node": "incident_awaiting_user",
    "choose_statuses": [200],
    "chosen": True,
    "chosen_matches_option": True,
    "chosen_valid": True,
    "chosen_protected_violations": 0,
    "chosen_duplicate_slots": 0,
    "pending_cleared": True,
    "version_after": 4,
}
GOLD = {
    "expected": {
        "http_status": None,
        "min_options": 1,
        "changed_days": [1],
        "choose_statuses": [200],
        "version_after": 4,
    }
}


class Uc04IncidentEvalTests(unittest.TestCase):
    def test_fixture_and_gold_cover_groups_and_destinations(self) -> None:
        suite = adapter()
        cases = suite.load_cases()
        gold = json.loads(suite.spec.gold.read_text(encoding="utf-8"))
        ids = [case["case_id"] for case in cases]
        incidents = [
            case
            for case in cases
            if case["input"]["group"] == "incident"
            and gold[case["case_id"]]["expected"]["http_status"] is None
        ]
        self.assertGreaterEqual(len(incidents), 8)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), set(gold))
        self.assertEqual({case["destination_id"] for case in cases}, {"da-lat", "nha-trang"})
        self.assertEqual(
            {case["input"]["group"] for case in cases},
            {"incident", "guard", "resume", "compaction"},
        )
        self.assertTrue(all(f"-{case['input']['group']}-" in case["case_id"] for case in cases))
        self.assertTrue(all(case["synthetic"] is True for case in cases))
        self.assertTrue(all(row["synthetic"] is True for row in gold.values()))

    def test_score_counts_protected_violation_and_untriggered_compaction(self) -> None:
        case = {"destination_id": "da-lat", "input": {"group": "compaction"}}
        actual = {**ACCEPTED, "chosen_protected_violations": 1, "compaction": {"triggered": False}}
        gold = {
            "expected": {
                **GOLD["expected"],
                "compaction": True,
                "completed_slot_refs": ["d1-s1"],
                "booked_slot_refs": ["d2-s1"],
            }
        }
        failures, scores = adapter().score_case(
            case, CaseExecution(actual=actual, latency_ms=1), gold
        )
        self.assertIn("protected_slot_violation", failures)
        self.assertIn("compaction_not_triggered", failures)
        self.assertEqual(scores["protected_slot_violations"], 1)
        self.assertFalse(scores["compaction_complete"])

    def test_score_rejects_option_that_fails_revalidation(self) -> None:
        case = {"destination_id": "da-lat", "input": {"group": "incident"}}
        actual = {**ACCEPTED, "options_valid": [False, False]}
        failures, scores = adapter().score_case(
            case, CaseExecution(actual=actual, latency_ms=1), GOLD
        )
        self.assertIn("no_valid_option", failures)
        self.assertFalse(scores["valid_option"])

    def test_summary_keeps_unmeasured_null_and_counts_errors_in_denominator(self) -> None:
        results = [
            CaseResult(
                case_id="uc04-da-lat-resume-once-v1",
                destination_id="da-lat",
                status="error",
                failures=["exception:TimeoutError"],
                latency_ms=1,
            )
        ]
        metrics = adapter().summarize(results)
        self.assertEqual(metrics["resume_correct_rate"], 0.0)
        self.assertIsNone(metrics["compaction_complete_rate"])
        self.assertIsNone(metrics["validator_pass_rate"])
        self.assertIsNone(metrics["protected_slot_violation_count"])

    def test_offline_cases_pass(self) -> None:
        suite = adapter()
        for case in suite.load_cases():
            with self.subTest(case=case["case_id"]):
                execution = suite.run_case(case)
                failures, _ = suite.score_case(case, execution, suite.load_gold(case["case_id"]))
                self.assertEqual(failures, [])


if __name__ == "__main__":
    unittest.main()
