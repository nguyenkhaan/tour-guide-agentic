# Chat Plan Intake Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the general-chat planning intake so it handles one trip, asks exactly one templated question per turn, keeps context across turns and side questions, and defers ordinary preference-saving prompts to an inline row on the proposal.

**Architecture:** Deterministic slot filling (spec approach A). One structured model call per turn classifies the turn and extracts a patch. Plain code then merges the patch into a single `PlanDraft`, validates it with `build_trip_profile`, picks the next missing field in a fixed order and renders a template question, or builds a one-plan `PlanProposalDTO`. State stays in `messages.metadata_json["plan_chat_state"]`, so no migration is needed. Proposal approval, `CHAT_PLAN_JOBS` and the plan cards are unchanged.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, LangGraph, SQLAlchemy async, `unittest`. Mobile: Expo/React Native/TypeScript, Bun, Jest.

**Spec:** `docs/superpowers/specs/2026-12-07-chat-plan-intake-redesign-design.md`. Read §5, §6 and §9 before any task.

## Global Constraints

- One plan per proposal. `PlanProposalDTO` is unchanged: `plan_count=1`, `plans=(spec,)`.
- Field order is fixed: `destination → dates → travelers → child_height_cm → budget → lodging (overnight only) → preferences (optional, asked once)`.
- Each planning turn sends at most one question, and the question always comes from the template table, never from the model.
- Never guess dates, travelers, budget or lodging. A duration is not a date.
- Lifetimes: `draft_expires_at` is 24 h after the last planning turn. `proposal_expires_at` is 30 min after the proposal is issued.
- `recent_turns`: the last 6 messages (user and assistant) of the same `agent_session_id` and `user_id`, oldest first, each cut to 300 chars, excluding `background_plan_delivery` messages.
- Template reminder appended to a RAG answer while a draft is pending: VI `"Quay lại kế hoạch: {question}"`, EN `"Back to your plan: {question}"`. Append it only when RAG status is `completed` or `insufficient_evidence`.
- Saved-trip reply (fixed copy). VI: `"Mình chưa đọc được chuyến đã lưu ở đây. Hãy mở chuyến đó trong tab Kế hoạch và bấm Hỏi AI."` EN: `"I can't read saved trips here. Open the trip in the Plans tab and tap Ask AI."`
- `user_id` comes only from JWT `sub`. Every message and state query filters by owner and session.
- Health or sensitive text never reaches a prompt, state or trace.
- No new dependency and no migration. If a public DTO changes, run `bun run api:generate` and `bun run api:check-generated`. None is expected.
- Commits are made only when the user asks, authored by the user, never pushed (user preference). Commit steps below are checkpoints.

## Review Focus

1. **The user answers the pending field and asks a question in the same message** ("15/12–17/12, ở đó lạnh không?"). Expected: treated as `answer` and the draft advances. Pinned in Task 3: `test_patch_with_awaiting_field_forces_answer`.
2. **The user changes destination mid-draft** (Đà Lạt → Nha Trang). Expected: Đà Lạt POIs and the selected hotel are dropped, other fields are kept. Pinned in Task 3: `test_destination_change_clears_destination_scoped_fields`.
3. **The model returns `approve` when no proposal exists, or `answer` when no draft exists.** Expected: coerced to `plan`/`answer` and never treated as approval. Pinned in Task 3: `test_kind_coercion_table`.
4. **The proposal has expired but the draft is alive and the user says "chốt nhé".** Expected: a new proposal and no job. Pinned in Task 5: `test_expired_proposal_text_approval_reproposes`.
5. **Rows saved with the legacy `ChatPlanState`.** Expected: no active draft, and history shows `expired` rather than dropping the card. Pinned in Task 1 (`test_legacy_state_reads_as_expired`) and Task 7.

---

## File Structure

| File | Responsibility |
| --- | --- |
| `apps/backend/src/agentic/workflows/plan_chat/contract.py` (rewrite) | `PlanField`, `TurnKind`, `PlanPatch`, `PlanTurn`, `PlanDraft`, `PlanIntakeState`, `PlanChatOutcome`, `read_plan_state()` |
| `apps/backend/src/agentic/workflows/plan_chat/questions.py` (new) | Template table, `next_field()`, `render_question()` |
| `apps/backend/src/agentic/workflows/plan_chat/merge.py` (new) | `coerce_kind()`, `apply_patch()` |
| `apps/backend/src/agentic/workflows/plan_chat/nodes.py` (rewrite) | `classify_turn()` (model call), `resolve_draft()` (profile defaults, validation, spec); keeps `proposal_profile()` |
| `apps/backend/src/agentic/workflows/plan_chat/graph.py` (rewrite) | `run_plan_chat()`: graph `classify → merge_validate → next_step` |
| `apps/backend/src/modules/narration/narration_service.py` | `_plan_turn` rewrite, routing in `narrate`, RAG reminder, deferred memory suggestions in `start_run` / `_execute_run` |
| `apps/backend/src/modules/conversation/conversation_service.py:860-870` | History expiry via `read_plan_state()` |
| `apps/mobile/src/features/guide/components/PlanMemoryRow.tsx` (new) | Inline "Lưu / Không" row |
| `apps/mobile/src/features/guide/screens/NarrationChatScreen.tsx` | Gate `offer()`; keep row state by `proposal_id` |
| Docs | `docs/product/decisions.md` (D-26 update), `docs/use-cases/UC-07-memory.md`, ADR `20261205`, `scripts/run-ci.sh` test list |

