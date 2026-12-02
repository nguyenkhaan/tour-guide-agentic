# UC-06 Eval Implementation Plan

> **For agentic workers:** Use `superpowers:executing-plans` to implement task by task. Steps use checkbox syntax.

**Goal:** Build and register both UC-06 reviewer and report-only comparison evals from the approved design.

**Architecture:** Review runs the production `ReviewAgent` with a live model and controlled synthetic itinerary/weather/travel inputs. Gold remains scoring-only. The no-threshold planner comparison is a separate registered suite because it has a different fixture contract and two planner execution paths.

**Tech Stack:** Python 3.12, unittest, existing LangGraph workflows and eval harness, synthetic JSON fixtures/gold.

**Spec:** `docs/superpowers/specs/evals/2026-12-02-uc06-review-eval-design.md`

## Global Constraints

- Preserve current thresholds: reviewer recall ≥ 0.75, valid slot refs = 1.0, reviewer successful write-tool count = 0.
- Do not add a pass threshold to `uc06-review-comparison`.
- Reviewers have no write, booking or memory-write tools; gold is read only after execution.
- Keep unknown price/restriction/travel/weather explicit; do not invent restriction geometry or count blocked mandatory cases as passing.
- Pin and record the configured model for live runs; do not store secrets or private data in fixtures/results.

## Review Focus

- Unknown inputs or provider errors must not become approval; test missing reviewers and failed execution explicitly.
- Gold matching must require the intended reviewer, rule and existing slot; test stale/wrong slot and duplicate match behavior.
- A `null` cost is unverified, not free; test the budget finding.
- Reviewer write attempts must be denied and successful write count must remain zero.
- Comparison must use paired inputs and one validator, with incomplete pairs reported as null/failed rather than pass.

## Files

- Create fixtures/gold for both UC-06 suites.
- Create `scripts/eval_harness/adapters/uc06_review.py` and focused backend unit tests.
- Register adapters and suites in `scripts/eval_harness/adapters/__init__.py` and `evals/suites.json`.
- Add test module in `scripts/run-ci.sh`; update `docs/quality/quality-ready.md` after artifact readiness is verified.

### Task 1: Review suite fixtures and score contract

**Files:** Create `evals/fixtures/uc06-review.json`, `evals/gold/uc06-review.json`; create `apps/backend/tests/test_uc06_review_eval.py`.

**Interfaces:** Fixture uses `case_id`, version `1.0.0`, `synthetic`, `destination_id`, input itinerary/facts, and `case_type`. Gold maps each case ID to expected reviewer/error tuples and expected reviewer coverage.

**Acceptance Criteria:** At least 10 synthetic one-or-two-defect schedules, both destinations, clean cases, nullable-cost case, two-defect case, max-rounds case and cross-destination case. Restricted-area case is clearly blocked until verified geometry exists.

- [x] Assert unique IDs, fixture/gold parity, per-destination coverage, valid slot refs, and no fabricated restricted-zone case.
- [x] Assert recall, precision, false-positive, invalid-slot, missing-reviewer and empty-denominator scoring.
- [x] Run new tests to establish failures before implementing adapter.

### Task 2: Live reviewer adapter

**Files:** Create `scripts/eval_harness/adapters/uc06_review.py`; modify adapter registry, `evals/suites.json`, CI test list.

**Interfaces:** `Uc06ReviewAdapter(SuiteAdapter)` executes production review graph; `score_case(case, execution, gold)` returns fixed failure codes and scores; `summarize(results)` returns configured metrics and explicit per-destination denominators.

**Acceptance Criteria:** Reports each reviewer, findings, `slot_ref` validity, missing reviewers, trace counts, latency/tokens/cost where available. No state writes. Gold is loaded only by runner after execution.

- [x] Test failure on missing/wrong reviewer or slot before adapter exists.
- [x] Implement execution with the configured live model, synthetic context and controlled facts.
- [x] Count successful reviewer write tools as zero only when permission evidence exists; preserve unknown as `None`.
- [x] Run focused adapter tests and existing harness tests.

### Task 3: Paired comparison suite

**Files:** Add paired request fixtures/gold; extend `uc06_review.py`; register `uc06-review-comparison` with empty thresholds.

**Interfaces:** Each case carries shared profile/facts and paired production runs; scorer validates both final itineraries with `ItineraryValidator` and reports paired metrics.

**Acceptance Criteria:** Same cases/model/config for both branches, destination-separated metrics, incomplete executions remain visible and never count as pass.

- [x] Test paired denominators, one-validator scoring and incomplete pair handling.
- [x] Implement planner-only and planner-plus-review paths using existing graphs without adding an app flag.
- [x] Run focused comparison tests.

### Task 4: Readiness and verification

**Files:** Modify UC-06 rows in `docs/quality/quality-ready.md`.

- [x] Mark review suite ready only after fixture/gold/adapter checks pass; retain restriction dependency as blocked.
- [x] Register comparison as a live report-only suite with empty thresholds.
- [x] Run Ruff, backend mypy, relevant tests, and `run_eval.py --list`; live calls remain unrun.
