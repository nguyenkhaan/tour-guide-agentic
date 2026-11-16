# Replan Preferences and Harness Performance Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add structured replan choices to the themed mobile screen and reduce avoidable planner latency while preserving source truth, validator/reviewer safety and OCC behavior.

**Architecture:** Extend the existing replan request with a closed preference union and keep sanitized optional text for compatibility. The planner carries an explicit fact snapshot from the first run into reviewer repair instead of re-entering fact gathering; independent fact checks use bounded concurrency and process-shared tool caches are never reset across requests.

**Tech Stack:** FastAPI/Pydantic, LangGraph/LangChain, Python 3.12, Expo/React Native/TypeScript, generated OpenAPI, Jest, unittest.

**Spec:** `docs/superpowers/specs/2026-11-14-replan-preferences-harness-design.md`

## Global Constraints

- Preserve old `{expected_version, instruction}` request compatibility; `instruction` becomes optional only when at least one preference is selected.
- Preferences are closed, destination-neutral intent codes; reject unknown, duplicate and contradictory values.
- Weather preferences never override verified forecasts and never invent weather facts.
- Keep owner/destination filters, expected-version CAS, completed-slot guards and draft-confirmation lifecycle unchanged.
- Never send raw names, addresses, health details or unsupported free text to a model provider.
- Keep `ItineraryValidator`, all three read-only reviewers and bounded round limits; no new dependency, table or migration.
- Mobile uses existing `AppScreen`, `ChoiceChip`, `TextField`, `AppButton` and `tokens`; no theme or navigation-shell redesign.
- Matrix files and itinerary data remain untouched.

## Review Focus

- A request containing both `indoor` and `outdoor`, or more than one weather/pace preference, is rejected before provider calls; API tests pin this to Task 1.
- A selected chip plus contradictory note keeps the structured chip intent and never forwards raw text; sanitizer tests pin this to Task 1.
- Reviewer repair reuses the first run's facts and preferences, with zero repeated fact calls and no cross-destination cache reuse; Task 3 tests this with fake tools.
- A synchronous local catalog/restriction lookup is not falsely counted as parallel provider work; Task 3 tests call counts and bounded provider overlap instead of wall-clock thresholds.
- Missing reviewer reports or empty `request_changes` findings remain attention-required and do not trigger an unbounded repair; Task 3 pins this behavior.

---

### Task 1: Add typed replan preferences and safe planner feedback

**Files:**
- Modify: `apps/backend/src/modules/trip/trip_dto.py`
- Modify: `apps/backend/src/agentic/tools/shared/privacy.py`
- Modify: `apps/backend/src/modules/trip/trip_planning_service.py`
- Modify: `apps/backend/src/agentic/workflows/planning/review_adapter.py`
- Modify: `apps/backend/src/agentic/workflows/planning/contract.py`
- Modify: `apps/backend/src/agentic/workflows/planning/state.py`
- Modify: `apps/backend/src/agentic/workflows/planning/graph.py`
- Modify: `apps/backend/src/agentic/workflows/planning/nodes/gather_facts.py`
- Modify: `apps/backend/src/agentic/workflows/planning_review/graph.py`
- Test: `apps/backend/tests/test_itinerary_edit_api.py`
- Test: `apps/backend/tests/test_planning_workflow.py`
- Test: `apps/backend/tests/test_planning_review.py`

**Interfaces:**
- Produces `ReplanPreference = Literal["weather_rain", "weather_wind", "weather_sunny", "indoor", "outdoor", "relaxed", "packed", "reduce_travel"]`.
- Extends `ReplanItineraryRequest` with `preferences: tuple[ReplanPreference, ...] = ()` and optional `instruction`.
- Produces `sanitize_replan_preferences(preferences) -> list[str]` and a `PlanningFacts` snapshot carried by `PlanningResult` and `PlannerReviewAdapter`.

**Acceptance Criteria:**
- Legacy note-only requests still work; empty note plus empty preferences returns 422.
- Unknown, duplicate or contradictory preference codes return 422 before planner/runtime calls.
- Structured preferences are fixed server labels; optional note remains allowlist-sanitized.
- Reviewer repair uses the same candidates, opening hours, weather/status and preference feedback without a second gather-facts pass.
- Empty `request_changes` reports and missing reviewers finish with `requires_user_attention=True` and never trigger repair.

