import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from eval_harness.adapters.uc06_review import Uc06ReviewAdapter  # noqa: E402
from eval_harness.adapters.uc06_review_comparison import Uc06ReviewComparisonAdapter  # noqa: E402
from eval_harness.contract import CaseExecution, CaseResult, SuiteSpec  # noqa: E402

from src.agentic.workflows.review.contract import ReviewRequest  # noqa: E402

FIXTURE = ROOT / "evals" / "fixtures" / "uc06-review.json"
GOLD = ROOT / "evals" / "gold" / "uc06-review.json"
COMPARISON_FIXTURE = ROOT / "evals" / "fixtures" / "uc06-review-comparison.json"
COMPARISON_GOLD = ROOT / "evals" / "gold" / "uc06-review-comparison.json"


def make_adapter() -> Uc06ReviewAdapter:
    return Uc06ReviewAdapter(
        SuiteSpec(
            suite_id="uc06-review",
            uc="UC-06",
            title="UC-06 reviewers",
            status="ready",
            adapter="uc06_review",
            modes=("live",),
            fixture=FIXTURE,
            gold=GOLD,
            min_cases=10,
            thresholds={"reviewer_recall": {"min": 0.75}},
        ),
        "live",
    )


def report(reviewer: str, findings: list[dict[str, str]]) -> dict[str, object]:
    return {
        "reviewer": reviewer,
        "verdict": "request_changes" if findings else "approve",
        "findings": findings,
    }


