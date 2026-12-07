# UC-04 Incident Compaction + Eval Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire the D-13 five-part compaction into the incident planner's model call, then ship the `uc04-incident` eval suite (offline run saved to `evals/results/uc04/`).

**Architecture:** `IncidentService` builds a `PlannerCompaction` (state, version, budget, counter, config, open issue) and passes it to `PlannerAgent.plan`; the draft node splits its prompt into history/new input only when it is present and runs `prepare_prompt`. The summary sent to the model is stored in `state_json.compaction_summary` at the `incident_awaiting_user` checkpoint. The eval adapter drives `IncidentService` directly with an in-memory OCC trip store, the production planner graph and synthetic tools.

**Tech Stack:** Python 3.12, LangGraph, LangChain, Pydantic, unittest, `uv`.

**Spec:** `docs/superpowers/specs/2026-12-08-uc04-incident-compaction-eval-design.md`

## Global Constraints

- D-13: budget `min(12000, 60% window)`, compact when input > 75% budget, output reserve ≥ 2000; missing `AGENT_CONTEXT_WINDOW_TOKENS` is an error, never a guessed value. Summary built by code, no model call.
- Without `compaction`, the planner prompt must be byte-identical to today (UC-02 unchanged).
- Summary sent to the provider: children **count only** (no ages); mobility as `"Mobility notes: present (not shared)"`.
- Missing/invalid window on incident report → `503 "Agent context window is not configured"` before any checkpoint (version unchanged).
- `compaction_summary` stored in the same `incident_awaiting_user` checkpoint; no extra version.
- Eval: gold read only in `score_case`; every case `synthetic: true` with `destination_id`; no per-city branches; unmeasured → `null`; thresholds in `evals/suites.json` unchanged.
- User commits (memory): do not run `git commit`; leave changes in the working tree. Preserve the user's uncommitted edit in `docs/quality/quality-ready.md`.
- Run from `apps/backend/`: `uv run --locked ruff format --check .`, `uv run --locked ruff check .`, `uv run --locked mypy --explicit-package-bases src`, plus the focused test modules named per task. Do not run the full suite.

## Review Focus

1. Stored summary at a later version is reused wrongly → `resolve_compaction_summary` must rebuild when `state_version` differs (existing test; keep passing).
2. Compaction still over budget → model option dropped, deterministic reduce-activities option still offered, pending saved (test in Task 3).
3. Prompt JSON drift for UC-02 when `compaction` is None (byte-identical test in Task 2).
4. Booked slot referenced only by `poi_id`/no slot (legacy stay bookings) → summary must not crash; references only include string `slot_id`s (test in Task 1).
5. Live counter differs from estimate so the compaction case does not trigger → case fails honestly as `compaction_not_triggered`, never silently passes (scoring test in Task 4).

---

### Task 1: Compaction summary — open issue, booked slot refs, privacy, summary on result

**Files:**
- Modify: `apps/backend/src/agentic/runtime/compaction.py`
- Test: `apps/backend/tests/test_context_compaction.py`

**Interfaces:**
- Produces:
  - `build_compaction_summary(trip_state, *, context, state_version, open_issue: str | None = None) -> CompactionSummary`
  - `resolve_compaction_summary(trip_state, *, context, state_version, open_issue: str | None = None) -> tuple[CompactionSummary, SummarySource]`
  - `prepare_prompt(parts, *, ..., operation, open_issue: str | None = None) -> PreparedPrompt`
  - `PreparedPrompt.summary: CompactionSummary | None = None` (set when `compacted`)

- [ ] **Step 1: Write failing tests** in `CompactionSummaryTests` / `PreparePromptTests`:
  - `test_open_issue_is_first_open_item`: `build_compaction_summary(state, ..., open_issue="Resolve heavy_rain incident for slots d1-s2; next: propose options and await user choice")` → that string is `open_issues_next_steps[0]`.
  - `test_confirmed_booking_slot_ids_are_preserved`: bookings `[{"status": "confirmed", "slot_id": "d2-s1"}, {"status": "confirmed", "poi_id": "da-lat:poi:027"}]` → `"d2-s1" in preserved_references`; no crash, no non-string refs.
  - `test_summary_never_carries_child_ages_or_mobility_text`: profile children `[6]`, `mobility_notes="knee surgery"` → `"1 children" in goal`, `"ages" not in goal`, `"knee" not in summary.model_dump_json()`, `"Mobility notes: present (not shared)" in constraints`.
  - Update `test_summary_has_five_parts_from_state`: replace the `"1 children (ages 6)"` assertion with `"1 children"` and `"ages" not in summary.goal`.
  - In `test_over_threshold_replaces_only_history_and_traces`: assert `prepared.summary is not None` and `compaction_summary_ref(prepared.summary) == prepared.summary_ref`; under-threshold test asserts `prepared.summary is None`.
