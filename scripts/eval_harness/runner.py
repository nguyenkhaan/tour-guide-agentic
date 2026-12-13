"""Run selected suites, apply thresholds, write one structured result file and compare with a baseline."""

import json
import os
import subprocess
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from eval_harness.adapters import ADAPTER_FACTORIES
from eval_harness.adapters.base import SuiteAdapter
from eval_harness.contract import CaseResult, Mode, SuiteResult, SuiteSpec
from eval_harness.metrics import mean, percentile, rate, total
from eval_harness.registry import REPOSITORY_ROOT, load_suites, read_json

RESULTS_DIR = REPOSITORY_ROOT / "evals" / "results"
REPORT_SCHEMA_VERSION = "1.0.0"


def _display(path: Path) -> str:
    return (
        str(path.relative_to(REPOSITORY_ROOT))
        if path.is_relative_to(REPOSITORY_ROOT)
        else str(path)
    )


def _not_ready(spec: SuiteSpec, status: str, reason: str) -> SuiteResult:
    return SuiteResult(
        suite_id=spec.suite_id,
        uc=spec.uc,
        title=spec.title,
        status=status,  # type: ignore[arg-type]
        reason=reason,
        min_cases=spec.min_cases,
        thresholds=spec.thresholds,
    )


def _check_thresholds(spec: SuiteSpec, metrics: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    for name, bounds in spec.thresholds.items():
        value = metrics.get(name)
        if value is None:
            failures.append(f"{name}: chưa đo được")
            continue
        if "min" in bounds and value < bounds["min"]:
            failures.append(f"{name}={value} < {bounds['min']}")
        if "max" in bounds and value > bounds["max"]:
            failures.append(f"{name}={value} > {bounds['max']}")
    return failures


def run_suite(
    spec: SuiteSpec,
    mode: Mode,
    *,
    case_ids: list[str] | None = None,
    on_case_start: Callable[[dict[str, Any]], None] | None = None,
    on_case_result: Callable[[CaseResult], None] | None = None,
) -> SuiteResult:
    """Shared CLI/dashboard execution; callbacks report progress without changing scoring.

    Selected-case runs still load the complete fixture into the adapter. Their suite
    metrics remain subject to the full benchmark requirements, never release evidence.
    """
    if spec.status != "ready" or spec.adapter is None:
        return _not_ready(spec, "not_ready", "Chưa có adapter (status=planned)")
    if mode not in spec.modes:
        return _not_ready(spec, "skipped", f"Suite chỉ chạy ở chế độ {', '.join(spec.modes)}")
    if spec.adapter not in ADAPTER_FACTORIES:
        return _not_ready(spec, "not_ready", f"Adapter '{spec.adapter}' chưa được đăng ký")
    if not spec.fixture.exists():
        return _not_ready(spec, "not_ready", f"Thiếu fixture {_display(spec.fixture)}")
    if not spec.gold.exists():
        return _not_ready(spec, "not_ready", f"Thiếu gold {_display(spec.gold)}")

    adapter = ADAPTER_FACTORIES[spec.adapter](spec, mode)
    try:
        adapter.preflight()
    except ValueError as error:
        return SuiteResult(
            suite_id=spec.suite_id,
            uc=spec.uc,
            title=spec.title,
            status="failed",
            reason=str(error),
            min_cases=spec.min_cases,
            thresholds=spec.thresholds,
            threshold_failures=["preflight_failed"],
        )
    cases = adapter.load_cases()
    if case_ids is not None:
        by_id = {case["case_id"]: case for case in cases}
        if any(case_id not in by_id for case_id in case_ids):
            raise ValueError("Unknown case selection")
        cases = [by_id[case_id] for case_id in case_ids]
    results: list[CaseResult] = []
    for case in cases:
        if on_case_start is not None:
            on_case_start(case)
        result = run_case(adapter, case)
        results.append(result)
        if on_case_result is not None:
            on_case_result(result)
    return summarize_suite(spec, adapter, results)


def run_registered_case(case_id: str, mode: Mode) -> CaseResult | None:
    """Run a registered diagnostic case; None lets old CLI IDs use the legacy path."""
    matches = [
        spec
        for spec in load_suites()
        if spec.fixture.exists()
        and any(case.get("case_id") == case_id for case in read_json(spec.fixture)["cases"])
    ]
    if not matches:
        return None
    if len(matches) != 1:
        raise ValueError("Case ID occurs in multiple suites")
    result = run_suite(matches[0], mode, case_ids=[case_id])
    if not result.cases:
        raise ValueError("Registered case is unavailable in this mode or failed preflight")
    return result.cases[0]


def run_case(adapter: SuiteAdapter, case: dict[str, Any]) -> CaseResult:
    """Execute first, read gold afterwards, and redact exception messages."""
    case_id = case["case_id"]
    started = time.perf_counter()
    try:
        execution = adapter.run_case(case)
        gold = adapter.load_gold(case_id)
        failures, scores = adapter.score_case(case, execution, gold)
        return CaseResult(
            case_id=case_id,
            destination_id=case.get("destination_id"),
            status="fail" if failures else "pass",
            failures=failures,
            latency_ms=execution.latency_ms,
            run_id=execution.run_id,
            execution_kind=execution.execution_kind,
            trace_event_count=execution.trace_event_count,
            tokens=execution.tokens,
            cost_usd=execution.cost_usd,
            error=execution.error,
            scores=scores,
        )
    except Exception as error:  # noqa: BLE001 - one broken case must not stop the suite
        return CaseResult(
            case_id=case_id,
            destination_id=case.get("destination_id"),
            status="error",
            failures=[f"exception:{type(error).__name__}"],
            latency_ms=round((time.perf_counter() - started) * 1000, 3),
            error=type(error).__name__,
        )


def summarize_suite(
    spec: SuiteSpec, adapter: SuiteAdapter, results: list[CaseResult]
) -> SuiteResult:
    """One aggregation and acceptance gate for every entry point."""
    passed = sum(1 for result in results if result.status == "pass")
    metrics: dict[str, Any] = {
        "case_count": len(results),
        "passed": passed,
        "pass_rate": rate(passed, len(results)),
        "mean_latency_ms": mean(result.latency_ms for result in results),
        "p95_latency_ms": percentile((result.latency_ms for result in results), 95),
        "total_tokens": total(result.tokens for result in results),
        "total_cost_usd": total(result.cost_usd for result in results),
    }
    metrics.update(adapter.summarize(results))
    threshold_failures = _check_thresholds(spec, metrics)
    if spec.suite_id == "uc03-narration" and any(result.status != "pass" for result in results):
        threshold_failures.append("UC-03 has failed or unassessed cases; inspect per-case reasons")
    if len(results) < spec.min_cases:
        threshold_failures.insert(0, f"Chỉ có {len(results)} case, cần ít nhất {spec.min_cases}")
    return SuiteResult(
        suite_id=spec.suite_id,
        uc=spec.uc,
        title=spec.title,
        status="failed" if threshold_failures else "passed",
        reason=None,
        min_cases=spec.min_cases,
        thresholds=spec.thresholds,
        metrics=metrics,
        threshold_failures=threshold_failures,
        cases=results,
    )


def _git_state() -> dict[str, Any]:
    def git(*args: str) -> str | None:
        try:
            completed = subprocess.run(
                ["git", *args], cwd=REPOSITORY_ROOT, capture_output=True, text=True, timeout=10
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return completed.stdout.strip() if completed.returncode == 0 else None

    status = git("status", "--porcelain")
    return {
        "commit": git("rev-parse", "HEAD"),
        "dirty": bool(status) if status is not None else None,
    }


def _model_info(mode: Mode) -> dict[str, Any] | None:
    if mode != "live":
        return None
    # Only the provider name and model slug (D-03 asks to pin and record them); never the API key.
    return {
        "provider": os.environ.get("AGENT_MODEL_PROVIDER", "openrouter"),
        "model": os.environ.get("AGENT_MODEL", "openrouter/free"),
    }


def build_report(
    suites: list[SuiteResult], mode: Mode, started_at: datetime, label: str | None
) -> dict[str, Any]:
    ran = [suite for suite in suites if suite.status in {"passed", "failed"}]
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "label": label,
        "mode": mode,
        "started_at": started_at.isoformat(),
        "finished_at": datetime.now(UTC).isoformat(),
        "git": _git_state(),
        "model": _model_info(mode),
        "summary": {
            "suites_total": len(suites),
            "suites_passed": sum(1 for suite in suites if suite.status == "passed"),
            "suites_failed": sum(1 for suite in suites if suite.status == "failed"),
            "suites_not_ready": sum(1 for suite in suites if suite.status == "not_ready"),
            "suites_skipped": sum(1 for suite in suites if suite.status == "skipped"),
            "cases_total": sum(len(suite.cases) for suite in ran),
            "cases_passed": sum(
                1 for suite in ran for case in suite.cases if case.status == "pass"
            ),
        },
        "suites": [asdict(suite) for suite in suites],
    }


def compare_with_baseline(report: dict[str, Any], baseline: dict[str, Any]) -> list[dict[str, Any]]:
    """Metric deltas per suite for regression reporting (requirement §6.3)."""
    previous = {suite["suite_id"]: suite for suite in baseline.get("suites", [])}
    rows: list[dict[str, Any]] = []
    for suite in report["suites"]:
        old = previous.get(suite["suite_id"])
        if old is None:
            continue
        if suite["suite_id"] == "uc03-narration":
            current_protocol = suite["metrics"].get("evaluation_protocol", {})
            old_protocol = old.get("metrics", {}).get("evaluation_protocol", {})
            keys = (
                "fixture_version",
                "fixture_sha256",
                "gold_sha256",
                "corpus_sha256",
                "scorer_version",
            )
            if (
                suite["metrics"].get("benchmark_complete") is False
                or old.get("metrics", {}).get("benchmark_complete") is False
                or not all(
                    current_protocol.get(key) and current_protocol.get(key) == old_protocol.get(key)
                    for key in keys
                )
            ):
                rows.append(
                    {
                        "suite_id": suite["suite_id"],
                        "metric": "benchmark_compatibility",
                        "baseline": "different_unversioned_or_incomplete_benchmark",
                        "current": "UC-03 metric deltas omitted: protocol differs or benchmark is incomplete",
                        "delta": None,
                    }
                )
                continue
        for name, value in suite["metrics"].items():
            before = old.get("metrics", {}).get(name)
            if isinstance(value, int | float) and isinstance(before, int | float):
                rows.append(
                    {
                        "suite_id": suite["suite_id"],
                        "metric": name,
                        "baseline": before,
                        "current": value,
                        "delta": round(value - before, 4),
                    }
                )
        if old.get("status") != suite["status"]:
            rows.append(
                {
                    "suite_id": suite["suite_id"],
                    "metric": "status",
                    "baseline": old.get("status"),
                    "current": suite["status"],
                    "delta": None,
                }
            )
    return rows


def default_output_path(mode: Mode, started_at: datetime) -> Path:
    return RESULTS_DIR / f"{started_at.strftime('%Y%m%d-%H%M%S')}-{mode}.json"


def write_report(report: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def format_summary(report: dict[str, Any], output: Path | None) -> str:
    icons = {"passed": "PASS", "failed": "FAIL", "not_ready": "TODO", "skipped": "SKIP"}
    lines = [f"Eval mode={report['mode']} commit={(report['git']['commit'] or '?')[:7]}"]
    lines.append(f"{'':6}{'suite':<22}{'UC':<10}{'cases':>8}  chi tiết")
    for suite in report["suites"]:
        metrics = suite["metrics"]
        cases = f"{metrics['passed']}/{metrics['case_count']}" if metrics else "-"
        detail = suite["reason"] or "; ".join(suite["threshold_failures"]) or "đạt mọi ngưỡng"
        lines.append(
            f"[{icons[suite['status']]}] {suite['suite_id']:<22}{suite['uc']:<10}{cases:>8}  {detail}"
        )
    summary = report["summary"]
    lines.append(
        f"Tổng: {summary['suites_passed']} đạt, {summary['suites_failed']} trượt, "
        f"{summary['suites_not_ready']} chưa sẵn sàng, {summary['suites_skipped']} bỏ qua; "
        f"case {summary['cases_passed']}/{summary['cases_total']}"
    )
    changed = [row for row in report.get("baseline_comparison", []) if row["delta"] != 0]
    if "baseline_comparison" in report:
        lines.append(f"So với baseline: {len(changed)} chỉ số thay đổi")
    for row in changed:
        lines.append(
            f"  Δ {row['suite_id']}.{row['metric']}: {row['baseline']} → {row['current']}"
            + (f" ({row['delta']:+})" if row["delta"] is not None else "")
        )
    if output is not None:
        lines.append(f"Kết quả: {_display(output)}")
    return "\n".join(lines)
