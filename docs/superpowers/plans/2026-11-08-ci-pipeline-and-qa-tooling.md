# CI Pipeline, QA Tooling & Project Startup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Establish hermetic, platform-agnostic CI pipeline checks (secret scan, backend checks, mobile checks) with non-zero exit codes on failure, configure backend (Ruff, Mypy) and mobile (TypeScript, ESLint) QA tools, and update D-12 / README with verified commands to start and test the project.

**Architecture:** A root orchestrator script (`scripts/run-ci.sh`) uses `set -euo pipefail` to sequentially execute secret scanning, backend linting/formatting/typechecking/tests in `apps/backend`, and mobile typechecking/linting/contract/tests in `apps/mobile`. A companion dev script (`scripts/run-dev.sh`) launches backend and mobile services concurrently with signal traps, and a pre-push hook (`.githooks/pre-push`) enforces pre-commit verification without requiring GitHub Actions.

**Tech Stack:** Python 3.12, FastAPI, Ruff, Mypy, Unittest, Bun 1.3.14, Expo 58, React Native 0.88, TypeScript, ESLint, Jest, Bash.

**Spec:** `docs/superpowers/specs/2026-11-08-ci-pipeline-and-qa-tooling-design.md`

## Global Constraints

- Backend must use Python 3.12 and locked dependencies via `uv.lock`.
- Mobile must use Bun 1.3.14 engine, Expo 58, and locked dependencies via `bun.lock`.
- Only FastAPI may access Supabase and external cloud APIs; mobile connects only to FastAPI via generated types.
- Never commit `.env`, credentials, secrets, or exact user coordinates.
- D-12 in `docs/product/decisions.md` is the command source of truth; commands must run successfully before being documented.
- CI and scripts must exit with a non-zero exit code immediately if any step fails.

## Review Focus

- **Secret scanner bypass:** A developer adds a credential or unstaged secret; verified by `scripts/tests/test_check_secrets.py` and `scripts/check-secrets.sh`.
- **Backend type drift:** Mypy fails if route DTOs or core modules violate Python 3.12 typing; verified by `uv run --locked mypy --explicit-package-bases src`.
- **Mobile JSX / TS mismatch:** TypeScript fails if `tsconfig.json` legacy `"jsx": "react"` override is present; verified by `bun run typecheck`.
- **OpenAPI contract drift:** Backend changes schema without frontend updating generated types; verified by `bun run api:check-generated`.
- **Silent failure / swallowed exit codes:** CI runner ignores a failing step; verified by testing `scripts/run-ci.sh` with synthetic syntax/type errors to confirm immediate exit != 0.

---

### Task 1: Mobile Tooling & JSX Configuration

**Files:**
- Modify: `apps/mobile/tsconfig.json`
- Modify: `apps/mobile/package.json`
- Create: `apps/mobile/eslint.config.js`

**Interfaces:**
- Consumes: `expo/tsconfig.base`, `apps/mobile/src`, `apps/mobile/tests`
- Produces: `bun run typecheck`, `bun run lint`, `bun run lint:fix`

- [ ] **Step 1: Fix `apps/mobile/tsconfig.json`**
  Remove the explicit `"jsx": "react"` line from `compilerOptions` so `tsconfig.json` cleanly inherits `"jsx": "react-jsx"` from `expo/tsconfig.base`.

- [ ] **Step 2: Verify `tsc --noEmit` passes with 0 errors**
  Run: `cd apps/mobile && bunx tsc --noEmit`
  Expected: Exits with code 0 and no output.

- [ ] **Step 3: Configure ESLint and scripts in `apps/mobile/package.json`**
  Install or configure ESLint in `apps/mobile`:
  Add devDependency `"eslint": "^9.21.0"` (or compatible ESLint 9 version).
  Add scripts in `package.json`:
  - `"typecheck": "tsc --noEmit"`
  - `"lint": "eslint . --max-warnings=0"`
  - `"lint:fix": "eslint . --fix"`
  Run `bun install` in `apps/mobile` to update `bun.lock`.

- [ ] **Step 4: Create `apps/mobile/eslint.config.js`**
  Configure a flat ESLint config ignoring `node_modules`, `dist`, `.expo`, `src/api/generated`, and checking JavaScript/TypeScript syntax and unused variables.

- [ ] **Step 5: Verify mobile checks pass**
  Run: `cd apps/mobile && bun run typecheck && bun run lint && bun run api:check-generated && bun run test`
  Expected: All checks pass and exit with code 0.