- [ ] **Step 2:** `uv run --locked python -m unittest tests.test_context_compaction -v` → new tests FAIL.
- [ ] **Step 3: Implement.** `open_issue` goes first in `_open_issues`; `_references` adds `booking["slot_id"]` when `status == "confirmed"` and it is a non-empty `str` (after booking/hold ids, keep `dict.fromkeys` dedup); `_goal` drops the ages suffix; `_constraints` emits the fixed mobility line instead of the note text; thread `open_issue` through `resolve_compaction_summary` and `prepare_prompt`; return `summary` on the compacted `PreparedPrompt`.
- [ ] **Step 4:** same command → all PASS.

### Task 2: Planner — split prompt and compact when `PlannerCompaction` is given

**Files:**
- Modify: `apps/backend/src/agentic/workflows/planning/contract.py` (add `PlannerCompaction`, `PlanningResult.compaction_summary`)
- Modify: `apps/backend/src/agentic/state/planning.py` (`compaction_summary: NotRequired[dict[str, Any]]`)
- Modify: `apps/backend/src/agentic/workflows/planning/nodes/draft_itinerary.py`
- Modify: `apps/backend/src/agentic/workflows/planning/graph.py`
- Test: `apps/backend/tests/test_planner_graph.py`

**Interfaces:**
- Consumes: Task 1 `prepare_prompt(..., open_issue=...)`, `PreparedPrompt.summary`.
- Produces:
  - `@dataclass(frozen=True) class PlannerCompaction: trip_state: TripState; state_version: int; budget: ContextBudget; counter: TokenCounter; model_config: AgentModelConfig; open_issue: str | None = None` (in `planning/contract.py`; never stored in graph state).
  - `PlanningResult.compaction_summary: dict[str, Any] | None = None` (JSON of the last summary actually sent).
  - `PlannerAgent.plan(..., compaction: PlannerCompaction | None = None)`.
  - `build_planner_payload(state) -> tuple[dict[str, object], dict[str, object]]` returning `(new_input, history)` where history holds only `previous_draft`/`previous_slots`; `build_planner_input(state)` stays and returns `json.dumps({**new_input, **history}, ensure_ascii=False)`.
  - `planner_compaction_var: ContextVar[PlannerCompaction | None]` in `draft_itinerary.py`, set/reset in `PlannerAgent.plan` like `_progress_callback_var`.

- [ ] **Step 1: Write failing tests** (new class `PlannerCompactionTests` in `test_planner_graph.py`, reusing `_agent`/`_Model`/`_draft`/`_profile`; use a char-count fake counter like `_CharCounter` in `test_context_compaction.py`):
  - `test_prompt_is_unchanged_without_compaction`: replan with `previous_draft` + `feedback`; the single `HumanMessage.content == build_planner_input(state)` and model received exactly 2 messages (system + human).
  - `test_compaction_replaces_history_with_summary`: budget from `_config(8_000)`-style config sized so that the prompt exceeds threshold but fits after compaction (choose window with the char counter; assert the precondition); `previous_draft` given; → model got 3 messages, middle one starts with `SUMMARY_PREAMBLE` and contains no `"previous_draft"`; trace has one `compaction` event per model call with `status="success"`, `tokens_after < tokens_before`; `result.compaction_summary["state_version"] == compaction.state_version`.
  - `test_under_threshold_with_compaction_sends_history_separately`: large window → 3 messages (system, new input, history order as `PromptParts.messages()` produces: system, history, new_input), no `compaction` trace, `result.compaction_summary is None`.
  - `test_compaction_over_budget_raises_invalid_data`: tiny budget where non-history alone exceeds `effective_prompt_budget` → `plan` raises `ToolError` with `code == "invalid_data"`.