---

### Task 1: State contract and legacy reader

**Files:**
- Rewrite: `apps/backend/src/agentic/workflows/plan_chat/contract.py`
- Test: `apps/backend/tests/test_plan_chat_contract.py`

**Interfaces:**
- Produces:
  - `PlanField = Literal["destination","dates","travelers","child_height_cm","budget","lodging","preferences"]`
  - `TurnKind = Literal["plan","answer","knowledge","saved_trip","approve","cancel"]`
  - `class PlanPatch(TripProfileExtractionFields)` adds `notes: str | None` (max 200).
  - `class PlanTurn(BaseModel)`, frozen, `extra="forbid"`: `kind: TurnKind`, `patch: PlanPatch = PlanPatch()`, `add_poi_ids: list[NonEmptyStr]` (max 20), `remove_poi_ids: list[NonEmptyStr]` (max 20), `start_new_plan: bool = False`, `preferences_declined: bool = False`.
  - `class PlanDraft(TripProfileExtractionFields)`: `preferred_poi_ids: list[NonEmptyStr]` (max 20), `notes: str | None`, `preferences_asked: bool = False`.
  - `class PlanIntakeState(BaseModel)`, frozen: `version: Literal[2] = 2`, `draft: PlanDraft`, `awaiting_field: PlanField | None`, `proposal: PlanProposalDTO | None = None`, `preference_message_ids: tuple[UUID, ...] = ()`, `draft_expires_at: datetime`, `proposal_expires_at: datetime | None = None`.
  - `PREFERRED_POI_LIMIT = 20`, `PLAN_APPROVAL_INTERRUPTED = "plan_approval_interrupted"` (kept), `DRAFT_TTL = timedelta(hours=24)`, `PROPOSAL_TTL = timedelta(minutes=30)`.
  - `class LegacyPlanState(NamedTuple)`: `proposal: PlanProposalDTO | None`, `expires_at: datetime`.
  - `read_plan_state(raw: object) -> PlanIntakeState | LegacyPlanState | None`. Version 2 goes to `PlanIntakeState`. A dict with an `intake` key and an `expires_at` goes to `LegacyPlanState`. Anything invalid returns `None`.
  - `class PlanChatOutcome(BaseModel)`: `kind: TurnKind`, `state: PlanIntakeState | None`, `question: str | None`, `spec: PlanProposalSpecDTO | None`, `unsupported: bool = False`.
- Removes: `PlanChatInput`, `PlanChatDecision`, `PlanChatExtraction`, `ChatPlanState`, `ResolvedChatPlan`, `ProposalAction`. `PendingProposalStatus` stays (used by the adjacency logic).

- [ ] **Step 1: Write failing tests.**
  - `test_state_round_trips_through_json`: `PlanIntakeState.model_validate(state.model_dump(mode="json")) == state`.
  - `test_legacy_state_reads_as_expired`: given `{"intake": {...}, "proposal": <valid proposal json>, "expires_at": "<iso>"}`, `read_plan_state` returns `LegacyPlanState` with the proposal and `expires_at`.
  - `test_garbage_state_reads_as_none`: inputs `None`, `{}`, `{"version": 2}` all return `None`.
  - `test_plan_turn_rejects_extra_fields`: `PlanTurn.model_validate({"kind": "plan", "plan_index": 1})` raises `ValidationError`.
- [ ] **Step 2: Run** `cd apps/backend && uv run --locked python -m unittest tests.test_plan_chat_contract -v`. Expected: FAIL (ImportError).
- [ ] **Step 3: Implement** `contract.py` per Interfaces.
- [ ] **Step 4: Run** the same command. Expected: PASS. Old imports elsewhere now break; Tasks 4–5 fix them.
- [ ] **Step 5: Checkpoint/commit:** `feat(plan-chat): single-draft intake state contract`.

### Task 2: Field order and template questions

**Files:**
- Create: `apps/backend/src/agentic/workflows/plan_chat/questions.py`
- Test: `apps/backend/tests/test_plan_chat_questions.py`

**Interfaces:**
- Consumes: `PlanDraft`, `PlanField` (Task 1); `TripProfile`, `ClarificationQuestion` from `validate_profile.build_trip_profile`.
- Produces:
  - `next_field(draft: PlanDraft, profile: TripProfile, questions: tuple[ClarificationQuestion, ...]) -> PlanField | None`
  - `render_question(field: PlanField, draft: PlanDraft, language: Language, destination_name: str | None, invalid_reason: str | None) -> str`
  - `invalid_reason(field: PlanField, profile: TripProfile, language: Language) -> str | None`

