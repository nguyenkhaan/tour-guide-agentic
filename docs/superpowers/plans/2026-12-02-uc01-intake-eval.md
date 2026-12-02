# UC-01 Intake Eval Implementation Plan

> **For agentic workers:** Execute inline in this checkout; steps use checkbox syntax.

**Goal:** Add a runnable live eval suite for the 22 approved UC-01 intake cases.

**Architecture:** Store synthetic inputs and expected outputs separately. A registered adapter calls the production TripProfileService intake path with an isolated trace sink, scores actual profiles only after the runner loads gold, and reports threshold metrics with destination-specific breakdowns.

**Tech Stack:** Python 3.12, existing eval harness, FastAPI service, LangGraph, unittest, uv.

**Spec:** `docs/superpowers/specs/evals/2026-12-02-uc01-intake-eval-design.md`

## Global Constraints

- Model calls run only through the configured LangChain runtime; live evaluation pins one model.
- Every fixture and gold entry is synthetic and versioned; never expose gold to the workflow.
- Preserve `destination_id`, run ID and redacted trace evidence; never log secrets or raw private data.
- Do not change approved metric targets; enforce the independent zero-error and complete-trace gates.
- Run Python commands from `apps/backend/` with `uv run --locked`.

## Review Focus

- Missing/invalid data must not be guessed or incorrectly routed; tests cover route and field scoring.
- Errors and empty denominators must not yield passing metrics; tests cover failure and null cases.
- One destination's failure must remain visible and gate the suite; tests cover per-destination minima.
- Fixture metadata must not leak gold or selected destination into model input; tests assert only request text reaches intake.
- Gold is read after execution; existing harness test remains the guard for ordering.

---

### Task 1: Align design and implementation commands

**Files:**
- Modify: `docs/superpowers/specs/evals/2026-12-02-uc01-intake-eval-design.md`

- [x] Replace root-level example commands with `cd apps/backend && uv run --locked ...` commands.
- [x] Clarify metrics report per destination and threshold values are the minimum across applicable destination groups.

### Task 2: Add versioned fixture and gold

**Files:**
- Create: `evals/fixtures/uc01-intake.json`
- Create: `evals/gold/uc01-intake.json`
- [x] Add 22 synthetic input cases matching `evals/todo.md` and the approved city distribution.
- [x] Add gold entries for every fixture ID; do not put expected fields in fixture input.
- [x] Add a check that IDs, count, destination distribution and version fields agree.

### Task 3: Implement and register the suite adapter

**Files:**
- Create: `scripts/eval_harness/adapters/uc01_intake.py`
- Modify: `scripts/eval_harness/adapters/__init__.py`
- Modify: `evals/suites.json`
- [x] Run the production service intake path with a synthetic context and buffered trace sink.
- [x] Score output schema, hard constraints, conflict routing and route accuracy against gold.
- [x] Report counts and rates by destination; use minimum applicable rates for the existing suite thresholds.
- [x] Fail closed when execution or required trace evidence is absent.
- [x] Preserve safe HTTP error code, run ID and buffered branch trace; require pinned provider/model before execution.
- [x] Score only approved full-phrase constraint alternatives and validate child-height clarification branches.
- [x] Report output-only schema denominator, route/error denominator, pooled counts and per-destination 0/0 as null.
- [x] Mark the suite ready only after fixture, gold and adapter are complete.

### Task 4: Add focused adapter tests and verify

**Files:**
- Create: `apps/backend/tests/test_uc01_intake_eval.py`
- Modify: `scripts/run-ci.sh`
- [x] Test scoring pass/fail, error denominators, destination minima, null denominators, fixture/gold parity, and that only the request text reaches intake.
- [x] Test negated constraints, invented child heights, branch-specific trace, retained execution errors and model pin preflight.
- [x] Reuse existing `test_intake_agent.py` tests for two repairs and exhaustion; do not duplicate them.
- [x] Run focused tests, eval harness tests, backend lint/type checks and CLI list from `apps/backend/`.
- [x] Keep live evaluation for the user to run with the configured provider credentials; provide the exact command.
