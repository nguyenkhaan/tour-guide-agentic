import asyncio
import json
import unittest
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import UUID

from src.modules.operations.operations_dto import (
    EvalJobCaseProgress,
    EvalJobStatusResponse,
    StartEvalRunRequest,
)
from src.modules.operations.operations_service import (
    EvalJobManager,
    _read_eval_history,
    _save_eval_snapshot,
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

    async def execute(self, statement, values):
        sql = str(statement)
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