**Rules:**
- **`next_field`:** return the first field in the fixed order that is missing or invalid.
  - Map `profile.missing_info` and `questions[*].field` to `PlanField`: `"destination"`, `"dates"`, `"travelers"`, `"child_height_cm"`, `"budget"`.
  - `lodging`: when `start_date < end_date` and `profile.lodging is None`.
  - `preferences`: when `not draft.preferences_asked and not draft.interests and draft.pace is None`.
  - Otherwise return `None`.
- **`render_question`:** one sentence ending in `?`, optionally preceded by a context prefix built from known fields, e.g. `"Chuyến Đà Lạt · 2 người lớn. "`.
  - `dates`: if `stated_duration_days` is set and `start_date` is not, ask only for the start date: VI `"…{n} ngày, bạn bắt đầu từ ngày nào?"`.
  - `invalid_reason`: when not `None`, place it before the question.
  - Copy for the other fields is left to the implementer (spec §10). It must be a single question.

- [ ] **Step 1: Write failing tests** (build the profile with `build_trip_profile(TripProfileExtraction(...))`):
  - `test_order_destination_first`: an empty draft gives `"destination"`.
  - `test_order_after_destination_is_dates`, then `travelers`, then `budget`.
  - `test_child_height_comes_after_travelers_before_budget`: travelers with a child of age 6, no height, budget missing → `"child_height_cm"`.
  - `test_lodging_only_when_overnight`: same-day trip → skips lodging; 2-day trip → `"lodging"`.
  - `test_preferences_asked_once`: complete draft with `preferences_asked=False` and no interests → `"preferences"`; with `preferences_asked=True` → `None`.
  - `test_profile_defaults_skip_fields`: draft already holding travelers and budget (as if filled from the profile) → those fields are never returned.
  - `test_rendered_question_is_single_question`: for every field in both languages, `text.count("?") == 1`.
  - `test_duration_without_start_asks_start_only`: `stated_duration_days=3` → text contains `"3 ngày"` and not `"đến ngày nào"`.
  - `test_invalid_dates_include_reason`: a 6-day range → `invalid_reason("dates", …)` is not None and appears in the rendered text.
- [ ] **Step 2: Run** `uv run --locked python -m unittest tests.test_plan_chat_questions -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `questions.py`.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Checkpoint/commit:** `feat(plan-chat): fixed field order and template questions`.

### Task 3: Kind coercion and patch merge

**Files:**
- Create: `apps/backend/src/agentic/workflows/plan_chat/merge.py`
- Test: `apps/backend/tests/test_plan_chat_merge.py`

**Interfaces:**
- Consumes: Task 1 types; `DestinationRegistry`; `destination_id_for_name` from `intake/nodes/validate_profile.py`; `sanitize_replan_instruction`.
- Produces:
  - `coerce_kind(turn: PlanTurn, state: PlanIntakeState | None, now: datetime) -> TurnKind`
  - `apply_patch(draft: PlanDraft, turn: PlanTurn, registry: DestinationRegistry) -> PlanDraft`
  - `new_draft() -> PlanDraft`

**Coercion table** (`active` = state exists and `draft_expires_at > now`; `proposal_open` = `active` and proposal status is `awaiting_approval` and `proposal_expires_at > now`):

| Model kind | Not active | Active, no open proposal | Proposal open |
| --- | --- | --- | --- |
| `plan` | `plan` | `answer`, or `plan` if `start_new_plan` | `answer`, or `plan` if `start_new_plan` |
| `answer` | `plan` | `answer` | `answer` |
| `knowledge` | `knowledge` | `answer` if the patch sets the awaiting field, else `knowledge` | same as previous column |
| `saved_trip` | `saved_trip` | `saved_trip` | `saved_trip` |
| `approve` | `plan` | `answer` | `approve` |
| `cancel` | `plan` | `cancel` | `cancel` |

"Patch sets the awaiting field" means:
- `destination`: `requested_destination`
- `dates`: `start_date`, `end_date` or `stated_duration_days`
- `travelers`: `travelers`
- `child_height_cm`: `travelers.child_heights_cm`
- `budget`: `budget_vnd.total`
- `lodging`: `lodging`
- `preferences`: `interests`, `pace`, `transport` or `preferences_declined`

**Merge rules:**
- Every non-default patch field overwrites the draft field.
- `destination_id` is recomputed with `destination_id_for_name(requested_destination)`. When it changes, clear `preferred_poi_ids` and a `selected` lodging.
- `preferred_poi_ids = dedupe(old + add) - remove`, keeping only IDs in the draft destination's catalog, at most `PREFERRED_POI_LIMIT` (extra IDs are dropped).
- Keep the existing date and traveler merge rules from the old `nodes.py:300-323`: drop `stated_duration_days` when it conflicts with a changed range; keep the old `adults` when the patch changes only children.
- `notes` go through `sanitize_replan_instruction`. Keep them only if they start with `"Apply only these server-approved preferences:"`.
- Clear `travelers.mobility_notes` and `hard_constraints`, as the current code does.
- `preferences_asked` becomes `True` when the patch sets interests, pace or transport, or when `preferences_declined` is set.

- [ ] **Step 1: Write failing tests:**
  - `test_kind_coercion_table`: parametrized over every row/column cell of the table.
  - `test_patch_with_awaiting_field_forces_answer`: awaiting `dates`, model says `knowledge`, patch has `start_date` → `answer`.
  - `test_short_answer_fills_destination`: patch `requested_destination="Đà Lạt"` → `destination_id == "da-lat"`.
  - `test_destination_change_clears_destination_scoped_fields`: Đà Lạt draft with `preferred_poi_ids=["da-lat:poi:003"]` and selected lodging; patch to "Nha Trang" → POIs `[]`, lodging `None`; adults and dates kept.
  - `test_poi_add_remove_and_catalog_filter`: add `["da-lat:poi:009","nha-trang:poi:001"]`, remove `["da-lat:poi:003"]` → only `"da-lat:poi:009"` added and 003 removed.
  - `test_children_patch_keeps_adults`, `test_range_change_drops_conflicting_duration`.
  - `test_unapproved_notes_dropped`.
- [ ] **Step 2: Run** `uv run --locked python -m unittest tests.test_plan_chat_merge -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `merge.py`.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Checkpoint/commit:** `feat(plan-chat): deterministic turn coercion and draft merge`.

