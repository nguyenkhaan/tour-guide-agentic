# UC-03 Narration Eval Implementation Plan

> **For agentic workers:** Use this plan task by task. Checkboxes record completed work.

**Goal:** Add a runnable live UC-03 suite with at least 30 synthetic cases, reviewed gold sections, a production-graph adapter, and focused tests.

**Architecture:** Keep fixture and gold separate. The adapter calls `NarrationGraph` with the configured live model and production retrieval; a clearly marked synthetic retrieval fixture covers the prompt-injection guard. Score only after execution and expose suite metrics through the existing adapter contract.

**Tech Stack:** Python 3.12, unittest, FastAPI/LangGraph runtime, existing eval harness, JSON fixtures.

**Spec:** `docs/superpowers/specs/evals/2026-12-02-uc03-narration-eval-design.md`

## Global Constraints

- All cases and gold are synthetic; never pass gold to workflow or model.
- Every case has `destination_id`; use the registry and corpus namespaces already in the repo.
- Keep thresholds from `evals/suites.json`; report unthresholded isolation and coverage metrics without inventing pass thresholds.
- Missing measurements are `null`; provider failures cannot count as successful no-answer responses.
- Keep the suite `live` only and do not run live calls as part of local tests.

## Review Focus

- A missing answer, provider failure, or wrong language must not pass a case; cover in adapter tests.
- A citation absent from this run's retrieved sections or belonging to another destination must fail; cover in adapter tests.
- A zero-size metric denominator must stay `None`; cover in adapter tests.
- Gold records must have an exact fixture counterpart and remain inaccessible during execution; validate the file pairs and follow runner ordering.
- A cross-destination POI must not yield a hit or citation; include a synthetic case and report leak count.

## Files

- Create `evals/fixtures/uc03-narration.json` and `evals/gold/uc03-narration.json`.
- Create `scripts/eval_harness/adapters/uc03_narration.py` and `apps/backend/tests/test_uc03_narration_eval.py`.
- Modify `scripts/eval_harness/adapters/__init__.py`, `evals/suites.json`, `scripts/run-ci.sh`, and the UC-03 row in `docs/quality/quality-ready.md`.

## Tasks

### Task 1: Write and verify the fixture/gold pair

- [x] Add 30 versioned synthetic cases, 15 per destination, covering both languages, cross-language retrieval, comparisons, no-answer, prompt injection, cross-destination isolation, and short/detailed mode.
- [x] Add gold for every case, with reviewed `(doc_id, section)` pairs only where the corpus has evidence.
- [x] Validate unique IDs, required fields, case/gold parity, destination and language counts, and corpus section references.

### Task 2: Implement and test the adapter

- [x] Write focused failing tests for scoring, citation validation, no-answer provider failures, and `None` denominators.
- [x] Implement the live adapter against `NarrationGraph`, capture per-run retrieved sections and safe trace evidence, and score after execution.
- [x] Run the new test module and the eval harness tests.

### Task 3: Register and report readiness

- [x] Register the adapter and suite while preserving UC-01/02 changes already in the worktree.
- [x] Add the new test module to `scripts/run-ci.sh` and update UC-03 readiness accurately.
- [x] Run the adapter tests, registry/list check, format, lint, type check as applicable; do not run live provider calls.