- [x] **Step 1: Write failing DTO, privacy, snapshot-reuse and reviewer-gate tests.**
- [x] **Step 2: Run focused backend tests and observe failures.**
- [x] **Step 3: Implement the typed contract, safe preference mapping and fact snapshot transfer.**
- [x] **Step 4: Run focused tests, Ruff and mypy.**
- [ ] **Step 5: Commit backend contract/harness lifecycle changes.**

### Task 2: Add form-style preference sections to the mobile replan screen

**Files:**
- Modify: `apps/mobile/openapi.json`
- Modify: `apps/mobile/src/api/generated/schema.ts`
- Modify: `apps/mobile/src/api/client/tourGuideApi.ts`
- Modify: `apps/mobile/src/features/trip/ItineraryEditScreen.tsx`
- Modify: `apps/mobile/src/features/trip/ItineraryEditScreen.styles.ts`
- Test: `apps/mobile/tests/ItineraryEditScreen.test.tsx`
- Test: `apps/mobile/tests/tourGuideApi.test.ts`

**Interfaces:**
- Consumes Task 1's generated `ReplanPreference[]` request shape.
- Sends `{expected_version, preferences, instruction?}` to the existing replan endpoint.

**Acceptance Criteria:**
- Replan mode renders four sections in order: weather, indoor/outdoor, pace, travel; each uses existing `ChoiceChip` styling and single-select/toggle-clear behavior.
- The note field appears after all sections and remains optional.
- Weather helper text says the selection is a preference and verified forecast remains authoritative.
- Submit requires a chip or non-empty note, serializes only selected codes, and preserves 409 reload-only behavior.
- Existing note/replace/reschedule modes remain unchanged.

- [x] **Step 1: Regenerate OpenAPI and write failing screen/client tests.**
- [x] **Step 2: Run focused mobile tests and observe failures.**
- [x] **Step 3: Implement section state, chip toggles, note ordering and request serialization.**
- [x] **Step 4: Run generated-contract check, focused tests, lint and typecheck.**
- [ ] **Step 5: Commit the mobile preference form slice.**

### Task 3: Reduce repeated and serialized harness work without weakening validation

**Files:**
- Modify: `apps/backend/src/agentic/workflows/planning/nodes/gather_facts.py`
- Modify: `apps/backend/src/agentic/tools/get_travel_time/tool.py`
- Modify: `apps/backend/src/agentic/workflows/planning/nodes/enrich_slots.py`
- Modify: `apps/backend/src/agentic/trace/events.py` only if safe round correlation is needed
- Test: `apps/backend/tests/test_planning_workflow.py`
- Test: `apps/backend/tests/test_agentic_travel_time.py`
- Test: `apps/backend/tests/test_tool_gateway_p2.py`

**Interfaces:**
- Keeps existing tool and planner public signatures.
- Adds request/run-scoped fact snapshots and bounded concurrency constants internal to the harness.

**Acceptance Criteria:**
- Restricted-area/opening-hours checks preserve input order and statuses while provider-backed work is bounded by a semaphore.
- Parsed matrix data is indexed once per destination/data version in a tool instance; TTL, source URL, mode and destination validation remain identical.
- Route/tool failures still produce unavailable/unverified values, never estimates.
- The first planner run and reviewer repair produce identical facts for identical inputs, with no cross-destination snapshot reuse.
- Tests assert bounded overlap/call counts, matrix parse reuse, and invalid-before-review gating without relying on flaky wall-clock thresholds.

- [x] **Step 1: Add failing call-count, cache-key and bounded-overlap tests.**
- [x] **Step 2: Run focused harness tests and observe current repeated/serialized behavior.**
- [x] **Step 3: Implement bounded fact gathering and matrix indexing/snapshot reuse.**
- [x] **Step 4: Run focused backend tests, Ruff format/check and mypy.**
- [ ] **Step 5: Commit harness performance changes.**

### Task 4: End-to-end verification and documentation

**Files:**
- Modify: `docs/design/contracts.md`
- Modify: `docs/design/application-api-matrix.md`
- Modify: `docs/use-cases/UC-02-itinerary.md`
- Test: mobile and backend focused suites

**Acceptance Criteria:**
- Generated OpenAPI is current and mobile uses the typed request.
- Mobile full suite, backend focused suite, format/lint/types and secret scan pass.
- Existing integration failures, if still present, are reported separately from Feature 3 evidence.
- Manual UI path is documented: select chips → optional note → create draft → confirm draft.

- [x] **Step 1: Update contracts/use-case docs from the implemented API.**
- [ ] **Step 2: Run all verification commands and record exact counts.**
- [ ] **Step 3: Commit documentation and final verification evidence.**
