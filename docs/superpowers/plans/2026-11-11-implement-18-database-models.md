thực 

# Implement 18 Database Models and Supabase Migration Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Map all 18 tables in `docs/DATABASE.txt` to SQLAlchemy models, replace the incorrectly named singular model modules with table-matching plural modules, and apply one reviewed migration to the configured Supabase PostgreSQL database.

**Architecture:** `src/models/base_model.py` owns the declarative `Base` and the string enums from `DATABASE.txt`. Each database table has one plural-named module and one singular `*Model` class. PostgreSQL columns remain `VARCHAR` plus `CHECK` constraints rather than native PostgreSQL enum types, so the Python enums do not make future value changes harder. Migration `0005` extends the current four-table schema to 18 tables and removes obsolete `auth.uid()` policies because FastAPI JWT ownership checks are the active authorization boundary.

**Tech Stack:** Python 3.12, SQLAlchemy 2 async mappings, PostgreSQL/Supabase, SQL migrations, `unittest`, uv.

**Source of truth:** `docs/DATABASE.txt`, constrained by `docs/product/decisions.md`, `docs/design/database.md`, and `apps/backend/AGENTS.md`.

## Guardrails

- Preserve the four existing table contracts, retention values, and indexes unless `DATABASE.txt` explicitly changes them.
- Use the exact table, column, enum value, relationship, check, and index names from `DATABASE.txt`.
- Do not add ORM relationships, repositories, triggers, or extra tables that are not needed by the approved schema.
- Do not print `.env` or `DATABASE_URL`; only the migration runner may load it.
- Inspect migration status before writing to Supabase. Apply only after local tests pass and the pending set is exactly the reviewed migration set.
- Never roll back or delete cloud data automatically if migration verification fails.

---

### Task 1: Lock the expected model inventory with failing tests

**Files:**

- Modify: `apps/backend/tests/test_models.py`

- [ ] **Step 1: Add tests for all 18 metadata tables, plural model modules, enum values, primary keys, foreign keys, checks, defaults, and important indexes.**
- [ ] **Step 2: Run `uv run --locked python -m unittest tests.test_models -v` and confirm RED because the 14 new models and renamed modules do not exist yet.**

### Task 2: Add the shared base/enums and all table models

**Files:**

- Add: `apps/backend/src/models/base_model.py`
- Rename: the four singular modules to `trip_states.py`, `memory_items.py`, `approval_records.py`, and `trace_events.py`
- Add: one plural module for each of the other 14 tables declared in `docs/DATABASE.txt`
- Modify: `apps/backend/src/models/__init__.py`
- Remove: `apps/backend/src/models/base.py` after imports are migrated

- [ ] **Step 1: Declare `Base` and all approved `StrEnum` classes in `base_model.py`.**
- [ ] **Step 2: Move the existing four mappings without changing their table contracts.**
- [ ] **Step 3: Implement the remaining 14 mappings with explicit PostgreSQL types, server defaults, checks, foreign keys, delete actions, and indexes.**
- [ ] **Step 4: Export all models/enums from `src.models` and update internal imports.**
- [ ] **Step 5: Run the focused model tests until GREEN.**

### Task 3: Create and validate migration 0005

**Files:**

- Add: `apps/backend/migrations/0005_application_schema.sql`
- Add: `apps/backend/migrations/0005_application_schema.down.sql`
- Add or modify: focused migration tests under `apps/backend/tests/`

- [ ] **Step 1: Add a failing test that requires migration 0005, all 14 new `CREATE TABLE` statements, expected constraints/indexes, and removal of obsolete `auth.uid()` policies.**
- [ ] **Step 2: Write the forward migration in dependency order and the rollback in reverse order. Do not recreate obsolete Supabase Auth policies in normal forward operation.**
- [ ] **Step 3: Run the focused migration tests and model tests until GREEN.**
- [ ] **Step 4: Run the full backend suite with `uv run --locked python -m unittest discover -s tests -v`.**

### Task 4: Check and apply the migration to Supabase

**Files:**

- No source changes expected.

- [ ] **Step 1: Run `uv run --locked python scripts/migrate.py status` using the backend `.env`; verify existing migration history and list every pending version without exposing credentials.**
- [ ] **Step 2: If any unexpected migration is pending or existing schema conflicts with the reviewed baseline, stop without writing and report the mismatch.**
- [ ] **Step 3: Run `uv run --locked python scripts/migrate.py upgrade --target 0005_application_schema` only after the pending set is safe.**
- [ ] **Step 4: Re-run migration status and perform read-only catalog checks confirming all 18 application tables, key constraints, and indexes exist.**

### Task 5: Final consistency review

- [ ] **Step 1: Compare SQLAlchemy metadata and migration DDL against every declaration in `docs/DATABASE.txt`.**
- [ ] **Step 2: Run `git diff --check` and review only the files in this plan.**
- [ ] **Step 3: Report test evidence, applied migration version, schema verification, and any intentionally deferred application behavior.**
