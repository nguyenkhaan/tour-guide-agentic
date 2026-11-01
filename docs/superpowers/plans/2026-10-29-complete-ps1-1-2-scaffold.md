# Complete PS1.1.2 Scaffold Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the requested PS1.1.2 health, tracked scaffold, and basic secret-scan work while leaving auth and database implementation untouched.

**Architecture:** FastAPI includes a dedicated health router under `src/api/routes/` and returns a Pydantic DTO from `src/api/dtos/`. Empty planned directories are retained with `.gitkeep`; a root Bash script checks repository filenames and content for common credential patterns without printing values.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, `unittest`, Bash, ripgrep, Git.

**Spec:** `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md`

## Global Constraints

- Preserve the exact message `Cloudian 💙 Cloud`.
- Use `GET /api/health/liveness` and include `status: "ok"`.
- Keep `apps/backend/src/db.py` empty and do not implement JWT auth in this task.
- Add no dependencies and preserve unrelated working-tree changes.
- Do not create a worktree or commit changes; the user requested direct working-tree execution.

## Review Focus

- The health route must be public and registered exactly once at `/api/health/liveness`.
- The response must retain the Unicode message and expose the documented `status` field.
- Empty `.env.example` assignments must not trigger the scanner.
- A real `.env`, credential filename, private-key header, or non-empty common secret assignment must fail scanning.
- Scanner output must identify files without printing captured secret values.

---

### Task 1: Move the health endpoint to the documented API structure

**Files:**
- Create: `apps/backend/src/api/dtos/health.py`
- Create: `apps/backend/src/api/routes/health.py`
- Modify: `apps/backend/src/app.py`
- Modify: `apps/backend/tests/test_app.py`
- Modify: `docs/design/contracts.md`
- Modify: `apps/backend/AGENTS.md`

**Interfaces:**
- Produces: `LivenessResponse(status: Literal["ok"], message: str)` and `router` mounted at `/api/health/liveness`.

**Acceptance Criteria:**
- `GET /api/health/liveness` returns HTTP 200 and `{"status": "ok", "message": "Cloudian 💙 Cloud"}`.
- OpenAPI exposes the route and response model; `/health` is no longer registered.

- [ ] Update the endpoint test to assert the new path, response, and removal of `/health`.
- [ ] Run the backend suite and verify RED from the missing new route.
- [ ] Add the response DTO and router, then include the router from `src/app.py`.
- [ ] Update the documented response contract and backend agent guide.
- [ ] Run the backend suite and verify GREEN.

### Task 2: Track the planned empty directories

**Files:**
- Create: `data/.gitkeep`
- Create: `apps/backend/src/models/.gitkeep`
- Create: `apps/backend/src/core/config/.gitkeep`

**Interfaces:**
- Produces: clone-stable scaffold paths required by PS1.1.2.

**Acceptance Criteria:**
- Git reports each required empty path through its `.gitkeep` file.
- `apps/backend/src/db.py` remains empty.

- [ ] Add the three `.gitkeep` files.
- [ ] Verify all planned backend directories exist and `db.py` is still zero bytes.

### Task 3: Add a basic secret scanner

**Files:**
- Create: `scripts/check-secrets.sh`
- Create: `scripts/tests/test_check_secrets.py`

**Interfaces:**
- Produces: `scripts/check-secrets.sh [root]`, exit `0` when clean and non-zero when a suspicious filename or secret literal is found.

**Acceptance Criteria:**
- Scanner rejects `.env`, credential/private-key filenames, private-key headers, and non-empty common secret assignments.
- Scanner accepts `.env.example` with blank values and never prints a matched secret value.

- [ ] Write isolated temporary-repository tests for clean and rejected cases.
- [ ] Run scanner tests and verify RED because the script does not exist.
- [ ] Implement the smallest Bash scanner using Git and ripgrep.
- [ ] Run scanner tests and verify GREEN, then scan the real repository.

### Task 4: Update and verify the PS1.1.2 checklist

**Files:**
- Modify: `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md`

**Interfaces:**
- Consumes: verified results from Tasks 1–3.
- Produces: evidence-aligned PS1.1.2 checkbox state.

**Acceptance Criteria:**
- Health, directory scaffold, backend structure, environment, AGENTS, dependency lock, and secret-scan items are checked.
- JWT auth remains unchecked.

- [ ] Run backend tests, scanner tests, the real repository scan, `uv lock --check`, and Python version verification.
- [ ] Mark only the newly verified checklist items.
- [ ] Run `git diff --check` and review the final scoped diff.