- [ ] **Step 6: Commit mobile tooling changes**
  ```bash
  git add apps/mobile/tsconfig.json apps/mobile/package.json apps/mobile/bun.lock apps/mobile/eslint.config.js
  git commit -m "chore(mobile): configure typecheck and eslint tooling"
  ```

---

### Task 2: Backend Tooling & Typing Fixes

**Files:**
- Modify: `apps/backend/src/core/migrations.py`
- Modify: `apps/backend/src/tools/qdrant.py`
- Modify: `apps/backend/src/api/routes/health.py`
- Modify: `apps/backend/pyproject.toml`
- Modify: `apps/backend/uv.lock`

**Interfaces:**
- Consumes: Python 3.12, FastAPI, SQLAlchemy, Qdrant client
- Produces: `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy --explicit-package-bases src`

- [ ] **Step 1: Fix the 4 typing errors in backend source code**
  1. `apps/backend/src/core/migrations.py`:
     Annotate `down_path: Path | None = directory / f"{stem}.down.sql"`
  2. `apps/backend/src/tools/qdrant.py`:
     Change `timeout=5.0` to `timeout=5` (integer timeout).
  3. `apps/backend/src/api/routes/health.py`:
     Import `Literal` from `typing`.
     Type `auth_status: Literal["ok", "unavailable", "unconfigured"]`
     Type `overall_status: Literal["ok", "degraded", "unavailable"]`

- [ ] **Step 2: Add `ruff` and `mypy` to `apps/backend/pyproject.toml` and configure tools**
  Add dependency group:
  ```toml
  [dependency-groups]
  dev = [
      "mypy>=1.15.0",
      "ruff>=0.9.9",
  ]

  [tool.ruff]
  line-length = 100
  target-version = "py312"

  [tool.ruff.lint]
  select = ["E", "F", "I", "W"]
  ignore = []

  [tool.mypy]
  python_version = "3.12"
  explicit_package_bases = true
  warn_unused_configs = true
  disallow_untyped_defs = false
  check_untyped_defs = true
  ```
  Run: `cd apps/backend && uv lock && uv sync --locked`

- [ ] **Step 3: Auto-format and auto-fix backend codebase with Ruff**
  Run: `cd apps/backend && uv run --locked ruff check --fix . && uv run --locked ruff format .`
  Verify: `uv run --locked ruff check .` and `uv run --locked ruff format --check .` both pass with exit code 0.

- [ ] **Step 4: Verify Mypy passes with 0 errors**
  Run: `cd apps/backend && uv run --locked mypy --explicit-package-bases src`
  Expected: `Success: no issues found in 20 source files` (exit code 0).

- [ ] **Step 5: Verify Backend unit tests pass**
  Run: `cd apps/backend && uv run --locked python -m unittest tests.test_app tests.test_db tests.test_models tests.test_retention tests.test_qdrant tests.test_mock_services_and_eval tests.test_setup_test_db tests.test_health_endpoint tests.test_migrations`
  Expected: Exits with code 0 (all offline unit tests pass in < 2s).

- [ ] **Step 6: Commit backend tooling changes**
  ```bash
  git add apps/backend/pyproject.toml apps/backend/uv.lock apps/backend/src/ apps/backend/scripts/ apps/backend/tests/ apps/backend/main.py
  git commit -m "chore(backend): configure ruff, mypy, and resolve type annotations"
  ```

---

### Task 3: Platform-Agnostic CI Pipeline & Dev Runner Scripts

**Files:**
- Create: `scripts/run-ci.sh`
- Create: `scripts/run-dev.sh`
- Create: `.githooks/pre-push`

**Interfaces:**
- Consumes: `scripts/check-secrets.sh`, `apps/backend/`, `apps/mobile/`
- Produces: Single-command root CI execution and unified dev startup.

- [ ] **Step 1: Create `scripts/run-ci.sh`**
  Implement bash script with `set -euo pipefail` that:
  - Takes optional argument `--all` or `--integration` to run integration tests.
  - Step 1: `./scripts/check-secrets.sh "$REPO_ROOT"`
  - Step 2: Backend checks in `apps/backend`:
    - `uv run --locked ruff format --check .`
    - `uv run --locked ruff check .`
    - `uv run --locked mypy --explicit-package-bases src`
    - `uv run --locked python -m unittest tests.test_app tests.test_db tests.test_models tests.test_retention tests.test_qdrant tests.test_mock_services_and_eval tests.test_setup_test_db tests.test_health_endpoint tests.test_migrations`
    - If `--all`: `uv run --locked python -m unittest discover -s tests/integration -t . -p "test_*.py" -v`
  - Step 3: Mobile checks in `apps/mobile`:
    - `bun run typecheck`
    - `bun run lint`
    - `bun run api:check-generated`
    - `bun run test`
    - If `--all`: `bun run test:integration`
  - Make executable: `chmod +x scripts/run-ci.sh`.

