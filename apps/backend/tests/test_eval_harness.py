import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPOSITORY_ROOT / "scripts"))

from eval_harness import adapters as adapter_registry  # noqa: E402
from eval_harness.adapters.base import SuiteAdapter  # noqa: E402
from eval_harness.contract import CaseExecution, CaseResult, SuiteSpec  # noqa: E402
from eval_harness.metrics import percentile, rate, recall_at_k  # noqa: E402
from eval_harness.registry import load_suites, select_suites  # noqa: E402
from eval_harness.runner import compare_with_baseline, run_registered_case, run_suite  # noqa: E402


def _spec(tmp: Path, **overrides: Any) -> SuiteSpec:
    values: dict[str, Any] = {
        "suite_id": "fake",
        "uc": "UC-99",
        "title": "fake",
        "status": "ready",
        "adapter": "fake",
        "modes": ("offline",),
        "fixture": tmp / "fixture.json",
        "gold": tmp / "gold.json",
        "min_cases": 2,
        "thresholds": {"pass_rate": {"min": 1.0}, "leaks": {"max": 0}},
    }
    values.update(overrides)
    return SuiteSpec(**values)


class _FakeAdapter(SuiteAdapter):
    calls: list[str] = []

    def run_case(self, case: dict[str, Any]) -> CaseExecution:
        self.calls.append(f"run:{case['case_id']}")
        if case["input"] == "boom":
            raise RuntimeError("private input that must not leak")
        return CaseExecution(actual={"answer": case["input"]}, latency_ms=1.0, tokens=10)

    def load_gold(self, case_id: str) -> dict[str, Any]:
        self.calls.append(f"gold:{case_id}")
        return super().load_gold(case_id)

    def score_case(self, case, execution, gold):  # type: ignore[no-untyped-def]
        ok = execution.actual["answer"] == gold["expected"]
        return ([] if ok else ["wrong_answer"]), {"leak": 0}

    def summarize(self, results: list[CaseResult]) -> dict[str, Any]:
        return {"leaks": sum(result.scores.get("leak", 0) for result in results)}


class EvalHarnessTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp = Path(self.tmp_dir.name)
        _FakeAdapter.calls = []
        adapter_registry.ADAPTER_FACTORIES["fake"] = _FakeAdapter

    def tearDown(self) -> None:
        adapter_registry.ADAPTER_FACTORIES.pop("fake", None)
        self.tmp_dir.cleanup()

    def _write(self, cases: list[dict[str, Any]], gold: dict[str, Any]) -> None:
        (self.tmp / "fixture.json").write_text(json.dumps({"cases": cases}), encoding="utf-8")
        (self.tmp / "gold.json").write_text(json.dumps(gold), encoding="utf-8")

    @staticmethod
    def _case(case_id: str, value: str) -> dict[str, Any]:
        return {"case_id": case_id, "destination_id": "da-lat", "synthetic": True, "input": value}

    def test_registered_suites_are_valid_and_ready_ones_have_known_adapters(self) -> None:
        specs = load_suites()
        self.assertTrue(specs)
        for spec in specs:
            if spec.status == "ready":
                self.assertIn(spec.adapter, adapter_registry.ADAPTER_FACTORIES)
                self.assertTrue(spec.fixture.exists(), spec.suite_id)
                self.assertTrue(spec.gold.exists(), spec.suite_id)
        self.assertEqual({spec.uc for spec in select_suites(specs, None, ["uc-01"])}, {"UC-01"})
        self.assertEqual(len({spec.suite_id for spec in specs}), len(specs))
        with self.assertRaises(ValueError):
            select_suites(specs, ["unknown-suite"], None)

    def test_suites_cannot_point_at_legacy_fixtures_or_gold(self) -> None:
        suite = {
            "suite_id": "old",
            "uc": "UC-01",
            "title": "old",
            "status": "planned",
            "adapter": None,
            "modes": ["offline"],
            "fixture": "evals/legacy/fixtures/cases.json",
            "gold": "evals/gold/cases.json",
        }
        path = self.tmp / "suites.json"
        path.write_text(json.dumps({"suites": [suite]}), encoding="utf-8")
        with self.assertRaises(ValueError):
            load_suites(path)

    def test_gold_is_read_only_after_each_case_runs(self) -> None:
        self._write(
            [self._case("a", "x"), self._case("b", "y")],
            {
                "a": {"synthetic": True, "expected": "x"},
                "b": {"synthetic": True, "expected": "y"},
            },
        )
        result = run_suite(_spec(self.tmp), "offline")
        self.assertEqual(_FakeAdapter.calls, ["run:a", "gold:a", "run:b", "gold:b"])
        self.assertEqual(result.status, "passed")
        self.assertEqual(result.metrics["pass_rate"], 1.0)
        self.assertEqual(result.metrics["total_tokens"], 20)

    def test_failed_threshold_and_case_exception_fail_suite_without_leaking_message(self) -> None:
        self._write(
            [self._case("a", "x"), self._case("b", "boom")],
            {
                "a": {"synthetic": True, "expected": "wrong"},
                "b": {"synthetic": True, "expected": "z"},
            },
        )
        result = run_suite(_spec(self.tmp), "offline")
        self.assertEqual(result.status, "failed")
        self.assertEqual([case.status for case in result.cases], ["fail", "error"])
        self.assertEqual(result.cases[1].failures, ["exception:RuntimeError"])
        self.assertNotIn("private input", json.dumps([vars(case) for case in result.cases]))
        self.assertIn("pass_rate=0.0 < 1.0", result.threshold_failures)

    def test_too_few_cases_fails_suite(self) -> None:
        self._write([self._case("a", "x")], {"a": {"synthetic": True, "expected": "x"}})
        result = run_suite(_spec(self.tmp), "offline")
        self.assertEqual(result.status, "failed")
        self.assertIn("cần ít nhất 2", result.threshold_failures[0])

    def test_registered_case_uses_shared_runner_and_reads_gold_after_execution(self) -> None:
        self._write(
            [self._case("a", "x"), self._case("b", "y")],
            {
                "a": {"synthetic": True, "expected": "x"},
                "b": {"synthetic": True, "expected": "y"},
            },
        )
        with patch("eval_harness.runner.load_suites", return_value=[_spec(self.tmp)]):
            result = run_registered_case("b", "offline")
            self.assertEqual(result.status, "pass")
            self.assertEqual(_FakeAdapter.calls, ["run:b", "gold:b"])
            self.assertIsNone(run_registered_case("legacy-id", "offline"))
            with self.assertRaises(ValueError):
                run_registered_case("b", "live")

    def test_unsynthetic_case_is_rejected(self) -> None:
        case = self._case("a", "x") | {"synthetic": False}
        self._write([case, self._case("b", "y")], {})
        with self.assertRaises(ValueError):
            run_suite(_spec(self.tmp), "offline")

    def test_planned_unsupported_mode_and_missing_files_are_not_run(self) -> None:
        planned = run_suite(_spec(self.tmp, status="planned", adapter=None), "offline")
        self.assertEqual(planned.status, "not_ready")
        self.assertEqual(run_suite(_spec(self.tmp), "live").status, "skipped")
        self.assertEqual(run_suite(_spec(self.tmp), "offline").status, "not_ready")
        self.assertEqual(_FakeAdapter.calls, [])

    def test_metric_helpers_never_invent_zero_for_missing_data(self) -> None:
        self.assertIsNone(rate(0, 0))
        self.assertIsNone(percentile([], 95))
        self.assertIsNone(recall_at_k(["d1"], []))
        self.assertEqual(recall_at_k(["d1", "d2", "d3", "d4", "d5", "d6"], ["d2", "d6"]), 0.5)

    def test_baseline_comparison_reports_metric_and_status_changes(self) -> None:
        current = {"suites": [{"suite_id": "s", "status": "failed", "metrics": {"pass_rate": 0.5}}]}
        baseline = {
            "suites": [{"suite_id": "s", "status": "passed", "metrics": {"pass_rate": 1.0}}]
        }
        rows = compare_with_baseline(current, baseline)
        self.assertIn(
            {
                "suite_id": "s",
                "metric": "pass_rate",
                "baseline": 1.0,
                "current": 0.5,
                "delta": -0.5,
            },
            rows,
        )
        self.assertIn("status", {row["metric"] for row in rows})

    def test_cli_lists_suites_and_rejects_unknown_selection(self) -> None:
        listed = subprocess.run(
            [sys.executable, "scripts/run_eval.py", "--list"],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("uc01-intake", listed.stdout)
        unknown = subprocess.run(
            [sys.executable, "scripts/run_eval.py", "--suite", "missing", "--no-write"],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(unknown.returncode, 2)


if __name__ == "__main__":
    unittest.main()
