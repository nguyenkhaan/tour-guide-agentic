# UC-02 Itinerary Eval Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Make `uc02-itinerary` an executable suite with synthetic cases, independent gold and honest metrics.

**Architecture:** Run the production planning graph with controlled weather/routing; use a scripted model offline and configured model live. Score only observed itinerary, validation and trace evidence.

**Tech Stack:** Python 3.12, existing eval harness, LangGraph, unittest.

**Spec:** `docs/superpowers/specs/evals/2026-12-02-uc02-itinerary-eval-design.md`

## Global Constraints

- Keep `destination_id` in every case and tool call; never expose private data.
- Gold is read after `run_case`; missing evidence is not zero or success.
- Keep existing thresholds and at least six cases.

## Review Focus

- Execution failure must reduce validator pass rate.
- Missing source evidence must not pass fabrication checks.
- Offline scripted output must never count as live model quality.
- Weather timeout must report unavailable when no cache is present.
- Cross-destination POI must fail or be excluded.

### Task 1: Cases and execution

**Files:** `evals/fixtures/uc02-itinerary.json`, `evals/gold/uc02-itinerary.json`, `scripts/eval_harness/adapters/uc02_itinerary.py`.

**Interfaces:** Adapter implements `SuiteAdapter.run_case`, `score_case`, `summarize` and returns `CaseExecution`.

- [x] Write 15 synthetic cases for both cities and corresponding gold; include weather failure, budget, Monday closure, family, missing facts, routing, impossible repair and cross-destination rejection.
- [x] Execute graph with controlled tool boundaries and capture observable results, latency, trace and token information.
- [x] Score per case and aggregate the four existing thresholds plus three-day latency/token reporting.

### Task 2: Registration and verification

**Files:** `scripts/eval_harness/adapters/__init__.py`, `evals/suites.json`, `apps/backend/tests/test_uc02_itinerary_eval.py`, `scripts/run-ci.sh`, `docs/quality/quality-ready.md`.

- [x] Test fixture/gold parity and scoring failure cases.
- [x] Register and ready the suite after executable cases exist.
- [x] Run tests, offline/live suites, format/lint/type checks and update readiness accurately. Preserve the live report at `evals/results/baselines/2026-12-02-uc02-first-live.json`; its metadata records the dirty workspace.