- [ ] **Step 2:** `uv run --locked python -m unittest tests.test_planner_graph -v` → new tests FAIL.
- [ ] **Step 3: Implement.** In the draft node: when `planner_compaction_var.get()` is None keep the current two-message call; otherwise build `PromptParts(system=(SystemMessage,), history=(HumanMessage(json history),) if history else (), new_input=(HumanMessage(json new_input),))`, call `prepare_prompt(..., trace=runtime.trace, context=runtime.context, operation="incident_replan", open_issue=compaction.open_issue)`, send `prepared.messages`, and when `prepared.summary` is set include `"compaction_summary": prepared.summary.model_dump(mode="json")` in the node update. `ToolError` from `prepare_prompt` propagates (not swallowed as schema error). `PlannerAgent.plan` copies `state.get("compaction_summary")` into `PlanningResult`.
- [ ] **Step 4:** `uv run --locked python -m unittest tests.test_planner_graph tests.test_planner_lodging tests.test_planner_agent_refactor tests.test_planner_agent_refactor_phase2 -v` → PASS.

### Task 3: IncidentService wiring + config helper + workflow proposal

**Files:**
- Modify: `apps/backend/src/agentic/runtime/dependencies.py`
- Modify: `apps/backend/src/agentic/workflows/trip/incident.py`
- Modify: `apps/backend/src/modules/trip/incident_service.py`
- Test: `apps/backend/tests/test_incident_service.py`

**Interfaces:**
- Consumes: Task 2 `PlannerCompaction`, `PlanningResult.compaction_summary`, `plan(..., compaction=...)`.
- Produces:
  - `agent_model_config(purpose: Literal["default", "planning"] = "default") -> AgentModelConfig` (planning raises timeout to ≥ 60 000 ms and max output to ≥ 4096); `create_agent_runtime` uses it.
  - `@dataclass(frozen=True) class PromptBudget: model_config: AgentModelConfig; budget: ContextBudget; counter: TokenCounter` and `create_planning_prompt_budget() -> PromptBudget` (raises `ValueError` on missing/too-small window).
  - `IncidentService.__init__(self, db, planning, prompt_budget: Callable[[], PromptBudget] = create_planning_prompt_budget)`.
  - `class IncidentProposal(NamedTuple): pending: PendingDecision; compaction_summary: dict[str, Any] | None` in `workflows/trip/incident.py`; `run_incident_workflow(deps, trip_state, version, generate: Callable[[int], Awaitable[IncidentProposal]])`. The `propose` node sets `pending_decision` and, when not None, `compaction_summary` in the same `incident_awaiting_user` save.

- [ ] **Step 1: Write failing tests.** Update `IncidentTests.service(repo, *, prompt_budget=None)` to pass a fake `PromptBudget` (large window, char counter) by default so existing tests keep running offline. New tests:
  - `test_missing_context_window_fails_before_checkpoint`: factory raises `ValueError` → `HTTPException` 503 with detail `"Agent context window is not configured"`, `repo.trip.version == 1`, `pending_decision is None`, `_generate_option` not awaited.
  - `test_long_history_is_compacted_and_summary_stored`: small-window `PromptBudget` that forces compaction; `report(...)` → `repo.state.compaction_summary` has all five keys, `completed_slots` contains the completed slot id, `preserved_references` contains the booked slot id, `open_issues_next_steps[0]` starts with `"Resolve heavy_rain incident for slots "`; summary `state_version == 2` (the `incident_before_replan` checkpoint version; trip ends at 3); one `compaction` trace event recorded through `_persist_trace_after_failure` args with `summary_ref` equal to `f"{trip_id}:{state_version}:compaction"`; `repo.trip.version == 3` (no extra version).
  - `test_compaction_over_budget_keeps_reduced_day_option`: budget too small even after compaction → `pending.options` has exactly the deterministic option, `repo.state.pending_decision` saved, itinerary unchanged.
  - `test_choose_keeps_compaction_summary`: after the compaction test flow, `choose` → `repo.state.compaction_summary` unchanged.