- [ ] **Step 2: Create `scripts/run-dev.sh`**
  Implement bash script with `set -euo pipefail` that:
  - Traps `EXIT SIGINT SIGTERM` to cleanly terminate background child processes.
  - Spawns backend: `(cd "$REPO_ROOT/apps/backend" && uv run python main.py) &`
  - Spawns mobile: `(cd "$REPO_ROOT/apps/mobile" && bun run start) &`
  - Waits for processes: `wait`
  - Make executable: `chmod +x scripts/run-dev.sh`.

- [ ] **Step 3: Create `.githooks/pre-push`**
  Add pre-push hook:
  ```bash
  #!/usr/bin/env bash
  set -e
  echo "Executing local CI validation before push..."
  ./scripts/run-ci.sh
  ```
  Make executable: `chmod +x .githooks/pre-push`.

- [ ] **Step 4: Test CI failure handling (exit code != 0)**
  Temporarily introduce a syntax/type error or secret to verify `scripts/run-ci.sh` halts immediately with code != 0. Revert change.

- [ ] **Step 5: Verify clean run of `scripts/run-ci.sh`**
  Run: `./scripts/run-ci.sh`
  Expected: All checks pass, displays "TOÀN BỘ CÁC BƯỚC CI ĐÃ THÀNH CÔNG!" and exits with code 0.

- [ ] **Step 6: Commit CI and dev scripts**
  ```bash
  git add scripts/run-ci.sh scripts/run-dev.sh .githooks/pre-push
  git commit -m "feat(ci): add platform-agnostic run-ci, run-dev, and pre-push hook"
  ```

---

### Task 4: Documentation & D-12 Synchronization

**Files:**
- Modify: `docs/product/decisions.md`
- Modify: `docs/product/spec.md`
- Modify: `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: Verified commands from Tasks 1, 2, and 3.
- Produces: Updated single source of truth for repository execution and verified D-12 contract.

- [ ] **Step 1: Update `docs/product/decisions.md` (D-12)**
  Update table row D-12 with verified commands:
  - Backend: `uv sync --locked`, `ruff format --check`, `ruff format`, `ruff check`, `ruff check --fix`, `mypy --explicit-package-bases src`, `python -m unittest tests.test_app ...`, `main.py`
  - Mobile: `bun install --frozen-lockfile`, `bun run lint`, `bun run lint:fix`, `bun run typecheck`, `bun run api:check-generated`, `bun run test`, `bun run test:integration`, `bun run start`
  - Root: `./scripts/check-secrets.sh`, `./scripts/run-ci.sh`, `./scripts/run-dev.sh`

- [ ] **Step 2: Update `docs/product/spec.md`**
  Update Section 4 tables with the verified dev, test, lint, format, and start commands.

- [ ] **Step 3: Update `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md`**
  Mark completed items under PS1.1.6:
  - Formatter, linter, type checker, test runner for Python: `[X]`
  - Linter, type checker, test runner for TypeScript: `[X]`
  - Pipeline CI running backend, mobile, secret check: `[X]`
  - CI stops with exit code != 0 on error: `[X]`
  - Root README written: `[X]`
  - Verified commands updated in D-12: `[X]`

- [ ] **Step 4: Update root `README.md`**
  Write complete documentation:
  - Project Overview
  - Prerequisites (Python 3.12, Bun 1.3.14, uv, ripgrep)
  - Quick Start / Local Development (running individual services and `./scripts/run-dev.sh`)
  - Testing, Linting & QA (running individual checks and `./scripts/run-ci.sh`)
  - Git Pre-push Hook setup (`git config core.hooksPath .githooks`)

- [ ] **Step 5: Verify all commands in root `README.md` and D-12**
  Execute each command from the root or target folder and verify 100% success.

- [ ] **Step 6: Commit documentation updates**
  ```bash
  git add docs/product/decisions.md docs/product/spec.md docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md README.md
  git commit -m "docs(qa): document verified commands in D-12, spec.md, and root README"
  ```
