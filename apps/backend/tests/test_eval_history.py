import asyncio
import json
import sys
import tempfile
import threading
import unittest
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID

from fastapi import HTTPException

from src.modules.operations.operations_dto import (
    EvalJobCaseProgress,
    EvalJobStatusResponse,
    StartEvalRunRequest,
)
from src.modules.operations.operations_service import (
    EVAL_CANCELLED_REASON,
    EVAL_INTERRUPTED_REASON,
    EvalJobManager,
    _load_eval_harness,
    _read_eval_history,
    _save_eval_snapshot,
    recover_interrupted_eval_runs,
)


class Result:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self

    def all(self):
        return self.rows


class FakeDatabase:
    def __init__(self):
        self.runs = {}
        self.cases = {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def commit(self):
        pass

    async def rollback(self):
        pass

    async def execute(self, statement, values):
        sql = str(statement)
        if sql.startswith("UPDATE eval_runs"):
            stopped = []
            for row in self.runs.values():
                if row["status"] not in ("queued", "running"):
                    continue
                if "job_id" in values and row["job_id"] != values["job_id"]:
                    continue
                row.update(
                    status="failed",
                    finished_at=datetime.now(UTC),
                    error=values["reason"],
                    current_suite_id=None,
                    current_case_id=None,
                )
                stopped.append({"job_id": row["job_id"]})
            return Result(stopped)
        if sql.startswith("UPDATE eval_run_cases"):
            for row in self.cases.values():
                if row["job_id"] not in values["job_ids"]:
                    continue
                if row["status"] == "pending":
                    row["status"] = "skipped"
                elif row["status"] == "running":
                    row["status"] = "error"
                    row["failures"] = json.loads(values["failures"])
                else:
                    continue
                row["finished_at"] = datetime.now(UTC)
            return Result([])
        if sql.startswith("INSERT INTO eval_runs"):
            row = {
                k: values[k]
                for k in (
                    "job_id",
                    "status",
                    "mode",
                    "suite_id",
                    "requested_case_ids",
                    "started_at",
                    "finished_at",
                    "report_file",
                    "error",
                    "current_suite_id",
                    "current_case_id",
                )
            }
            row["requested_case_ids"] = json.loads(row["requested_case_ids"])
            self.runs[row["job_id"]] = row
        elif sql.startswith("INSERT INTO eval_run_cases"):
            row = dict(values)
            row["failures"] = json.loads(row["failures"])
            self.cases[(row["job_id"], row["ordinal"])] = row
        elif "FROM eval_run_cases" in sql:
            return Result(
                [r for r in self.cases.values() if not values or r["job_id"] == values["job_id"]]
            )
        elif "FROM eval_runs" in sql:
            return Result(
                [r for r in self.runs.values() if not values or r["job_id"] == values["job_id"]]
            )
        else:
            raise AssertionError(sql)
        return Result([])


class EvalHistoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_completed_run_survives_new_manager_and_preserves_cases(self):
        db = FakeDatabase()
        job_id = str(UUID(int=1))
        job = EvalJobStatusResponse(
            job_id=job_id,
            status="completed",
            mode="offline",
            started_at=datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
            cases=[
                EvalJobCaseProgress(
                    suite_id="suite",
                    uc="UC-01",
                    case_id="case",
                    destination_id="da-lat",
                    status="pass",
                    tokens=42,
                    latency_ms=123,
                )
            ],
        )
        with patch("src.db.get_sessionmaker", return_value=lambda: db):
            await _save_eval_snapshot(job)
            history = await _read_eval_history(job_id)
        self.assertEqual(history.items[0].status, "completed")
        self.assertEqual(history.items[0].cases[0].destination_id, "da-lat")
        self.assertEqual(history.items[0].total_tokens, 42)
        self.assertEqual(history.items[0].passed_cases, 1)
        self.assertIsNone(history.items[0].total_cost_usd)

    async def test_invalid_job_id_has_no_results(self):
        db = FakeDatabase()
        with patch("src.db.get_sessionmaker", return_value=lambda: db):
            history = await _read_eval_history("invalid")
        self.assertEqual(history.items, [])

    async def test_offline_case_is_available_after_manager_is_discarded(self):
        db = FakeDatabase()
        manager = EvalJobManager()
        suite = next(s for s in manager.list_catalog().suites if s.suite_id == "uc02-itinerary")
        with patch("src.db.get_sessionmaker", return_value=lambda: db):
            job = await manager.start_run(
                StartEvalRunRequest(
                    mode="offline",
                    suite_id=suite.suite_id,
                    case_ids=[suite.cases[0].case_id],
                    write_report=False,
                )
            )
            for _ in range(200):
                saved = await _read_eval_history(job.job_id)
                if saved.items[0].status in ("completed", "failed"):
                    break
                await asyncio.sleep(0.1)
            self.assertEqual(saved.items[0].status, "completed")
            self.assertEqual(saved.items[0].completed_cases, 1)
            manager.reset()
            saved = await _read_eval_history(job.job_id)
        self.assertEqual(saved.items[0].cases[0].case_id, suite.cases[0].case_id)


def stuck_run(job_id: str, case_statuses: tuple[str, ...]) -> EvalJobStatusResponse:
    return EvalJobStatusResponse(
        job_id=job_id,
        status="running",
        mode="live",
        started_at=datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
        cases=[
            EvalJobCaseProgress(
                suite_id="suite", uc="UC-02", case_id=f"case-{i}", status=case_status
            )
            for i, case_status in enumerate(case_statuses)
        ],
    )


class EvalCancelTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = FakeDatabase()
        session = patch("src.db.get_sessionmaker", return_value=lambda: self.db)
        session.start()
        self.addCleanup(session.stop)

    async def test_cancel_closes_orphaned_run_and_its_unfinished_cases(self):
        job_id = str(UUID(int=11))
        await _save_eval_snapshot(stuck_run(job_id, ("pass", "running", "pending")))

        stopped = await EvalJobManager().cancel_run(job_id)

        self.assertEqual(stopped.status, "failed")
        self.assertEqual(stopped.error, EVAL_CANCELLED_REASON)
        self.assertIsNotNone(stopped.finished_at)
        self.assertEqual([c.status for c in stopped.cases], ["pass", "error", "skipped"])
        self.assertEqual(stopped.cases[1].failures, [EVAL_CANCELLED_REASON])
        self.assertEqual(stopped.completed_cases, 3)

    async def test_cancel_is_idempotent_and_keeps_finished_runs(self):
        job_id = str(UUID(int=12))
        await _save_eval_snapshot(
            EvalJobStatusResponse(
                job_id=job_id,
                status="completed",
                mode="offline",
                started_at=datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
            )
        )
        stopped = await EvalJobManager().cancel_run(job_id)
        self.assertEqual(stopped.status, "completed")
        self.assertIsNone(stopped.error)

    async def test_cancel_unknown_or_malformed_run_is_not_found(self):
        manager = EvalJobManager()
        for job_id in (str(UUID(int=99)), "not-a-uuid"):
            with self.assertRaises(HTTPException) as raised:
                await manager.cancel_run(job_id)
            self.assertEqual(raised.exception.status_code, 404)

    async def test_cancel_all_stops_only_active_runs(self):
        await _save_eval_snapshot(stuck_run(str(UUID(int=21)), ("running",)))
        queued = stuck_run(str(UUID(int=22)), ("pending",)).model_copy(update={"status": "queued"})
        await _save_eval_snapshot(queued)
        done = stuck_run(str(UUID(int=23)), ("pass",)).model_copy(update={"status": "completed"})
        await _save_eval_snapshot(done)

        stopped = await EvalJobManager().cancel_all()

        self.assertEqual(
            sorted(item.job_id for item in stopped.items), [str(UUID(int=21)), str(UUID(int=22))]
        )
        self.assertTrue(all(item.status == "failed" for item in stopped.items))
        self.assertEqual(self.db.runs[UUID(int=23)]["status"], "completed")
        self.assertEqual((await EvalJobManager().cancel_all()).items, [])

    async def test_startup_recovery_marks_interrupted_runs_failed(self):
        job_id = str(UUID(int=31))
        await _save_eval_snapshot(stuck_run(job_id, ("running", "pending")))

        recovered = await recover_interrupted_eval_runs()

        self.assertEqual(recovered, [UUID(int=31)])
        saved = (await _read_eval_history(job_id)).items[0]
        self.assertEqual(saved.status, "failed")
        self.assertEqual(saved.error, EVAL_INTERRUPTED_REASON)
        self.assertEqual([c.status for c in saved.cases], ["error", "skipped"])

    async def test_terminal_run_is_never_overwritten_by_a_late_snapshot(self):
        job_id = str(UUID(int=41))
        await _save_eval_snapshot(stuck_run(job_id, ("running",)))
        await EvalJobManager().cancel_run(job_id)

        await _save_eval_snapshot(stuck_run(job_id, ("pass",)))

        saved = (await _read_eval_history(job_id)).items[0]
        self.assertEqual(saved.status, "failed")
        self.assertEqual(saved.cases[0].status, "error")

    async def test_cancel_stops_live_worker_before_its_next_case(self):
        started = threading.Event()
        release = threading.Event()
        exited = threading.Event()
        executed: list[str] = []

        def blocking_run_suite(spec, mode, *, case_ids, on_case_start, on_case_result):
            try:
                for case_id in case_ids:
                    on_case_start({"case_id": case_id})
                    executed.append(case_id)
                    started.set()
                    release.wait(5)
                    on_case_result(
                        SimpleNamespace(
                            status="pass",
                            tokens=1,
                            cost_usd=None,
                            latency_ms=1.0,
                            run_id=None,
                            failures=[],
                        )
                    )
                return SimpleNamespace(cases=case_ids)
            finally:
                exited.set()

        adapters, contract, metrics, registry, _runner = _load_eval_harness()
        harness = (
            adapters,
            contract,
            metrics,
            registry,
            SimpleNamespace(run_suite=blocking_run_suite),
        )
        manager = EvalJobManager()
        suite = next(s for s in manager.list_catalog().suites if s.suite_id == "uc02-itinerary")
        case_ids = [case.case_id for case in suite.cases[:2]]
        with patch(
            "src.modules.operations.operations_service._load_eval_harness", return_value=harness
        ):
            job = await manager.start_run(
                StartEvalRunRequest(
                    mode="offline", suite_id=suite.suite_id, case_ids=case_ids, write_report=False
                )
            )
            self.assertTrue(await asyncio.to_thread(started.wait, 5))

            stopped = await manager.cancel_run(job.job_id)
            release.set()
            self.assertTrue(await asyncio.to_thread(exited.wait, 5))

        self.assertEqual(stopped.status, "failed")
        self.assertEqual([c.status for c in stopped.cases], ["error", "skipped"])
        # The in-flight case finished after the cancel, but its late result is
        # dropped and the second case never starts.
        self.assertEqual(executed, case_ids[:1])
        saved = (await _read_eval_history(job.job_id)).items[0]
        self.assertEqual([c.status for c in saved.cases], ["error", "skipped"])
        self.assertEqual(manager.get_run(job.job_id).status, "failed")


# Use the real UC03 loader and summarizer, replacing only execution/assessment.
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from eval_harness.adapters import ADAPTER_FACTORIES  # noqa: E402
from eval_harness.adapters.uc03_narration import Uc03NarrationAdapter  # noqa: E402
from eval_harness.contract import CaseExecution  # noqa: E402
from eval_harness.registry import load_suites  # noqa: E402
from eval_harness.runner import run_suite  # noqa: E402


class ParityNarrationAdapter(Uc03NarrationAdapter):
    fail_case = None
    raise_case = None
    preflight_error = False
    order = []

    def preflight(self):
        if self.preflight_error:
            raise ValueError("synthetic preflight failure")

    def run_case(self, case):
        # Regression: a fresh dashboard adapter must initialize its own state.
        assert case["case_id"] in self._case_data
        self.order.append(("run", case["case_id"]))
        if case["case_id"] == self.raise_case:
            raise RuntimeError("private synthetic error message")
        return CaseExecution(actual={}, latency_ms=5.0, tokens=10, cost_usd=0.001)

    def load_gold(self, case_id):
        self.order.append(("gold", case_id))
        return super().load_gold(case_id)

    def score_case(self, case, execution, gold):
        return (
            ["synthetic_missing_fact"] if case["case_id"] == self.fail_case else [],
            {
                "evaluation_status": "scored",
                "recall_at_5": 1.0,
                "precision_at_5": 1.0,
                "mrr_at_5": 1.0,
                "citation_valid": True,
                "no_answer_correct": True,
                "language_match": True,
                "faithfulness": 1.0,
                "prompt_injection_blocked": True,
                "citation_count": 1,
                "citation_exists_count": 1,
                "citation_supported_count": 1,
            },
        )


class EvalEntryPointParityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.spec = next(s for s in load_suites() if s.suite_id == "uc03-narration")
        self.case_ids = [c["case_id"] for c in Uc03NarrationAdapter(self.spec, "live").load_cases()]
        ParityNarrationAdapter.fail_case = None
        ParityNarrationAdapter.raise_case = None
        ParityNarrationAdapter.preflight_error = False
        ParityNarrationAdapter.order = []
        self.factories = patch.dict(ADAPTER_FACTORIES, {"uc03_narration": ParityNarrationAdapter})
        self.factories.start()
        self.addCleanup(self.factories.stop)

    async def dashboard(self, case_ids=None):
        manager = EvalJobManager()
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("src.modules.operations.operations_service.EVAL_RESULTS_DIR", Path(folder)),
            patch(
                "src.modules.operations.operations_service._save_eval_snapshot",
                new_callable=AsyncMock,
            ),
            patch(
                "eval_harness.runner._git_state",
                return_value={"commit": "synthetic", "dirty": False},
            ),
            patch("eval_harness.runner._model_info", return_value=None),
        ):
            job = await manager.start_run(
                StartEvalRunRequest(
                    mode="live", suite_id=self.spec.suite_id, case_ids=case_ids, write_report=True
                )
            )
            for _ in range(500):
                snapshot = manager.get_run(job.job_id)
                if snapshot.status in {"completed", "failed"}:
                    break
                await asyncio.sleep(0.01)
            self.assertEqual(snapshot.status, "completed", snapshot.error)
            reports = list(Path(folder).glob("*.json"))
            report = json.loads(reports[0].read_text(encoding="utf-8")) if reports else None
            return snapshot, report

    async def test_full_dashboard_matches_cli_with_real_uc03_aggregation(self):
        expected = asdict(run_suite(self.spec, "live"))
        ParityNarrationAdapter.order = []
        snapshot, report = await self.dashboard()
        self.assertEqual(snapshot.passed_cases, 36)
        self.assertEqual(report["suites"][0], expected)
        self.assertTrue(report["suites"][0]["metrics"]["benchmark_complete"])
        self.assertEqual(report["summary"]["suites_passed"], 1)
        self.assertEqual(
            ParityNarrationAdapter.order,
            [(phase, cid) for cid in self.case_ids for phase in ("run", "gold")],
        )

    async def test_case_failure_fails_uc03_even_when_numeric_thresholds_pass(self):
        ParityNarrationAdapter.fail_case = self.case_ids[0]
        expected = asdict(run_suite(self.spec, "live"))
        snapshot, report = await self.dashboard()
        self.assertEqual(snapshot.failed_cases, 1)
        self.assertEqual(report["suites"][0], expected)
        self.assertEqual(expected["status"], "failed")
        self.assertTrue(any("failed or unassessed" in f for f in expected["threshold_failures"]))

    async def test_single_case_is_diagnostic_and_does_not_publish_a_suite_report(self):
        snapshot, report = await self.dashboard([self.case_ids[0]])
        self.assertEqual(snapshot.completed_cases, 1)
        self.assertEqual(snapshot.passed_cases, 1)
        self.assertIsNone(snapshot.report_file)
        self.assertIsNone(report)

    async def test_preflight_failure_matches_cli_and_finishes_progress(self):
        ParityNarrationAdapter.preflight_error = True
        expected = asdict(run_suite(self.spec, "live"))
        snapshot, report = await self.dashboard()
        self.assertEqual(report["suites"][0], expected)
        self.assertEqual(snapshot.error_cases, 36)
        self.assertEqual(snapshot.completed_cases, 36)
        self.assertEqual(ParityNarrationAdapter.order, [])

    async def test_case_exception_is_redacted_and_later_cases_continue(self):
        ParityNarrationAdapter.raise_case = self.case_ids[0]
        snapshot, report = await self.dashboard()
        self.assertEqual(snapshot.error_cases, 1)
        self.assertEqual(snapshot.passed_cases, 35)
        self.assertEqual(report["suites"][0]["cases"][0]["failures"], ["exception:RuntimeError"])
        self.assertNotIn("private synthetic error message", json.dumps(report))
        self.assertEqual(report["suites"][0]["status"], "failed")
