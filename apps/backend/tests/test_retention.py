import unittest
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy.exc import SQLAlchemyError

from scripts.run_retention import run
from src.services.retention_service import PurgeSummary, purge_expired_records


class RetentionServiceTestCase(unittest.IsolatedAsyncioTestCase):
    async def test_purge_expired_records_default_now_uses_utc(self) -> None:
        session = MagicMock()
        mock_result = MagicMock()
        mock_result.mappings.return_value.one.return_value = {
            "purged_trips": 1,
            "purged_memories": 2,
            "purged_approvals": 3,
            "purged_traces": 4,
            "purged_sessions": 5,
        }
        session.execute = AsyncMock(return_value=mock_result)

        summary = await purge_expired_records(session)

        session.execute.assert_awaited_once()
        stmt, params = session.execute.call_args[0]
        self.assertIn("purge_expired_records(:p_now)", str(stmt))
        self.assertIn("p_now", params)
        self.assertIsInstance(params["p_now"], datetime)
        self.assertEqual(params["p_now"].tzinfo, UTC)
        self.assertEqual(
            summary,
            PurgeSummary(
                purged_trips=1,
                purged_memories=2,
                purged_approvals=3,
                purged_traces=4,
                purged_sessions=5,
            ),
        )

    async def test_purge_expired_records_pinned_now_injects_exact_timestamp(self) -> None:
        session = MagicMock()
        mock_result = MagicMock()
        mock_result.mappings.return_value.one.return_value = {
            "purged_trips": 0,
            "purged_memories": 0,
            "purged_approvals": 0,
            "purged_traces": 0,
            "purged_sessions": 0,
        }
        session.execute = AsyncMock(return_value=mock_result)

        pinned_time = datetime(2026, 11, 6, 12, 0, 0, tzinfo=UTC)
        summary = await purge_expired_records(session, now=pinned_time)

        session.execute.assert_awaited_once()
        _, params = session.execute.call_args[0]
        self.assertEqual(params["p_now"], pinned_time)
        self.assertEqual(summary.purged_trips, 0)
        self.assertEqual(summary.purged_memories, 0)
        self.assertEqual(summary.purged_approvals, 0)
        self.assertEqual(summary.purged_traces, 0)
        self.assertEqual(summary.purged_sessions, 0)

    async def test_purge_expired_records_propagates_database_error(self) -> None:
        session = MagicMock()
        session.execute = AsyncMock(side_effect=SQLAlchemyError("Connection closed"))

        with self.assertRaises(SQLAlchemyError):
            await purge_expired_records(session)


class RunRetentionScriptTestCase(unittest.IsolatedAsyncioTestCase):
    async def test_run_success_commits_and_returns_zero(self) -> None:
        mock_session = MagicMock()
        mock_session.commit = AsyncMock()
        mock_session.rollback = AsyncMock()
        mock_session.close = AsyncMock()

        expected_summary = PurgeSummary(
            purged_trips=2,
            purged_memories=5,
            purged_approvals=1,
            purged_traces=12,
            purged_sessions=3,
        )

        with (
            patch("scripts.run_retention.get_sessionmaker", return_value=lambda: mock_session),
            patch(
                "scripts.run_retention.purge_expired_records",
                AsyncMock(return_value=expected_summary),
            ),
        ):
            code = await run()

        self.assertEqual(code, 0)
        mock_session.commit.assert_awaited_once()
        mock_session.rollback.assert_not_awaited()
        mock_session.close.assert_awaited_once()

    async def test_run_failure_on_purge_error_rolls_back_and_returns_one(self) -> None:
        mock_session = MagicMock()
        mock_session.commit = AsyncMock()
        mock_session.rollback = AsyncMock()
        mock_session.close = AsyncMock()

        with (
            patch("scripts.run_retention.get_sessionmaker", return_value=lambda: mock_session),
            patch(
                "scripts.run_retention.purge_expired_records",
                AsyncMock(side_effect=RuntimeError("SQL failure")),
            ),
        ):
            code = await run()

        self.assertEqual(code, 1)
        mock_session.commit.assert_not_awaited()
        mock_session.rollback.assert_awaited_once()
        mock_session.close.assert_awaited_once()

    async def test_run_failure_on_commit_error_rolls_back_and_returns_one(self) -> None:
        mock_session = MagicMock()
        mock_session.commit = AsyncMock(side_effect=SQLAlchemyError("Transaction conflict"))
        mock_session.rollback = AsyncMock()
        mock_session.close = AsyncMock()

        expected_summary = PurgeSummary(
            purged_trips=0,
            purged_memories=0,
            purged_approvals=0,
            purged_traces=0,
            purged_sessions=0,
        )

        with (
            patch("scripts.run_retention.get_sessionmaker", return_value=lambda: mock_session),
            patch(
                "scripts.run_retention.purge_expired_records",
                AsyncMock(return_value=expected_summary),
            ),
        ):
            code = await run()

        self.assertEqual(code, 1)
        mock_session.commit.assert_awaited_once()
        mock_session.rollback.assert_awaited_once()
        mock_session.close.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
