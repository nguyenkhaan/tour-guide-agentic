import asyncio
import json
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from langchain_core.runnables import RunnableLambda

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from eval_harness.adapters import uc06_review as review_eval  # noqa: E402
from eval_harness.adapters import uc06_review_comparison as comparison  # noqa: E402
from eval_harness.adapters.uc06_review import Uc06ReviewAdapter  # noqa: E402
from eval_harness.adapters.uc06_review_comparison import Uc06ReviewComparisonAdapter  # noqa: E402
from eval_harness.contract import CaseExecution, CaseResult, SuiteSpec  # noqa: E402

from src.agentic.runtime.context import AuthenticatedRunContext  # noqa: E402
from src.agentic.skills.registry import SkillRegistry  # noqa: E402
from src.agentic.skills.runner import SkillRunner  # noqa: E402
from src.agentic.state.planning import PlanningState  # noqa: E402
from src.agentic.tools.search_poi.contract import PoiSummary  # noqa: E402
from src.agentic.workflows.planning.contract import PlanningResult  # noqa: E402
from src.agentic.workflows.planning.graph import PlannerAgent  # noqa: E402
from src.agentic.workflows.planning.nodes.enrich_slots import OUTDOOR_TAGS  # noqa: E402
from src.agentic.workflows.planning.nodes.gather_facts import create_gather_facts_node  # noqa: E402
from src.agentic.workflows.planning.nodes.validate_draft import create_validate_draft_node  # noqa: E402
from src.agentic.workflows.planning.review_adapter import PlannerReviewAdapter  # noqa: E402
from src.agentic.workflows.planning_review.graph import PlanningReviewAgent  # noqa: E402
from src.agentic.workflows.review.contract import ReviewerError, ReviewRequest, ReviewWorkflowResult  # noqa: E402
from src.agentic.workflows.review.facts import collect_facts  # noqa: E402
from src.agentic.workflows.review.graph import ReviewAgent  # noqa: E402
from src.shared.itinerary_dto import DayPlanDTO, ItineraryDTO, ValidationResult, Violation  # noqa: E402
from src.shared.trip_profile_dto import TripProfile  # noqa: E402
from tests.test_itinerary_api import _result  # noqa: E402
from tests.test_itinerary_validator import _make_slot  # noqa: E402
from tests.test_uc06_evidence import ControlledReviewerModel, make_runtime  # noqa: E402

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


