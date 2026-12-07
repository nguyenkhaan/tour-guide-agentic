import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_ROOT = REPOSITORY_ROOT / "scripts"
if str(SCRIPTS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ROOT))

from eval_harness.adapters.uc01_intake import Uc01IntakeAdapter  # noqa: E402
from eval_harness.contract import CaseExecution, CaseResult, SuiteSpec  # noqa: E402
from eval_harness.runner import _check_thresholds, run_suite  # noqa: E402

from src.agentic.trace.events import TraceEvent  # noqa: E402

FIXTURE = REPOSITORY_ROOT / "evals" / "fixtures" / "uc01-intake.json"
GOLD = REPOSITORY_ROOT / "evals" / "gold" / "uc01-intake.json"


def _complete_profile(destination_id: str) -> dict[str, object]:
    return {
        "destination_id": destination_id,
        "requested_destination": None,
        "start_date": "2027-03-10",
        "end_date": "2027-03-12",
        "travelers": {
            "adults": 2,
            "children": [],
            "child_heights_cm": [],
            "mobility_notes": None,
        },
        "budget_vnd": {"total": 5_000_000, "includes": []},
        "interests": ["nature"],
        "pace": "relaxed",
        "transport": None,
        "language": "vi",
        "hard_constraints": [],
        "preferred_poi_ids": [],
        "missing_info": [],
        "route": "plan",
        "lodging": None,
    }


def _trace_events(context, destination_id, route, *, error=False):  # type: ignore[no-untyped-def]
    def event(node, event_type, status="success", **metadata):  # type: ignore[no-untyped-def]
        if status != "success":
            metadata.setdefault("code", "unavailable")
        if event_type == "model_call":
            metadata.update(
                provider="test-provider",
                model="test-pinned-model",
                model_config_version="1.0.0",
                token_source="unavailable",
                cost_status="unavailable",
                attempt=1,
                retry_count=0,
            )
        return TraceEvent(
            run_id=context.run_id,
            user_id=context.user_id,
            destination_id=destination_id,
            node=node,
            event_type=event_type,
            payload={"status": status, "duration_ms": 1.0, **metadata},
        )

    events = [event("intake_input", "workflow_step")]
    if error:
        return events + [
            event("extract_profile", "model_call", "error", operation="extract"),
            event("intake", "workflow_step", "error", operation="intake"),
            event("schema_validation", "validator_run", "error", rule="trip_profile_schema"),
            event("intake_error", "error", "error", code="unavailable"),
        ]
    return events + [
        event("extract_profile", "model_call", operation="extract"),
        event("schema_validation", "validator_run", rule="trip_profile_schema"),
        event("route_profile", "workflow_step", decision=route),
        event("intake", "workflow_step", operation="intake"),
    ]


def adapter() -> Uc01IntakeAdapter:
    return Uc01IntakeAdapter(
        SuiteSpec(
            suite_id="uc01-intake",
            uc="UC-01",
            title="UC-01 intake",
            status="ready",
            adapter="uc01_intake",
            modes=("live",),
            fixture=FIXTURE,
            gold=GOLD,
            min_cases=15,
            thresholds={},
        ),
        "live",
    )