### Task 4: Classifier node, resolver and graph

**Files:**
- Rewrite: `apps/backend/src/agentic/workflows/plan_chat/nodes.py`, `graph.py`
- Test: `apps/backend/tests/test_plan_chat_graph.py` (reuse the `FixedModel` pattern from `tests/test_chat_plan_llm_first.py:38-50`)
- Delete: `apps/backend/tests/test_chat_plan_llm_first.py`, which only covers the removed multi-plan extractor. Port any single-plan lodging/date extraction case that still applies to the new prompt.

**Interfaces:**
- Consumes: Tasks 1–3; `invoke_structured_model`; `build_trip_profile`; `PlannerMemoryPolicy`; `UserPreferenceSnapshot`.
- Produces:
  - `classify_turn(runtime: AgentRuntime, registry: DestinationRegistry, message: str, state: PlanIntakeState | None, recent_turns: Sequence[tuple[Literal["user","assistant"], str]], pending_question: str | None) -> PlanTurn`
    - One call to `invoke_structured_model(runtime, PlanTurn, …, node="plan_chat_classify", operation="extract")`.
    - The JSON payload contains: `today`, `destination_catalog`, `poi_catalog` (only the draft's destination if set, else all), `draft`, `awaiting_field`, `pending_question`, `has_pending_proposal`, `recent_turns`, `message`.
    - The system prompt (under 40 lines) keeps the safety rules listed in spec §6.2 and drops every multi-plan instruction.
  - `resolve_draft(draft: PlanDraft, defaults: UserPreferenceSnapshot, registry: DestinationRegistry, language: Language) -> tuple[TripProfile, PlanField | None, str | None, PlanProposalSpecDTO | None]`, returning `(profile, next_field, question, spec)`.
    - Fill fields missing from the draft from `defaults`, with the same loop as old `resolve_plan` (`nodes.py:349-366`), recording `defaulted_fields` / `overridden_fields`.
    - Then `build_trip_profile`, then `next_field`.
    - If no field is left, build the spec with `plan_index=1`, `variation_focus=None`, `title=None`.
    - `profile.route == "unsupported"` returns `next_field="destination"` with a question listing the supported names (from `registry.catalog()`).
  - `run_plan_chat(runtime, registry, message: str, state: PlanIntakeState | None, recent_turns, language: Language, read_preferences: Callable[[str | None], Awaitable[UserPreferenceSnapshot]], now: datetime) -> PlanChatOutcome`
    - Graph: `classify` → `merge_validate` → `next_step`.
    - For `knowledge`, `saved_trip`, `approve` and `cancel`, skip merge and return `state` unchanged.
    - For `plan` and `answer`, merge into the draft (a new draft for `plan`), resolve, and return a new state:
      - `awaiting_field = next_field`
      - `draft_expires_at = now + DRAFT_TTL`
      - `proposal = None` (Task 5 attaches the proposal)
      - `preference_message_ids` carried over, or reset for `plan`.
    - The `preferences_asked` flag is set to `True` on the draft whenever the outgoing question is the `preferences` question.
  - Keep `proposal_profile(spec, language)` unchanged.

- [ ] **Step 1: Write failing tests:**
  - `test_two_people_then_destination_asks_dates`. Turn 1: model `PlanTurn(kind="plan", patch=PlanPatch(travelers=ExtractedTravelers(adults=2)))` → outcome `awaiting_field="destination"`, one question. Turn 2: same state, model `PlanTurn(kind="knowledge", patch=PlanPatch(requested_destination="Đà Lạt"))` → `kind=="answer"`, `awaiting_field=="dates"`.
  - `test_full_message_yields_spec`: a complete patch plus `interests=["cafe"]` → `spec` set, `spec.plan_index == 1`, `spec.adults == 2`.
  - `test_profile_defaults_fill_and_are_marked`: defaults with travelers and budget → those fields are not asked, `spec.defaulted_fields` contains `"travelers"` and `"budget_total_vnd"`.
  - `test_unsupported_destination_asks_destination_again`.
  - `test_prompt_contains_recent_turns_and_pending_question`: the model's HumanMessage JSON has `recent_turns` and `pending_question`.
  - `test_knowledge_keeps_state_untouched`.
- [ ] **Step 2: Run** `uv run --locked python -m unittest tests.test_plan_chat_graph -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `nodes.py` and `graph.py`.
- [ ] **Step 4: Run** `uv run --locked python -m unittest tests.test_plan_chat_contract tests.test_plan_chat_questions tests.test_plan_chat_merge tests.test_plan_chat_graph -v`. Expected: PASS.
- [ ] **Step 5: Checkpoint/commit:** `feat(plan-chat): single-call classifier and one-question resolver`.

### Task 5: Rewrite `_plan_turn` and routing in `narrate`

**Files:**
- Modify: `apps/backend/src/modules/narration/narration_service.py`: `narrate` (`:426-501`), `_plan_turn` (`:713-1078`), `_latest_plan_state` (`:691-711`), `_mark_plan_approval_interrupted` (`:636-649`), `_resolve_proposal` (`:1080-1089`), `_proposal_summary` (`:136-206`)
- Test: `apps/backend/tests/test_chat_plan_intake_service.py` (new; reuse the mock-DB setup in `tests/test_chat_plan_routing_152.py:31-130`)
- Rewrite or delete: `tests/test_chat_plan_routing_152.py`, `tests/test_chat_plan_dates_150.py`, `tests/test_chat_plan_localization_155.py`, the multi-plan parts of `tests/test_chat_plan_creation.py`, and `tests/integration/test_chat_plan_routing_152_api.py`. Keep every case that is still valid for one plan. Delete cases about `plan_count`, `plan_index` or per-plan edits.
- Keep passing unchanged: `tests/test_chat_plan_approval_guard.py`, `tests/test_chat_plan_background_jobs.py`, `tests/test_chat_plan_review_outcome_151.py`, `tests/test_chat_plan_boundaries.py`. Adjust only state fixtures from `ChatPlanState` to `PlanIntakeState`.

**Interfaces:**
- Consumes: `run_plan_chat`, `read_plan_state`, `PlanIntakeState`, `PROPOSAL_TTL` (Tasks 1, 4).
- Produces:
  - `@dataclass class RouteToKnowledge: reminder: str | None`. `_plan_turn` returns `NarrationResponse | RouteToKnowledge`; plain `None` is no longer used.
  - `@dataclass class NarrationTurnInfo`, mutable, passed into `narrate(..., turn_info: NarrationTurnInfo | None = None)`. Fields:
    - `route: Literal["plan","knowledge"] = "knowledge"`
    - `proposal_issued: bool = False`
    - `user_message_id: UUID | None = None`
    - `preference_message_ids: tuple[UUID, ...] = ()`

    Task 6 reads these.
  - `_latest_plan_state(session_id, subject) -> tuple[MessageModel | None, PlanIntakeState | None]`. Legacy or invalid state counts as `None`.
  - `_recent_turns_for_plan(session_id, subject) -> tuple[tuple[str, str], ...]`, following the Global Constraints rule.

**Behaviour:**
1. **Routing condition in `narrate`.** In a general chat with no `trip_id`, call `_plan_turn` when `question is not None`, or `body.action` is set, or `prepared.only_preferences and prepared.safe_text`. Pass `question or prepared.safe_text`.
   - `RouteToKnowledge` → continue to the existing RAG / `memory_only` path.
   - After RAG, if `reminder` is set and `result.status in {"completed","insufficient_evidence"}` and `result.answer`, append `"\n\n" + reminder` to the answer before `_save_messages`.
2. **`_plan_turn`.**
   - Load state. Reject `trip_id` / knowledge-only sessions as today (`:847-852`).
   - Button actions (`body.action`) go to the existing `finish_action`. Proposal validity now checks `proposal_expires_at > now`.
   - Otherwise call `run_plan_chat` with the recent turns and the pending question re-rendered from state.
   - Branch on `outcome.kind`:
     - `knowledge`: return `RouteToKnowledge(reminder=…)` if there is an active draft with `awaiting_field`, else `RouteToKnowledge(None)`.
     - `saved_trip`: save the fixed reply, `status="completed"`, keeping the existing state.
     - `approve` / `cancel`: keep the existing adjacency logic (`:924-972`) unchanged. When `cancel` targets a draft without an open proposal, clear the state (save `plan_chat_state=None`) with VI copy `"Đã huỷ kế hoạch đang lập."` / EN `"Cancelled the plan in progress."`.
     - `plan` / `answer` with a question: `status="needs_clarification"`, `persisted=True`, answer = the question.
     - `plan` / `answer` with a spec: `PlanProposalDTO(proposal_id=uuid4(), status="awaiting_approval", plan_count=1, plans=(spec,))`, `proposal_expires_at = now + PROPOSAL_TTL`, answer = `_proposal_summary`. Drop the multi-plan "Kế hoạch N:" and focus lines.
     - Keep the supersede/expire handling of the previous open proposal and the `409 The plan proposal changed` check (`:1038-1077`).
   - Fill `turn_info`: `route="plan"`, `proposal_issued`, and `user_message_id`. `_save_messages` must return the created user `MessageModel.message_id`; change its return type to `UUID`.
   - When `turn_info.route=="plan"`, preference message IDs are written by Task 6.
3. **Remove** the `PREFERRED_POI_LIMIT` clarification and `plan_count > 3` branches.

- [ ] **Step 1: Write failing tests** (mock model returns scripted `PlanTurn`s; mock DB holds the latest state row):
  - `test_two_people_then_da_lat_never_hits_rag`: two turns over `/api/narration/runs`; the RAG graph mock is never called; second answer contains one `?`.
  - `test_preference_only_message_reaches_plan_turn`: question `"mình thích cà phê, đi chậm thôi"` (where `prepare_memory_input` sets `only_preferences`) → `_plan_turn` is called and the response is not `memory_only`.
  - `test_knowledge_mid_draft_appends_reminder_and_keeps_state`: the answer ends with `"Quay lại kế hoạch: "` plus the pending question; the latest `plan_chat_state` is unchanged.
  - `test_rag_failure_mid_draft_saves_nothing`: RAG `provider_unavailable` → no messages added and no reminder.
  - `test_saved_trip_gets_fixed_reply`.
  - `test_edit_after_proposal_supersedes`: the old proposal becomes `superseded` and the new one has `plan_count == 1`.
  - `test_expired_proposal_text_approval_reproposes`: proposal older than 30 min, draft younger than 24 h, the model says `approve` → coerced to `answer`, a new proposal is issued, `CHAT_PLAN_JOBS.reserve` is not called.
  - `test_recent_turns_filtered_by_owner_and_session`: the query in `_recent_turns_for_plan` filters on both `agent_session_id` and `user_id` (assert on the compiled SQL `where` clauses, as the existing mock-DB tests do).
- [ ] **Step 2: Run** `uv run --locked python -m unittest tests.test_chat_plan_intake_service -v`. Expected: FAIL.
- [ ] **Step 3: Implement** per Behaviour, and update the kept test fixtures to `PlanIntakeState`.
- [ ] **Step 4: Run** `uv run --locked python -m unittest tests.test_chat_plan_intake_service tests.test_chat_plan_approval_guard tests.test_chat_plan_creation tests.test_chat_plan_review_outcome_151 tests.test_chat_plan_boundaries tests.test_chat_plan_background_jobs tests.test_narration -v`. Expected: PASS.
- [ ] **Step 5: Checkpoint/commit:** `feat(plan-chat): state-driven routing and one-question turns`.

### Task 6: Deferred memory suggestions (backend)

**Files:**
- Modify: `apps/backend/src/modules/narration/narration_service.py`: `NarrationRun` (`:63-75`), `start_run` (`:292-311`), `_execute_run` (`:361-424`), `_plan_turn` (state write)
- Test: `apps/backend/tests/test_chat_plan_memory_deferral.py`

**Interfaces:**
- Consumes: `NarrationTurnInfo` (Task 5); `prepare_memory_input`, `combine_memory_inputs`, `PreparedMemoryInput`, `MemoryProposalService.suggest_for_input`.
- Produces:
  - `NarrationRun.prepared: PreparedMemoryInput | None = None` and `NarrationRun.defer_suggestion: bool = False`.
  - `_is_sensitive_input(prepared: PreparedMemoryInput) -> bool`: true when `prepared.redacted`, `prepared.needs_clarification` or `prepared.unsupported_destination` is set.

**Behaviour:**
- **`start_run`.** When `general_chat and trip_id is None`, set `record.prepared = prepared` and `record.defer_suggestion = True`, and do **not** call `suggest_for_input`. All other runs keep the current behaviour.
- **`_plan_turn` state write.** When `prepared.candidates` is non-empty and not sensitive, append `user_message_id` to `preference_message_ids` in the same state saved in the same commit. On `plan` (a new draft), reset the list first. `_plan_turn` receives `prepared` as a new keyword argument from `narrate`.
- **`_plan_turn` proposal turn.**
  - Load the messages in `state.preference_message_ids` with an owner and session filter.
  - Run `combine_memory_inputs(*(prepare_memory_input(m.content, destination_id) for m in rows))`.
  - Store the result as `turn_info.deferred_prepared`. Add the field `deferred_prepared: PreparedMemoryInput | None = None` to `NarrationTurnInfo`.
- **`_execute_run` after `narrate`, inside the same `database` session, when `record.defer_suggestion` and `user` is set:**
  - `turn_info.route == "knowledge"`, or the input is sensitive: `suggest_for_input(user, record.prepared)`.
  - `turn_info.route == "plan"` and `proposal_issued` and `deferred_prepared` has candidates: `suggest_for_input(user, turn_info.deferred_prepared)`.
  - Otherwise: no suggestion.
  - When a suggestion is returned, set `record.proposer_jti = user.jti` and put the suggestion into the same `model_copy` that sets `status="completed"`, so polling never sees a completed run without it.
- **Sync `POST /api/narration`** returns no suggestion (unchanged).

- [ ] **Step 1: Write failing tests:**
  - `test_planning_question_turn_has_no_memory_suggestion`.
  - `test_preference_message_id_recorded_in_state`.
  - `test_proposal_turn_creates_fresh_proposals_with_current_jti`: the preference stated on turn 1 with user `jti="a"`; the proposal turn runs with `jti="b"` → suggestion present, `record.proposer_jti == "b"`, and `_run_view` under `jti="b"` returns it.
  - `test_health_statement_in_planning_suggests_immediately`: `"bé dị ứng đậu phộng"` → suggestion present on that turn; the state's `preference_message_ids` is empty; the model payload does not contain `"đậu phộng"`.
  - `test_knowledge_turn_in_general_chat_still_suggests_after_completion`.
  - `test_knowledge_entry_point_unchanged`: with `intent="knowledge"`, the suggestion is set in `start_run` as today.
- [ ] **Step 2: Run** `uv run --locked python -m unittest tests.test_chat_plan_memory_deferral -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the same command plus `tests.test_narration tests.test_chat_plan_intake_service`. Expected: PASS.
- [ ] **Step 5: Checkpoint/commit:** `feat(plan-chat): defer ordinary preference prompts to the proposal turn`.

### Task 7: History expiry reader

**Files:**
- Modify: `apps/backend/src/modules/conversation/conversation_service.py:19`, `:855-870`
- Test: add to `apps/backend/tests/test_conversation_api.py`

**Interfaces:** consumes `read_plan_state`, `PlanIntakeState`, `LegacyPlanState` (Task 1).

**Behaviour:** an `awaiting_approval` proposal is shown as `expired` when:
- the state is `PlanIntakeState` and `proposal_expires_at` is missing or `<= now`, or
- the state is `LegacyPlanState` and `expires_at <= now`.

The card is never dropped because of a legacy state.

- [ ] **Step 1: Write failing tests:** `test_history_marks_expired_v2_proposal` and `test_history_keeps_legacy_proposal_card_as_expired`.
- [ ] **Step 2: Run** `uv run --locked python -m unittest tests.test_conversation_api -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Checkpoint/commit:** `fix(conversation): read single-draft plan state in history`.

### Task 8: Mobile inline preference row

**Files:**
- Create: `apps/mobile/src/features/guide/components/PlanMemoryRow.tsx`
- Modify: `apps/mobile/src/features/guide/screens/NarrationChatScreen.tsx`: polling loop `:324-328`, `finish` `:266-297`, `renderProposal` `:398-425`
- Modify: `apps/mobile/src/features/profile/components/MemorySuggestionDialog.tsx`: export a way to open the existing dialog for one proposal, e.g. `useMemorySuggestion().offer({status:"proposed", proposals:[p], message})`, which already works.
- Test: `apps/mobile/tests/PlanMemoryRow.test.tsx`; update `tests/ChatPlanClarification153.test.tsx`, `tests/NarrationChatPlanning.test.tsx`, `tests/ChatPlanLocalization155.test.tsx`, and remove the multi-plan cases.

**Interfaces:**
- `PlanMemoryRow({ proposals, onSave, onDiscard, onNeedsDialog, disabled }: { proposals: MemoryProposal[]; onSave(p: MemoryProposal): Promise<void>; onDiscard(p: MemoryProposal): Promise<void>; onNeedsDialog(p: MemoryProposal): void; disabled: boolean })`.
- Copy:
  - prompt: `Lưu "{items}" cho các chuyến sau?`, where items are `memoryTitle(p)` joined by `", "`;
  - buttons: `Lưu` and `Không` (`AppButton size="compact" fullWidth={false}`; `Không` uses `variant="outline"`);
  - done states: `Đã lưu sở thích.` / `Đã bỏ qua.`
  - Styling uses existing `tokens` and the `MemorySuggestionDialog.styles` patterns only (user preference: no theme drift).
- Screen state: `const [planMemory, setPlanMemory] = useState<Record<string, MemoryProposal[]>>({})`, keyed by `proposal_id`.

**Behaviour:**
- **When `chatIntent === "auto"`:**
  - Skip `offer()` while `run.status === "running"`.
  - After the run completes: if `run.result.plan_proposal?.status === "awaiting_approval"` and `run.memory_suggestion?.status === "proposed"`, store the current proposals in `planMemory[proposal_id]`.
  - Otherwise call `offer()` as today.
- **When `chatIntent !== "auto"`:** keep the current behaviour.
- **Lưu:**
  - For a proposal with `sensitivity === "sensitive"` or non-empty `conflicting_memory_ids`, call `onNeedsDialog`, which opens the existing dialog through `offer()`.
  - For other proposals, call `confirmMemoryProposal(id)`.
  - Record decisions with the existing `record(sessionId)` listener.
- **Không:** `declineMemoryProposal` for each proposal.
- **Errors:** a 404 or 409 shows the dialog's `expiredMessage` inline.

- [ ] **Step 1: Write failing tests:**
  - `PlanMemoryRow`: renders items; `Lưu` calls `onSave` for normal proposals and `onNeedsDialog` for sensitive or conflicting ones; `Không` calls `onDiscard`.
  - Screen: no dialog is shown on a `needs_clarification` planning turn even when the run had `memory_suggestion`; on the proposal turn the row is shown under the approve/cancel buttons and stays after history reload; approve still works while the row is pending.
- [ ] **Step 2: Run** `cd apps/mobile && bun run test -- PlanMemoryRow NarrationChatPlanning ChatPlanClarification153 ChatPlanLocalization155`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the same command, then `bun run lint && bun run typecheck && bun run api:check-generated`. Expected: PASS, no drift.
- [ ] **Step 5: Checkpoint/commit:** `feat(mobile): inline preference row on chat plan proposals`.

### Task 9: Decisions, docs and CI list

**Files:**
- Modify: `docs/product/decisions.md` (append a dated D-26 update), `docs/use-cases/UC-07-memory.md:35-37`, `docs/adr/20261205-bg-multi-agent-chat-planning.md` (note one plan per proposal), `scripts/run-ci.sh:41` (test list), `apps/backend/AGENTS.md` / `apps/mobile/AGENTS.md` (only if they mention multi-plan chat).

**Content:**
- **D-26 update dated 07/12/2026, marked "chờ nhóm xác nhận":**
  - one plan per proposal;
  - state-driven routing between RAG and planning, with a one-question template;
  - draft lifetime 24 h, proposal lifetime 30 min;
  - ordinary preferences deferred to an inline row on the proposal, while health statements still prompt immediately;
  - saved-trip questions redirected to Hỏi AI.
- **UC-07:** in general-chat planning turns, ordinary memory suggestions appear on the proposal turn; sensitive or health suggestions and `needs_clarification` appear on the turn itself.
- **`run-ci.sh`:** replace `tests.test_chat_plan_llm_first`, `tests.test_chat_plan_dates_150`, `tests.test_chat_plan_localization_155` and `tests.test_chat_plan_routing_152` with the tests that now exist: `tests.test_plan_chat_contract`, `tests.test_plan_chat_questions`, `tests.test_plan_chat_merge`, `tests.test_plan_chat_graph`, `tests.test_chat_plan_intake_service`, `tests.test_chat_plan_memory_deferral`, plus any rewritten files kept from Task 5.

- [ ] **Step 1: Edit** the docs and the CI list.
- [ ] **Step 2: Run** `./scripts/check-secrets.sh` and `grep -rn "test_chat_plan_llm_first\|ChatPlanState\|PlanChatExtraction" apps scripts docs --include=*.py --include=*.sh --include=*.md`. Expected: the scan passes and grep finds no live references (historical reports excepted).
- [ ] **Step 3: Checkpoint/commit:** `docs(plan-chat): record single-plan intake decision`.

### Task 10: Full verification

- [ ] **Step 1:** `cd apps/backend && uv run --locked ruff format --check . && uv run --locked ruff check . && uv run --locked mypy --explicit-package-bases src`. Expected: clean.
- [ ] **Step 2:** `cd ../.. && ./scripts/run-ci.sh`. Expected: PASS. Report any failure with its output; do not skip it.
- [ ] **Step 3: Manual smoke.**
  - Start the app with `./scripts/run-dev.sh`.
  - In Cuộc trò chuyện mới, type `Tôi muốn một chuyến đi 2 người`, then `Đà Lạt`, then a date range, a budget and a lodging choice, then `thích cà phê`.
  - Expected: one question per turn, then a proposal with the Lưu/Không row.
  - Mid-way, ask `Hồ Xuân Hương có gì?`. Expected: a cited answer followed by "Quay lại kế hoạch: …".
- [ ] **Step 4:** eval work is tracked in `evals/todo.md` (suite `uc01-plan-chat`). Thresholds need team sign-off first, so the eval is out of scope for this plan.