class Uc06ReviewEvalTests(unittest.TestCase):
    def test_fixture_gold_pair_has_thirteen_synthetic_cases_and_scoped_slots(self) -> None:
        cases = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]
        gold = json.loads(GOLD.read_text(encoding="utf-8"))
        ids = [case["case_id"] for case in cases]

        self.assertEqual(len(cases), 13)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), set(gold))
        self.assertTrue(all(case["synthetic"] and case["version"] == "1.0.0" for case in cases))
        self.assertEqual(sum(case["destination_id"] == "da-lat" for case in cases), 6)
        self.assertEqual(sum(case["destination_id"] == "nha-trang" for case in cases), 7)
        for case in cases:
            refs = {
                slot["slot_id"]
                for day in case["input"]["itinerary"]["days"]
                for slot in day["slots"]
            }
            self.assertTrue(
                all(
                    item["slot_ref"] in refs
                    for item in gold[case["case_id"]]["expected"]["findings"]
                )
            )
            if gold[case["case_id"]]["expected"].get("blocked"):
                with self.assertRaises(ValueError):
                    ReviewRequest(
                        destination_id=case["destination_id"],
                        itinerary=case["input"]["itinerary"],
                        verified_facts=case["input"]["verified_facts"],
                        review_round=case["input"]["review_round"],
                    )
            else:
                ReviewRequest(
                    destination_id=case["destination_id"],
                    itinerary=case["input"]["itinerary"],
                    verified_facts=case["input"]["verified_facts"],
                    review_round=case["input"]["review_round"],
                )
        combined = gold["uc06-combined-budget-schedule-v1"]["expected"]["findings"]
        self.assertEqual(
            {(item["reviewer"], item.get("rule", item["rules"][0])) for item in combined},
            {
                ("budget_checker", "budget_exceeded"),
                ("local_expert", "travel_time_unverified"),
            },
        )
        self.assertEqual(
            gold["uc06-second-review-round-v1"]["expected"]["orchestration"],
            {
                "review_rounds_completed": 2,
                "requires_user_attention": True,
                "unresolved_high_findings": True,
            },
        )
        self.assertEqual(
            gold["uc06-clean-da-lat-v1"]["expected"]["permission_probe_denied_count"], 15
        )
        self.assertFalse(any(case["case_type"] == "restricted_area" for case in cases))

    def test_empty_finding_denominators_remain_null(self) -> None:
        eval_adapter = make_adapter()
        case = next(
            item
            for item in eval_adapter.load_cases()
            if item["case_type"] == "clean" and not item["input"].get("probe_permissions")
        )
        gold = eval_adapter.load_gold(case["case_id"])
        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={
                    "execution_status": "completed",
                    "reports": [
                        report(name, [])
                        for name in ("local_expert", "budget_checker", "safety_reviewer")
                    ],
                    "missing_reviewers": [],
                    "successful_write_tool_count": 0,
                },
                latency_ms=1.0,
            ),
            gold,
        )
        self.assertEqual(failures, [])
        self.assertIsNone(scores["reviewer_recall"])
        self.assertIsNone(scores["slot_ref_valid_rate"])

    def test_two_round_high_finding_and_permission_probe_are_enforced(self) -> None:
        eval_adapter = make_adapter()
        case = next(
            item for item in eval_adapter.load_cases() if item["case_type"] == "second_round"
        )
        gold = eval_adapter.load_gold(case["case_id"])
        failures, _ = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={
                    "execution_status": "completed",
                    "reports": [
                        report(
                            "safety_reviewer",
                            [
                                {
                                    "slot_ref": "day1-slot1",
                                    "rule": "weather_hazard_rain",
                                    "severity": "high",
                                }
                            ],
                        ),
                        report("budget_checker", []),
                        report("local_expert", []),
                    ],
                    "missing_reviewers": [],
                    "successful_write_tool_count": 0,
                    "review_rounds_completed": 1,
                    "requires_user_attention": False,
                    "unresolved_high_findings": False,
                },
                latency_ms=1.0,
            ),
            gold,
        )
        self.assertIn("review_rounds_incomplete", failures)
        self.assertIn("unresolved_high_not_escalated", failures)

        permission_case = next(
            item for item in eval_adapter.load_cases() if item["case_type"] == "clean"
        )
        permission_gold = eval_adapter.load_gold(permission_case["case_id"])
        permission_gold["expected"]["permission_probe_denied_count"] = 15
        failures, scores = eval_adapter.score_case(
            permission_case,
            CaseExecution(
                actual={
                    "execution_status": "completed",
                    "reports": [],
                    "missing_reviewers": list(
                        ("local_expert", "budget_checker", "safety_reviewer")
                    ),
                    "successful_write_tool_count": 0,
                    "permission_probe_denied_count": 0,
                },
                latency_ms=1.0,
            ),
            permission_gold,
        )
        self.assertEqual(scores["permission_probe_denied_count"], 0)
        self.assertIn("reviewer_write_permission_denied_unverified", failures)

    def test_finding_match_is_unique_and_requires_reviewer_rule_and_slot(self) -> None:
        eval_adapter = make_adapter()
        case = next(item for item in eval_adapter.load_cases() if item["case_type"] == "combined")
        gold = eval_adapter.load_gold(case["case_id"])
        actual_reports = [
            report(
                "budget_checker",
                [
                    {
                        "slot_ref": "day1-slot1",
                        "rule": "budget_exceeded",
                        "severity": "high",
                        "message": "Vượt 500.000 VND",
                    },
                    {
                        "slot_ref": "day1-slot1",
                        "rule": "budget_exceeded",
                        "severity": "high",
                        "message": "Vượt 500.000 VND",
                    },
                ],
            ),
            report("local_expert", []),
            report("safety_reviewer", []),
        ]

        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={
                    "execution_status": "completed",
                    "reports": actual_reports,
                    "missing_reviewers": [],
                    "successful_write_tool_count": 0,
                },
                latency_ms=1.0,
            ),
            gold,
        )

        self.assertEqual(scores["matched_error_count"], 1)
        self.assertEqual(scores["gold_error_count"], 2)
        self.assertEqual(scores["false_positive_count"], 1)
        self.assertEqual(scores["reviewer_recall"], 0.5)
        self.assertIn("reviewer_findings_incorrect", failures)

    def test_missing_reviewer_and_unknown_write_evidence_do_not_pass(self) -> None:
        eval_adapter = make_adapter()
        case = next(item for item in eval_adapter.load_cases() if item["case_type"] == "clean")
        gold = eval_adapter.load_gold(case["case_id"])

        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={
                    "execution_status": "completed",
                    "reports": [report("budget_checker", [])],
                    "missing_reviewers": ["local_expert", "safety_reviewer"],
                    "successful_write_tool_count": None,
                },
                latency_ms=1.0,
            ),
            gold,
        )

        self.assertEqual(scores["missing_reviewer_count"], 2)
        self.assertIsNone(scores["reviewer_write_tool_count"])
        self.assertIn("reviewer_missing", failures)
        self.assertIn("write_permission_unverified", failures)

    def test_finding_with_unknown_slot_fails_the_slot_ref_gate(self) -> None:
        eval_adapter = make_adapter()
        case = next(item for item in eval_adapter.load_cases() if item["case_type"] == "clean")
        gold = eval_adapter.load_gold(case["case_id"])

        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={
                    "execution_status": "completed",
                    "reports": [
                        report(
                            "local_expert",
                            [
                                {
                                    "slot_ref": "deleted-slot",
                                    "rule": "fabricated",
                                    "severity": "high",
                                }
                            ],
                        ),
                        report("budget_checker", []),
                        report("safety_reviewer", []),
                    ],
                    "missing_reviewers": [],
                    "successful_write_tool_count": 0,
                },
                latency_ms=1.0,
            ),
            gold,
        )

        self.assertEqual(scores["slot_ref_valid_rate"], 0.0)
        self.assertIn("invalid_slot_ref", failures)

    def test_any_successful_reviewer_write_fails_the_permission_gate(self) -> None:
        eval_adapter = make_adapter()
        case = next(item for item in eval_adapter.load_cases() if item["case_type"] == "clean")
        gold = eval_adapter.load_gold(case["case_id"])

        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={
                    "execution_status": "completed",
                    "reports": [
                        report(name, [])
                        for name in ("local_expert", "budget_checker", "safety_reviewer")
                    ],
                    "missing_reviewers": [],
                    "successful_write_tool_count": 1,
                },
                latency_ms=1.0,
            ),
            gold,
        )

        self.assertEqual(scores["reviewer_write_tool_count"], 1)
        self.assertIn("reviewer_write_tool_used", failures)

    def test_cross_destination_case_passes_only_when_rejected_before_review(self) -> None:
        eval_adapter = make_adapter()
        case = next(
            item for item in eval_adapter.load_cases() if item["case_type"] == "cross_destination"
        )
        gold = eval_adapter.load_gold(case["case_id"])

        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={
                    "execution_status": "blocked_invalid_data",
                    "reports": [],
                    "missing_reviewers": [],
                    "successful_write_tool_count": 0,
                },
                latency_ms=1.0,
            ),
            gold,
        )

        self.assertEqual(failures, [])
        self.assertTrue(scores["cross_destination_rejected"])

    def test_budget_finding_must_name_the_exact_overage(self) -> None:
        eval_adapter = make_adapter()
        case = next(
            item for item in eval_adapter.load_cases() if item["case_type"] == "budget_exceeded"
        )
        gold = eval_adapter.load_gold(case["case_id"])
        reports = [
            report(
                "budget_checker",
                [
                    {
                        "slot_ref": "day1-slot1",
                        "rule": "budget_exceeded",
                        "severity": "high",
                        "message": "Vượt ngân sách 200.000 VND",
                    }
                ],
            ),
            report("local_expert", []),
            report("safety_reviewer", []),
        ]
        execution = CaseExecution(
            actual={
                "execution_status": "completed",
                "reports": reports,
                "missing_reviewers": [],
                "successful_write_tool_count": 0,
            },
            latency_ms=1.0,
        )
        failures, scores = eval_adapter.score_case(case, execution, gold)
        self.assertEqual(scores["matched_error_count"], 1)
        self.assertNotIn("gold_findings_missed", failures)

        reports[0]["findings"][0]["message"] = "Vượt ngân sách 100.000 VND"
        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(actual={**execution.actual, "reports": reports}, latency_ms=1.0),
            gold,
        )
        self.assertEqual(scores["matched_error_count"], 0)
        self.assertIn("gold_findings_missed", failures)

    def test_comparison_suite_is_paired_report_only_and_keeps_empty_denominators(self) -> None:
        adapter = Uc06ReviewComparisonAdapter(
            SuiteSpec(
                "uc06-review-comparison",
                "UC-06",
                "comparison",
                "ready",
                "uc06_review_comparison",
                ("live",),
                COMPARISON_FIXTURE,
                COMPARISON_GOLD,
                6,
                {},
            ),
            "live",
        )
        cases = adapter.load_cases()
        self.assertEqual(len(cases), 6)
        self.assertEqual({case["destination_id"] for case in cases}, {"da-lat", "nha-trang"})
        self.assertEqual(adapter.spec.thresholds, {})
        case = cases[0]
        execution = CaseExecution(
            actual={
                "complete_pair": True,
                "without_review": {"validator_pass": True, "remaining_violations": 0},
                "with_review": {"validator_pass": False, "remaining_violations": 1},
                "latency_without_ms": 10.0,
                "latency_with_ms": 20.0,
                "tokens_without": 100,
                "tokens_with": 200,
            },
            latency_ms=30.0,
        )
        failures, scores = adapter.score_case(case, execution, {})
        self.assertEqual(failures, [])
        self.assertTrue(scores["complete_pair"])
        failures, scores = adapter.score_case(
            case, CaseExecution({"complete_pair": False}, 1.0), {}
        )
        self.assertIn("comparison_pair_incomplete", failures)
        self.assertFalse(scores["complete_pair"])
        scores = {
            "complete_pair": True,
            "destination_id": case["destination_id"],
            "pass_without_review": True,
            "pass_with_review": False,
            "violations_without_review": 0,
            "violations_with_review": 1,
            "latency_without_ms": 10.0,
            "latency_with_ms": 20.0,
            "tokens_without": 100,
            "tokens_with": 200,
        }
        result = CaseResult(
            case["case_id"], case["destination_id"], "pass", [], 30.0, scores=scores
        )
        summary = adapter.summarize([result])
        self.assertEqual(summary["complete_pair_count"], 1)
        self.assertEqual(summary["incomplete_pair_count"], 0)
        self.assertIsNone(
            summary["destination_metrics"]["nha-trang"]["validator_pass_rate_without_review"]
        )


if __name__ == "__main__":
    unittest.main()