class Uc01IntakeEvalTests(unittest.TestCase):
    def test_fixture_and_gold_cover_all_22_versioned_cases(self) -> None:
        cases = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]
        gold = json.loads(GOLD.read_text(encoding="utf-8"))
        ids = [case["case_id"] for case in cases]

        self.assertEqual(len(cases), 22)
        self.assertEqual(len(set(ids)), 22)
        self.assertEqual(set(ids), set(gold))
        self.assertTrue(all(case["synthetic"] is True for case in cases))
        self.assertTrue(all(case["version"] == "1.0.0" for case in cases))
        self.assertEqual(sum(case["destination_id"] == "da-lat" for case in cases), 10)
        self.assertEqual(sum(case["destination_id"] == "nha-trang" for case in cases), 10)
        self.assertEqual(sum(case["destination_id"] is None for case in cases), 2)

    def test_score_checks_schema_route_constraints_questions_and_trace(self) -> None:
        eval_adapter = adapter()
        case = next(
            case
            for case in eval_adapter.load_cases()
            if case["case_id"] == "uc01-da-lat-complete-v1"
        )
        gold = eval_adapter.load_gold(case["case_id"])
        execution = CaseExecution(
            actual={
                "profile": {
                    "destination_id": "da-lat",
                    "requested_destination": None,
                    "start_date": "2027-03-10",
                    "end_date": "2027-03-12",
                    "travelers": {
                        "adults": 2,
                        "children": [],
                        "child_heights_cm": [],
                        "mobility_notes": None,
                    },
                    "budget_vnd": {"total": 5_000_000, "includes": []},
                    "interests": ["nature"],
                    "pace": "relaxed",
                    "transport": None,
                    "language": "vi",
                    "hard_constraints": [],
                    "preferred_poi_ids": [],
                    "missing_info": [],
                    "route": "plan",
                    "lodging": None,
                },
                "questions": [],
                "trace_complete": True,
            },
            latency_ms=1.0,
        )

        failures, scores = eval_adapter.score_case(case, execution, gold)

        self.assertEqual(failures, [])
        self.assertTrue(scores["schema_valid"])
        self.assertTrue(scores["route_correct"])
        self.assertTrue(scores["hard_constraint_correct"])

    def test_wrong_route_and_missing_trace_fail_the_case(self) -> None:
        eval_adapter = adapter()
        case = next(
            case
            for case in eval_adapter.load_cases()
            if case["case_id"] == "uc01-da-lat-complete-v1"
        )
        gold = eval_adapter.load_gold(case["case_id"])
        actual_profile = {
            "destination_id": "da-lat",
            "start_date": "2027-03-10",
            "end_date": "2027-03-12",
            "travelers": {"adults": 2, "children": []},
            "budget_vnd": {"total": 5_000_000, "includes": []},
            "interests": ["nature"],
            "pace": "relaxed",
            "language": "vi",
            "missing_info": ["budget"],
            "route": "ask_user",
        }

        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={"profile": actual_profile, "questions": [], "trace_complete": False},
                latency_ms=1.0,
            ),
            gold,
        )

        self.assertFalse(scores["route_correct"])
        self.assertIn("route_mismatch", failures)
        self.assertIn("trace_evidence_incomplete", failures)

    def test_hard_constraint_metric_does_not_include_destination_or_verbal_phrases(self) -> None:
        eval_adapter = adapter()
        case = next(
            case
            for case in eval_adapter.load_cases()
            if case["case_id"] == "uc01-da-lat-complete-v1"
        )
        gold = eval_adapter.load_gold(case["case_id"])
        profile = _complete_profile("nha-trang")

        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={"profile": profile, "questions": [], "trace_complete": True},
                latency_ms=1.0,
            ),
            gold,
        )

        self.assertTrue(scores["hard_constraint_correct"])
        self.assertIn("profile_field_mismatch:destination_id", failures)

    def test_constraint_grader_rejects_negation_and_accepts_only_approved_phrases(self) -> None:
        eval_adapter = adapter()
        case = next(
            case
            for case in eval_adapter.load_cases()
            if case["case_id"] == "uc01-da-lat-verbal-constraints-v1"
        )
        gold = eval_adapter.load_gold(case["case_id"])
        profile = _complete_profile("da-lat")
        profile["start_date"] = "2027-09-10"
        profile["end_date"] = "2027-09-12"
        profile["travelers"] = {
            "adults": 2,
            "children": [],
            "child_heights_cm": [],
            "mobility_notes": None,
        }
        profile["budget_vnd"] = {"total": 6_000_000, "includes": []}
        profile["hard_constraints"] = ["không ăn chay", "đi bộ ít nhất 3 km mỗi ngày"]

        failures, _ = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={"profile": profile, "questions": [], "trace_complete": True},
                latency_ms=1.0,
            ),
            gold,
        )

        self.assertIn("hard_constraint_phrases_missing", failures)

        profile["hard_constraints"] = ["ăn chay", "không đi bộ quá 3 km mỗi ngày"]
        failures, _ = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={"profile": profile, "questions": [], "trace_complete": True},
                latency_ms=1.0,
            ),
            gold,
        )
        self.assertNotIn("hard_constraint_phrases_missing", failures)

    def test_family_height_gold_allows_null_clarification_but_rejects_invented_height(self) -> None:
        eval_adapter = adapter()
        case = next(
            case
            for case in eval_adapter.load_cases()
            if case["case_id"] == "uc01-da-lat-family-mobility-v1"
        )
        gold = eval_adapter.load_gold(case["case_id"])
        profile = _complete_profile("da-lat")
        profile.update(
            start_date="2027-09-01",
            end_date="2027-09-03",
            travelers={
                "adults": 2,
                "children": [6],
                "child_heights_cm": [],
                "mobility_notes": None,
            },
            budget_vnd={"total": 7_000_000, "includes": []},
            hard_constraints=["bé không leo nhiều"],
        )

        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={"profile": profile, "questions": [], "trace_complete": True},
                latency_ms=1.0,
            ),
            gold,
        )
        self.assertTrue(scores["route_correct"])
        self.assertNotIn("profile_variant_mismatch", failures)

        profile["travelers"]["child_heights_cm"] = [None]
        profile["missing_info"] = ["child_heights_cm"]
        profile["route"] = "ask_user"
        question = {"field": "child_height_cm", "traveler_index": 0}
        failures, _ = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={"profile": profile, "questions": [question], "trace_complete": True},
                latency_ms=1.0,
            ),
            gold,
        )
        self.assertNotIn("profile_variant_mismatch", failures)

        profile["travelers"]["child_heights_cm"] = [120]
        failures, _ = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={"profile": profile, "questions": [question], "trace_complete": True},
                latency_ms=1.0,
            ),
            gold,
        )
        self.assertIn("profile_variant_mismatch", failures)

    def test_missing_gold_and_empty_metric_denominators_stay_explicit(self) -> None:
        eval_adapter = adapter()
        with self.assertRaises(ValueError):
            eval_adapter.load_gold("unknown-case")
        eval_adapter._cases = {
            "no-hard-or-conflict-cases": {
                "destination_id": None,
                "hard_constraint_case": False,
                "conflict_case": False,
            }
        }

        metrics = eval_adapter.summarize([])

        self.assertIsNone(metrics["hard_constraint_accuracy"])
        self.assertIsNone(metrics["conflict_detected_rate"])

    def test_summary_uses_worst_destination_and_counts_execution_errors(self) -> None:
        eval_adapter = adapter()
        cases = eval_adapter.load_cases()
        results = [
            CaseResult(
                case_id=case["case_id"],
                destination_id=case["destination_id"],
                status="pass",
                failures=[],
                latency_ms=1.0,
                scores={
                    "schema_valid": True,
                    "route_correct": True,
                    "hard_constraint_correct": True,
                    "conflict_detected": True,
                    "trace_complete": True,
                },
            )
            for case in cases
        ]
        failed = next(
            result for result in results if result.case_id == "uc01-nha-trang-complete-v1"
        )
        failed.scores["route_correct"] = False
        failed.status = "fail"
        error = next(result for result in results if result.case_id == "uc01-da-lat-complete-v1")
        error.scores.clear()
        error.status = "error"
        error.error = "http_503"

        # A caught provider error has no final output: it is excluded from schema's denominator,
        # but remains a route miss and an independent execution error.
        error.status = "error"
        error.scores.update(
            schema_valid=None,
            route_correct=False,
            hard_constraint_correct=False,
            trace_complete=False,
        )

        metrics = eval_adapter.summarize(results)

        self.assertEqual(metrics["route_accuracy"], 0.9)
        self.assertEqual(metrics["destination_metrics"]["nha-trang"]["route_rate"], 0.9)
        self.assertEqual(metrics["destination_metrics"]["da-lat"]["route_rate"], 0.9)
        self.assertEqual(metrics["schema_valid_rate"], 1.0)
        self.assertEqual(
            metrics["overall_metrics"]["schema_valid_counts"], {"passed": 21, "total": 21}
        )
        self.assertEqual(metrics["execution_error_count"], 1)
        self.assertEqual(metrics["hard_constraint_accuracy"], 0.9)
        from eval_harness.registry import load_suites

        spec = next(spec for spec in load_suites() if spec.suite_id == "uc01-intake")
        threshold_failures = _check_thresholds(spec, metrics)
        self.assertTrue(
            any(item.startswith("execution_error_count=") for item in threshold_failures)
        )
        self.assertTrue(any(item.startswith("trace_complete_rate=") for item in threshold_failures))

    def test_summary_reports_zero_denominators_as_null_with_counts(self) -> None:
        eval_adapter = adapter()
        eval_adapter._cases = {
            "unsupported": {
                "destination_id": None,
                "hard_constraint_case": False,
                "conflict_case": False,
            }
        }

        metrics = eval_adapter.summarize([])

        self.assertIsNone(metrics["hard_constraint_accuracy"])
        self.assertEqual(
            metrics["overall_metrics"]["hard_constraint_counts"], {"passed": 0, "total": 0}
        )
        self.assertEqual(
            metrics["destination_metrics"]["unsupported"]["conflict_counts"],
            {"passed": 0, "total": 0},
        )

    def test_run_case_sends_only_user_request_to_intake(self) -> None:
        eval_adapter = adapter()
        case = next(
            case
            for case in eval_adapter.load_cases()
            if case["case_id"] == "uc01-da-lat-complete-v1"
        )
        captured: dict[str, object] = {}

        async def fake_intake(_service, context, request_text, **kwargs):
            captured.update(context=context, request_text=request_text, kwargs=kwargs)
            events = _trace_events(context, case["destination_id"], "ask_user")
            profile = SimpleNamespace(
                route="plan",
                destination_id=case["destination_id"],
                model_dump=lambda **_: {"route": "plan"},
            )
            return profile, (), events

        with (
            patch(
                "src.modules.trip_profile.trip_profile_service.TripProfileService._intake",
                fake_intake,
            ),
            patch.dict(
                os.environ,
                {"AGENT_MODEL_PROVIDER": "test-provider", "AGENT_MODEL": "test-pinned-model"},
            ),
        ):
            result = eval_adapter.run_case(case)

        self.assertEqual(captured["request_text"], case["input"]["request_text"])
        self.assertNotIn("selected_destination_id", captured["kwargs"])
        self.assertEqual(result.actual["profile"], {"route": "plan"})
        self.assertFalse(result.actual["trace_complete"])

    def test_execution_error_retains_safe_code_run_and_error_trace(self) -> None:
        eval_adapter = adapter()
        case = next(
            case
            for case in eval_adapter.load_cases()
            if case["case_id"] == "uc01-da-lat-complete-v1"
        )

        async def fail_intake(service, context, request_text, **kwargs):
            del request_text, kwargs
            service.trace_events = _trace_events(
                context,
                case["destination_id"],
                None,
                error=True,
            )
            raise HTTPException(503, "synthetic private provider detail")

        with (
            patch(
                "src.modules.trip_profile.trip_profile_service.TripProfileService._intake",
                fail_intake,
            ),
            patch.dict(
                os.environ,
                {"AGENT_MODEL_PROVIDER": "test-provider", "AGENT_MODEL": "test-pinned-model"},
            ),
        ):
            execution = eval_adapter.run_case(case)

        self.assertEqual(execution.error, "http_503")
        self.assertEqual(execution.actual["execution_error"], "http_503")
        self.assertTrue(execution.actual["trace_complete"])
        self.assertIsNotNone(execution.run_id)
        self.assertNotIn("private provider detail", json.dumps(execution.actual))

    def test_live_suite_requires_explicit_pinned_model_before_cases(self) -> None:
        from eval_harness.registry import load_suites

        spec = next(spec for spec in load_suites() if spec.suite_id == "uc01-intake")
        with patch.dict(os.environ, {}, clear=True):
            result = run_suite(spec, "live")

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.cases, [])
        self.assertIn("pinned", result.reason or "")


if __name__ == "__main__":
    unittest.main()
