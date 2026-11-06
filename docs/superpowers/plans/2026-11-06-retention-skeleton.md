# Retention Procedure & Job Skeleton Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Standardize error handling and logging for the retention purge runner script, and implement a dedicated unit test suite for the retention service and CLI runner.

**Architecture:** The retention architecture consists of a PostgreSQL procedure (`purge_expired_records`), scheduled daily on Supabase via `pg_cron`, wrapped by an async FastAPI service (`retention_service.py`), and executed locally/fallback via a CLI script (`run_retention.py`). This plan hardens `run_retention.py` with standard logging, session rollback, and exit codes, and adds comprehensive unit testing in `test_retention.py` with mock async sessions.

**Tech Stack:** Python 3.12, SQLAlchemy (asyncio), unittest, logging.

**Spec:** `docs/superpowers/specs/2026-11-06-retention-skeleton-design.md`

## Global Constraints

- Python 3.12 compatibility enforced; adhere to existing dependencies in `apps/backend/pyproject.toml`.
- Do not introduce external database dependencies for unit tests; unit tests must execute quickly and reliably offline using mocks.
- Preserve existing SQL procedure `purge_expired_records` in `migrations/0001_init.sql` and `pg_cron` schedule in `migrations/0002_supabase_rls_cron.sql`.
- Follow repository conventions: derived user identity, no plain credentials, retain docstrings and handoff markers for Phase 2.3 and 3.1.

## Review Focus

1. Database execution error in `run_retention.py`: must trigger `session.rollback()`, close the session, log error, and return exit code 1.
2. Commit failure in `run_retention.py`: must trigger `session.rollback()`, close the session, log error, and return exit code 1.
3. Parameter injection in `retention_service.purge_expired_records`: custom `now` parameter must be passed verbatim to SQL text query parameters.
4. Database row mapping in `retention_service.py`: all 4 fields (`purged_trips`, `purged_memories`, `purged_approvals`, `purged_traces`) must map into `PurgeSummary`.
5. Exit code handling in `run_retention.py`: top-level entry point `main` / `raise SystemExit(...)` must pass the integer return code to the OS environment.

---

### Task 1: Standardize Error Handling and Logging in `run_retention.py`

**Files:**
- Modify: `apps/backend/scripts/run_retention.py`

**Steps:**
- [x] Add `logging` configuration and logger `logging.getLogger("retention")`.
- [x] Update `async def run() -> int` to:
  - Setup session via `get_sessionmaker()()`.
  - In `try`: call `purge_expired_records(session)`, call `await session.commit()`, log INFO with summary, return `0`.
  - In `except Exception as exc`: call `await session.rollback()`, log ERROR with exception details, return `1`.
  - In `finally`: call `await session.close()`.
- [x] Ensure the script entry point handles the returned exit code cleanly.

---

### Task 2: Implement Unit Test Suite `tests/test_retention.py`

**Files:**
- Create: `apps/backend/tests/test_retention.py`

**Steps:**
- [x] Create `RetentionServiceTestCase` inheriting `unittest.IsolatedAsyncioTestCase`:
  - `test_purge_expired_records_default_now`: Mock session execute returning valid row mapping, verify executed SQL and `:p_now` parameter is UTC.
  - `test_purge_expired_records_pinned_now`: Pass explicit `datetime(2026, 11, 6, 12, 0, tzinfo=timezone.utc)`, verify `:p_now` parameter matches.
  - `test_purge_expired_records_summary_mapping`: Verify row fields map correctly to `PurgeSummary`.
  - `test_purge_expired_records_propagates_db_error`: Verify `SQLAlchemyError` raised by `session.execute` is not swallowed.
- [x] Create `RunRetentionScriptTestCase` inheriting `unittest.IsolatedAsyncioTestCase`:
  - `test_run_success`: Mock `get_sessionmaker`, mock `purge_expired_records`, assert `session.commit()` called, `session.close()` called, exit code is `0`.
  - `test_run_failure_on_purge_error`: Mock `purge_expired_records` raising `RuntimeError`, assert `session.rollback()` called, `session.close()` called, exit code is `1`.
  - `test_run_failure_on_commit_error`: Mock `session.commit` raising `RuntimeError`, assert `session.rollback()` called, `session.close()` called, exit code is `1`.

---

### Task 3: Test Suite Verification and Clean-up

**Files:**
- Verify: Entire backend test suite

**Steps:**
- [x] Run `cd apps/backend && uv run python -m unittest discover -s tests -v`.
- [x] Verify all tests pass including the new retention tests with 0 failures/errors.
- [x] Verify test execution time remains fast (<1 second total).
- [x] Check git status to ensure working directory is clean and proper files are staged.