def make_comparison_adapter() -> Uc06ReviewComparisonAdapter:
    return Uc06ReviewComparisonAdapter(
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


def report(reviewer: str, findings: list[dict[str, str]]) -> dict[str, object]:
    return {
        "reviewer": reviewer,
        "verdict": "request_changes" if findings else "approve",
        "findings": findings,
    }


class Uc06ReviewEvalTests(unittest.TestCase):
    def test_planted_slots_use_planner_outdoor_classification(self):
        registry = review_eval.DestinationRegistry()
        for case in make_adapter().load_cases():
            if case["case_id"] == "uc06-cross-destination-poi-v1":
                continue  # This case deliberately fails the destination boundary before POI lookup.
            for day in case["input"]["itinerary"]["days"]:
                for slot in day["slots"]:
                    with self.subTest(case=case["case_id"], slot=slot["slot_id"]):
                        poi = review_eval.require_poi(
                            registry, case["destination_id"], slot["poi_id"]
                        )
                        self.assertEqual(slot["is_outdoor"], bool(set(poi.tags) & OUTDOOR_TAGS))

    def test_fixture_gold_pair_has_synthetic_cases_and_scoped_slots(self) -> None:
        cases = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]
        gold = json.loads(GOLD.read_text(encoding="utf-8"))
        ids = [case["case_id"] for case in cases]

        self.assertEqual(len(cases), 18)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), set(gold))
        self.assertTrue(
            all(
                case["synthetic"] and case["version"] == gold[case["case_id"]]["version"]
                for case in cases
            )
        )
        self.assertEqual(sum(case["destination_id"] == "da-lat" for case in cases), 8)
        self.assertEqual(sum(case["destination_id"] == "nha-trang" for case in cases), 10)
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
            },
        )
        self.assertEqual(
            gold["uc06-clean-da-lat-v1"]["expected"]["permission_probe_denied_count"], 15
        )
        self.assertEqual(
            {case["case_id"] for case in cases if case["case_type"] == "restricted_area"},
            {
                "uc06-restriction-inside-v1",
                "uc06-restriction-inside-da-lat-v1",
                "uc06-restriction-outside-v1",
                "uc06-restriction-expired-v1",
            },
        )

    def test_restriction_gold_enforces_high_and_request_changes(self) -> None:
        adapter = make_adapter()
        case = next(
            item for item in adapter.load_cases() if item["case_id"] == "uc06-restriction-inside-v1"
        )
        gold = adapter.load_gold(case["case_id"])
        finding = {"rule": "active_restriction", "slot_ref": "day1-slot1", "severity": "high"}
        for verdict, value, expected_failure in (
            ("approve", finding, "reviewer_verdict_incorrect"),
            ("request_changes", {**finding, "severity": "medium"}, "gold_findings_missed"),
            ("request_changes", {**finding, "slot_ref": "wrong-slot"}, "gold_findings_missed"),
        ):
            with self.subTest(verdict=verdict, finding=value):
                failures, _ = adapter.score_case(
                    case,
                    CaseExecution(
                        actual={
                            "execution_status": "completed",
                            "successful_write_tool_count": 0,
                            "reports": [
                                report("local_expert", []),
                                report("budget_checker", []),
                                {**report("safety_reviewer", [value]), "verdict": verdict},
                            ],
                        },
                        latency_ms=1.0,
                    ),
                    gold,
                )
                self.assertIn(expected_failure, failures)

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
        self.assertIn("round_evidence_incomplete", failures)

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

    def test_second_round_scores_rain_and_references_against_each_reviewed_draft(self):
        adapter = make_adapter()
        case = next(c for c in adapter.load_cases() if c["case_type"] == "second_round")
        gold = adapter.load_gold(case["case_id"])
        initial = ItineraryDTO.model_validate(case["input"]["itinerary"])
        day = initial.days[0]
        original = day.slots[0]

        def board(number, rain_ref):
            findings = (
                [
                    {
                        "rule": "weather_hazard_rain",
                        "severity": "high",
                        "slot_ref": rain_ref,
                        "message": "Synthetic rain",
                        "suggestion": "Move indoors",
                    }
                ]
                if rain_ref
                else []
            )
            return ReviewWorkflowResult.model_validate(
                {
                    "review_round": number,
                    "reports": [
                        report("safety_reviewer", findings),
                        report("local_expert", []),
                        report("budget_checker", []),
                    ],
                    "missing_reviewers": [],
                }
            )

        first = board(1, original.slot_id)
        first_evidence = asyncio.run(review_eval._rain_round_evidence(case, initial, first))
        self.assertEqual(first_evidence["rain_exposed"], [original.slot_id])
        for outdoor, reported, attention, expected in (
            (False, None, False, []),
            (True, "new-slot", True, []),
            (True, "new-slot", False, ["unresolved_high_not_escalated"]),
            (
                True,
                None,
                False,
                [
                    "revised_rain_findings_incorrect",
                    "revised_safety_verdict_incorrect",
                    "unresolved_high_not_escalated",
                ],
            ),
            (False, "new-slot", True, ["revised_rain_findings_incorrect"]),
            (True, original.slot_id, True, ["revised_rain_findings_incorrect", "invalid_slot_ref"]),
        ):
            with self.subTest(outdoor=outdoor, reported=reported, attention=attention):
                revised_slot = original.model_copy(
                    update={"slot_id": "new-slot", "is_outdoor": outdoor}
                )
                revised = initial.model_copy(
                    update={"days": (day.model_copy(update={"slots": (revised_slot,)}),)}
                )
                second = asyncio.run(
                    review_eval._rain_round_evidence(case, revised, board(2, reported))
                )
                execution = CaseExecution(
                    {
                        "execution_status": "completed",
                        "reports": [r.model_dump() for r in first.reports],
                        "review_rounds_completed": 2,
                        "round_evidence": [first_evidence, second],
                        "successful_write_tool_count": 0,
                        "requires_user_attention": attention,
                        "unresolved_high_findings": bool(reported),
                    },
                    latency_ms=1,
                )
                failures, scores = adapter.score_case(case, execution, gold)
                self.assertCountEqual(failures, expected)
                self.assertEqual(scores["reviewer_recall"], 1)
                if not expected:
                    self.assertEqual(scores["slot_ref_valid_rate"], 1)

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
        self.assertIs(scores["finding_checks"][0]["expected_overage_in_message"], True)

        reports[0]["findings"][0]["message"] = "Vượt ngân sách 100.000 VND"
        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(actual={**execution.actual, "reports": reports}, latency_ms=1.0),
            gold,
        )
        self.assertIs(scores["finding_checks"][0]["expected_overage_in_message"], False)
        self.assertEqual(scores["matched_error_count"], 0)
        self.assertIn("gold_findings_missed", failures)

    def test_comparison_suite_is_paired_report_only_and_keeps_empty_denominators(self) -> None:
        adapter = make_comparison_adapter()
        cases = adapter.load_cases()
        self.assertEqual(len(cases), 6)
        self.assertEqual({case["destination_id"] for case in cases}, {"da-lat", "nha-trang"})
        self.assertEqual(adapter.spec.thresholds, {})
        case = cases[0]
        execution = CaseExecution(
            actual={
                "complete_pair": True,
                "without_review": {
                    "validator_pass": True,
                    "validation_status": "valid",
                    "remaining_violations": 0,
                },
                "with_review": {
                    "validator_pass": False,
                    "validation_status": "invalid",
                    "remaining_violations": 1,
                    "review_rounds": 0,
                    "missing_reviewers": [],
                    "review_errors": {},
                },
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
        self.assertEqual(scores["review_rounds"], 0)
        self.assertEqual(scores["validation_status_with_review"], "invalid")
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

    def test_comparison_uses_fixture_weather_and_latest_uc02_validation(self) -> None:
        adapter = make_comparison_adapter()
        case = next(case for case in adapter.load_cases() if "da-lat-heavy-rain" in case["case_id"])
        initial = _result(uuid4())
        rainy_day = date.fromisoformat(case["input"]["start_date"]) + timedelta(days=1)
        day = DayPlanDTO(
            day_number=2, date=rainy_day, slots=(_make_slot("d2-s1", is_outdoor=True),)
        )
        clean = initial.model_copy(
            update={
                "itinerary": initial.itinerary.model_copy(update={"days": (day,)}),
                "validation": initial.validation.model_copy(
                    update={"is_valid": True, "status": "valid"}
                ),
            }
        )
        invalid = initial.model_copy(
            update={
                "validation": initial.validation.model_copy(
                    update={
                        "status": "invalid",
                        "violations": (
                            Violation(
                                rule="weather_hazard_thunderstorm",
                                severity="error",
                                slot_ref="d2-s1",
                                message="Synthetic weather failure",
                            ),
                            Violation(
                                rule="day_without_stops",
                                severity="error",
                                message="Synthetic missing day",
                            ),
                        ),
                    }
                )
            }
        )
        revised = invalid.model_copy(
            update={
                "validation": invalid.validation.model_copy(
                    update={"violations": invalid.validation.violations[:1]}
                )
            }
        )
        planner = SimpleNamespace(plan=AsyncMock(side_effect=[invalid, clean, revised]))

        def coordinator(revision, *_args, **_kwargs):
            async def coordinate(draft):
                final_draft = await revision.revise_for_review_findings(
                    draft, (), next_review_round=2
                )
                return SimpleNamespace(
                    draft=final_draft,
                    validation=clean.validation,
                    review_results=(),
                    review_rounds_completed=1,
                    requires_user_attention=True,
                    unresolved_high_findings=False,
                )

            return SimpleNamespace(coordinate=coordinate)

        with (
            patch.object(comparison, "create_agent_runtime"),
            patch.object(comparison, "build_planner_agent", return_value=planner),
            patch.object(comparison, "PlanningReviewAgent", side_effect=coordinator),
            patch.object(comparison, "_Weather", wraps=comparison._Weather) as weather,
        ):
            execution = adapter.run_case(case)

        self.assertEqual(weather.call_args.args[0], "heavy_rain")
        self.assertEqual(planner.plan.await_count, 3)
        failures, scores = adapter.score_case(case, execution, {})
        self.assertEqual(failures, [])
        self.assertFalse(scores["pass_without_review"])
        self.assertFalse(scores["pass_with_review"])
        self.assertEqual(scores["violations_without_review"], 2)
        self.assertEqual(scores["violations_with_review"], 1)

    def test_comparison_excludes_missing_reviewers_from_complete_pairs(self) -> None:
        adapter = make_comparison_adapter()
        case = adapter.load_cases()[0]
        initial = _result(uuid4())
        valid = initial.model_copy(
            update={
                "validation": initial.validation.model_copy(
                    update={"is_valid": True, "status": "valid"}
                )
            }
        )
        partial = ReviewWorkflowResult.model_validate(
            {
                "review_round": 1,
                "reports": [report("local_expert", []), report("budget_checker", [])],
                "missing_reviewers": ["safety_reviewer"],
                "errors": {
                    "safety_reviewer": ReviewerError(
                        code="timeout", source="review", retryable=True
                    )
                },
            }
        )
        coordinator = SimpleNamespace(
            coordinate=AsyncMock(
                return_value=SimpleNamespace(
                    draft=SimpleNamespace(itinerary=valid.itinerary),
                    review_results=(partial,),
                    review_rounds_completed=1,
                    requires_user_attention=True,
                    unresolved_high_findings=False,
                )
            )
        )
        with (
            patch.object(comparison, "create_agent_runtime"),
            patch.object(
                comparison,
                "build_planner_agent",
                return_value=SimpleNamespace(plan=AsyncMock(return_value=valid)),
            ),
            patch.object(comparison, "PlanningReviewAgent", return_value=coordinator),
        ):
            execution = adapter.run_case(case)

        failures, scores = adapter.score_case(case, execution, {})
        self.assertEqual(failures, ["comparison_pair_incomplete"])
        self.assertFalse(scores["complete_pair"])
        self.assertEqual(scores["missing_reviewers"], ["safety_reviewer"])
        self.assertEqual(scores["review_errors"], {"safety_reviewer": "timeout"})
        self.assertEqual(scores["review_error_sources"], {"safety_reviewer": "review"})
        private = partial.model_copy(
            update={
                "errors": {
                    "safety_reviewer": ReviewerError(
                        code="timeout", source="synthetic free text", retryable=True
                    )
                }
            }
        )
        self.assertEqual(review_eval.review_error_sources(private), {"safety_reviewer": "unknown"})
        result = CaseResult(
            case["case_id"], case["destination_id"], "fail", failures, 1.0, scores=scores
        )
        summary = adapter.summarize([result])
        self.assertEqual(summary["incomplete_pair_count"], 1)
        self.assertIsNone(summary["validator_pass_rate_with_review"])


class Uc06FixtureDiagnosticsTests(unittest.IsolatedAsyncioTestCase):
    async def test_budget_facts_retain_both_planted_overages(self):
        adapter = make_adapter()
        for case in adapter.load_cases():
            expected = [
                finding["overage_vnd"]
                for finding in adapter.load_gold(case["case_id"])["expected"]["findings"]
                if "overage_vnd" in finding
            ]
            if not expected:
                continue
            with self.subTest(case=case["case_id"]):
                context = AuthenticatedRunContext(
                    user_id="eval",
                    trip_id=uuid4(),
                    destination_id=case["destination_id"],
                    actor="budget_reviewer",
                )
                runtime = make_runtime(context, AsyncMock(), ControlledReviewerModel())
                tools = review_eval._review_tools(case, review_eval.DestinationRegistry())
                data = case["input"]
                facts = await collect_facts(
                    runtime, tools, "budget_checker", data["itinerary"], data["verified_facts"]
                )
                self.assertEqual([facts["known_overage_vnd"]], expected)
                self.assertEqual(facts["cost_status"], "verified")

    async def test_invalid_model_outputs_remain_missing_after_bounded_repair(self):
        adapter = make_adapter()
        cases = {c["case_id"]: c for c in adapter.load_cases()}
        for case_id, reviewer, reason in (
            ("uc06-lunch-closure-v1", "local_expert", "structured_schema_error"),
            ("uc06-outdoor-rain-v1", "budget_checker", "structured_parse_error"),
        ):
            with self.subTest(case=case_id):

                class MalformedModel(ControlledReviewerModel):
                    def structured(self, schema):
                        fallback = super().structured(schema)

                        async def respond(messages):
                            if json.loads(messages[1].content)["reviewer"] != reviewer:
                                return await fallback.ainvoke(messages)
                            if reason == "structured_parse_error":
                                return {"parsing_error": ValueError(), "parsed": None}
                            return {"parsed": {"reviewer": reviewer, "verdict": "invalid"}}

                        return RunnableLambda(respond)

                def build_runtime(*, context, trace_sink, **_kwargs):
                    return make_runtime(context, trace_sink, MalformedModel())

                with patch.object(review_eval, "create_agent_runtime", side_effect=build_runtime):
                    execution = await adapter._run_case(cases[case_id])
                failures, scores = adapter.score_case(
                    cases[case_id], execution, adapter.load_gold(case_id)
                )
                self.assertIn("reviewer_missing", failures)
                self.assertEqual(scores["review_errors"], {reviewer: "invalid_data"})
                self.assertEqual(scores["review_error_sources"], {reviewer: "model"})
                self.assertEqual(
                    scores["model_output_errors"],
                    [{"reviewer": reviewer, "reason": reason, "round": 1}] * 3,
                )


class Uc06RestrictionEvalTests(unittest.IsolatedAsyncioTestCase):
    async def test_planner_filters_and_validator_blocks_only_active_geofence(self) -> None:
        cases = [
            case for case in make_adapter().load_cases() if case["case_type"] == "restricted_area"
        ]
        for case in cases:
            case_id = case["case_id"]
            inside = case_id in {
                "uc06-restriction-inside-v1",
                "uc06-restriction-inside-da-lat-v1",
            }
            itinerary = ItineraryDTO.model_validate(case["input"]["itinerary"])
            day = itinerary.days[0]
            slot = day.slots[0]
            trip_id = uuid4()
            destination_id = case["destination_id"]
            context = AuthenticatedRunContext(
                user_id="synthetic-uc06-eval", trip_id=trip_id, destination_id=destination_id
            )
            runtime = make_runtime(context, AsyncMock(), ControlledReviewerModel())
            profile = TripProfile.model_validate(
                {
                    "destination_id": destination_id,
                    "start_date": day.date,
                    "end_date": day.date,
                    "travelers": {"adults": 2},
                    "budget_vnd": {"total": 5_000_000},
                    "preferred_poi_ids": [slot.poi_id],
                    "lodging": {"mode": "none"},
                    "route": "plan",
                }
            )
            state: PlanningState = {
                "profile": profile,
                "trip_id": trip_id,
                "round": 1,
                "feedback": [],
                "itinerary": itinerary,
            }
            with self.subTest(case_id=case_id), TemporaryDirectory() as directory:
                registry = review_eval._RestrictionFixtureRegistry(
                    Path(directory), destination_id, case["input"]["restriction_scenario"]
                )
                tools = review_eval._review_tools(case, registry)
                safety = context.model_copy(update={"actor": "safety_reviewer"})
                tool = tools.require("check_restricted_area", safety)
                expected = await tool.ainvoke({"poi_id": slot.poi_id})
                self.assertEqual(expected.status == "active", inside)
                for scoped in (
                    tools.with_knowledge(MagicMock()),
                    tools.with_booking(MagicMock()),
                    tools.with_memory(MagicMock()),
                ):
                    rebound = scoped.require("check_restricted_area", safety)
                    self.assertEqual(await rebound.ainvoke({"poi_id": slot.poi_id}), expected)
                skills = SkillRunner(context, SkillRegistry(), runtime.trace)
                gathered = await create_gather_facts_node(runtime, tools, skills, registry)(state)
                candidates = cast(tuple[PoiSummary, ...], gathered["candidates"])
                self.assertEqual(slot.poi_id not in {poi.poi_id for poi in candidates}, inside)

                result = await create_validate_draft_node(registry)(state)
                validation = result["validation"]
                assert isinstance(validation, ValidationResult)
                matches = [v for v in validation.violations if v.rule == "restricted_area_active"]
                self.assertEqual(
                    [(v.severity, v.slot_ref) for v in matches],
                    [("error", slot.slot_id)] if inside else [],
                )
                self.assertEqual(validation.is_valid, not inside)

                if inside:
                    planner = cast(PlannerAgent, SimpleNamespace())
                    revision = PlannerReviewAdapter(planner, profile, trip_id)
                    planning = PlanningResult(
                        itinerary=itinerary,
                        validation=validation,
                        planner_rounds=1,
                        weather_status={},
                        skill_version="synthetic",
                    )
                    reviewer = cast(ReviewAgent, SimpleNamespace(review=AsyncMock()))
                    outcome = await PlanningReviewAgent(revision, reviewer).coordinate(
                        revision.initial(planning)
                    )
                    self.assertEqual(outcome.validation, validation)
                    self.assertEqual(outcome.review_rounds_completed, 0)
                    self.assertTrue(outcome.requires_user_attention)
                    cast(AsyncMock, reviewer.review).assert_not_awaited()

    async def test_controlled_review_graph_passes_restriction_eval_cases(self) -> None:
        adapter = make_adapter()
        cases = [case for case in adapter.load_cases() if case["case_type"] == "restricted_area"]

        def build_runtime(*, context, trace_sink, **_kwargs):
            return make_runtime(context, trace_sink, ControlledReviewerModel())

        with patch.object(review_eval, "create_agent_runtime", side_effect=build_runtime):
            for case in cases:
                with self.subTest(case_id=case["case_id"]):
                    execution = await adapter._run_case(case)
                    failures, scores = adapter.score_case(
                        case, execution, adapter.load_gold(case["case_id"])
                    )
                    self.assertEqual(failures, [])
                    self.assertEqual(scores["false_positive_count"], 0)
                    inside = case["case_id"] in {
                        "uc06-restriction-inside-v1",
                        "uc06-restriction-inside-da-lat-v1",
                    }
                    self.assertEqual(scores["matched_error_count"], int(inside))


if __name__ == "__main__":
    unittest.main()