- [ ] **Step 2:** `uv run --locked python -m unittest tests.test_incident_service -v` → new tests FAIL.
- [ ] **Step 3: Implement.** In `report`, call `self.prompt_budget()` right after the baseline check and before `run_incident_workflow`; map `ValueError` → `HTTPException(503, "Agent context window is not configured")`. Build `open_issue = f"Resolve {body.incident_type} incident for slots {', '.join(body.affected_slot_ids)}; next: propose options and await user choice"`. Pass `PlannerCompaction(trip_state=locked_state, state_version=pending_version - 1, ...)` from `generate` into `_generate_option` → `planner.plan(..., compaction=...)`; return the summary with the option dict under a private key that is stripped before saving options, or return it alongside (implementer's call), and have `generate` return `IncidentProposal`.
- [ ] **Step 4:** `uv run --locked python -m unittest tests.test_incident_service tests.test_trip_workflow_graph tests.test_trip_workflow_service tests.test_trace_workflow_evidence tests.test_context_compaction -v` → PASS.
- [ ] **Step 5:** ruff format check, ruff check, mypy (commands in Global Constraints) → clean.

### Task 4: Eval suite `uc04-incident` (fixture, gold, adapter, registration, tests)

**Files:**
- Create: `evals/fixtures/uc04-incident.json`, `evals/gold/uc04-incident.json`
- Create: `scripts/eval_harness/adapters/uc04_incident.py`
- Modify: `scripts/eval_harness/adapters/__init__.py` (`"uc04_incident": Uc04IncidentAdapter`)
- Modify: `evals/suites.json` (`uc04-incident`: `status: "ready"`, `adapter: "uc04_incident"`; thresholds unchanged)
- Create: `apps/backend/tests/test_uc04_incident_eval.py`; Modify: `scripts/run-ci.sh` line 51 (append `tests.test_uc04_incident_eval`)

**Interfaces:**
- Consumes: Task 3 `IncidentService(db, planning, prompt_budget)`, `PromptBudget`; `ItineraryValidator`; `build_planner_agent`.
- Produces: `Uc04IncidentAdapter(SuiteAdapter)` with `run_case`, `score_case`, `summarize` returning `validator_pass_rate`, `model_option_pass_rate`, `resume_correct_rate`, `protected_slot_violation_count`, `compaction_complete_rate`, `cross_destination_leak_count`.

**Fixture shape (`input`):** `group` (`incident` | `resume` | `compaction`), `scenario`, `days` (3, or 4 for compaction), `base_days` (list per day of `{poi, start, end}` using POI suffixes), `completed` and `booked` as `[day, index]`, `incident_type`, `affected` as `[[day, index], ...]`, `model_drafts` (offline scripted drafts, list of per-day stop lists; ignored live), `weather` (`clear` | `rain_afternoon_day1` | `unavailable`), `context_window_tokens` (only compaction cases), `followup` (compaction follow-up incident). POIs: Đà Lạt indoor `003`, `007`, `002`; outdoor `001`, `004`. Nha Trang indoor `001`, `002`, `009`; outdoor `005`, `006`. Lodging `none`, first day = today + 2 (Asia/Ho_Chi_Minh), 2 adults, relaxed pace (same as `tests/test_planner_graph._profile`).

**Cases (20):** group incident — `heavy_rain`, `poi_closed`, `delay`, `fatigue` × {da-lat, nha-trang}; `booked-slot-affected` (da-lat, expect 409); `multi-day-closure` (nha-trang, same POI on day 1 and 2); `model-timeout` (da-lat, model raises timeout → fallback only); `all-fail` (nha-trang, model timeout and fallback inapplicable because affected slot is the only activity of the day → 503); `weather-unavailable` (da-lat, `heavy_rain`); `legacy-no-lodging` (nha-trang, expect 409, planner not called). Group resume — `resume-once` (da-lat), `resume-twice` (nha-trang), `double-choose` (da-lat), `stale-version` (nha-trang). Group compaction — `long-session` (da-lat), `after-compaction-followup` (nha-trang). Case ids `uc04-<destination>-<scenario>-v1`.

**Gold `expected` keys (only those relevant per case):** `http_status` (`null` when accepted), `status` (`awaiting_user`), `min_options`, `changed_days` (list), `model_option_expected` (offline only: true/false), `weather_unavailable`, `planner_called`, `version_after`, `resume_identical`, `choose_statuses` (sorted, e.g. `[200, 409]`), `compaction` (`true`), `completed_slot_refs`, `booked_slot_refs`.

- [ ] **Step 1: Write failing tests** in `test_uc04_incident_eval.py` (pattern of `test_uc02_itinerary_eval.py`):
  - `test_fixture_and_gold_cover_groups_and_destinations`: ≥ 8 group-incident cases with `http_status null`, ids unique, `set(ids) == set(gold)`, both destinations, all synthetic, every group present.
  - `test_score_counts_protected_violation_and_untriggered_compaction`: hand-built `CaseExecution` where a completed slot moved → `protected_slot_violation` in failures and score 1; compaction case with no compaction event → `compaction_not_triggered`.
  - `test_summary_keeps_unmeasured_null_and_counts_errors_in_denominator`: one error case in group resume → `resume_correct_rate == 0.0` over 1, `compaction_complete_rate is None` when no compaction cases.
  - `test_offline_cases_pass`: run all cases offline via adapter `run_case` + `score_case` with gold → every case has empty failures.
- [ ] **Step 2:** `uv run --locked python -m unittest tests.test_uc04_incident_eval -v` → FAIL (module missing).
- [ ] **Step 3: Implement adapter.** Copy (do not import from `tests/`) a minimal OCC in-memory trip store, scripted model, weather and travel fakes, following `uc02_itinerary.py`. Build the base itinerary with `build_planner_agent(...).plan` from `base_days`; require it to be valid (raise if not → case error). Offline: scripted model returns `model_drafts` (or raises `ToolError("timeout", ...)` for `model-timeout`/`all-fail`), `PromptBudget` uses `count_tokens_approximately` (2.5 chars/token) and window `context_window_tokens` or 128 000. Live: `agent_model_config("planning")` with `LangChainModelFactory`, the factory's `token_counter()`, window overridden only when the case sets it. Patch `incident_service.create_agent_runtime`/`create_planner_agent` to inject the runtime (same as the unit tests). Record: status/options/itineraries/pending reads/versions/trace events (`incident_option_check` decisions, `compaction` payload fields)/stored `compaction_summary`/chosen itinerary/model call count. `score_case` re-runs `ItineraryValidator` per option (destination restrictions, profile, empty weather), compares protected slots (place, start, end, `poi_id`, cost fields) old vs every option and chosen itinerary, checks destination of every slot, then compares gold keys; failure codes are fixed strings (`http_status_mismatch`, `no_valid_option`, `protected_slot_violation`, `unexpected_day_change`, `resume_mismatch`, `duplicate_slot`, `compaction_not_triggered`, `compaction_incomplete`, `cross_destination_leak`, …).
- [ ] **Step 4: Write fixture and gold**, register adapter, flip suite to `ready`, add test module to `run-ci.sh`.
- [ ] **Step 5:** `uv run --locked python -m unittest tests.test_uc04_incident_eval tests.test_eval_harness -v` → PASS.

### Task 5: Offline run, results and docs

**Files:**
- Create: `evals/results/uc04/uc04-incident-offline-<YYYYMMDD-HHMMSS>.json` (generated)
- Modify: `docs/use-cases/UC-04-incident.md` (§1.3: compaction runs at each incident planner call; privacy note), `evals/fixtures/README.md`, `evals/gold/README.md`, `docs/quality/eval-harness-guide.md` (§1 UC-04 `ready`, both modes), `docs/quality/quality-ready.md` (UC-04 row; keep the user's existing edit), `docs/superpowers/plans/2026-12-07-eval-phase-2.md` Task 4 status line.

- [ ] **Step 1:** Check `evals/results/.gitignore` covers `uc04/` (results other than baselines are ignored); do not change it.
- [ ] **Step 2:** From `apps/backend`: `uv run --locked python ../../scripts/run_eval.py --suite uc04-incident --mode offline --label uc04-offline --output "../../evals/results/uc04/uc04-incident-offline-$(date +%Y%m%d-%H%M%S).json"` → exit 0, suite `PASS`, 20/20 cases.
- [ ] **Step 3:** Read the report: thresholds met, no `error` cases, metrics not `null` where measured.
- [ ] **Step 4:** Update the docs above; mention D-25 §4 staleness to the user only.
- [ ] **Step 5:** Final ruff format check, ruff check, mypy → clean; `./scripts/check-secrets.sh` from repo root → clean.
- [ ] **Step 6:** Give the user the live command: `uv run --locked python ../../scripts/run_eval.py --suite uc04-incident --mode live --output "../../evals/results/uc04/uc04-incident-live-$(date +%Y%m%d-%H%M%S).json"`.
