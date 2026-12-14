# Handoff Report: Hybrid LLM-First Chatbot Integration (Chat Tong / Session 3)

**Date:** `2026-12-14`
**Base Branch:** `feat/hybrid-llm-chatbot` (`c8a0d1c`)
**Active Integration Branch:** `feat/hybrid-chatbot-assistant-chat-integration` (`db7fa54` + this handoff report)
**Plan Reference:** `docs/superpowers/plans/2026-12-14-hybrid-llm-chatbot.md`
**ADR:** `docs/adr/20261214-unpinned-chatbot-tools-and-assistant-integration.md` (superseding `docs/adr/20261214-hybrid-chatbot-skills-tools.md`)

---

## 1. Executive Summary

Session 3 of the hybrid LLM-first chatbot refactor plan connects the verified bottom-layer declarative skills and 8 `chatbot` tools to the top-layer "Chat tong" (`assistant_chat` / `AssistantChatScreen`).
All implementation work, unit tests, PostgreSQL integration tests, mobile Jest tests, Playwright mobile/tablet browser E2E tests (with 12 screenshots), and a full 6-turn live real-LLM end-to-end proof have been completed and verified (`Tester Phase 2: PASS`).
Independent code review was started and then intentionally stopped mid-review per handoff request so another teammate can finish the final review, merge `feat/hybrid-chatbot-assistant-chat-integration` into `feat/hybrid-llm-chatbot`, and open the PR to `dev`.

---

## 2. Key Architectural Decisions & What Was Built

1. **Removed the Destination Lock on Unpinned Chat Tong (`chatbot` Actor):**
   - Session 2 mistakenly rejected `context.destination_id=None` for the `chatbot` actor.
   - Because `assistant_chat` (`kind="assistant_chat"`) is an unpinned general travel assistant (`trip_id IS NULL AND destination_id IS NULL`), `AgentToolRegistry` and `build_chatbot_capabilities` now allow `destination_id=None` exclusively for `actor="chatbot"`.
   - Unpinned `chatbot` tools accept a validated `destination_id` (checked against enabled manifests in `DestinationRegistry`) or `trip_id` (for `adjust_itinerary`, strictly owner-verified via `TripService.get_trip(context.user_id, trip_id)` using JWT `sub`).
   - Every tool invocation constructs a strictly scoped per-call `AuthenticatedRunContext` with `destination_id` set before invoking any downstream skill, `NarrationGraph`, `TripPlanningService`, or `TraceRecorder`.
   - `user_id`, `actor`, and `approval_id` remain excluded from all tool schemas, pinned `chatbot` contexts still reject mismatched destinations, and all other actors (`planner`, `trip_companion`, reviewers) remain strictly locked to server `context.destination_id`.

2. **Bounded Tool-Calling Graph & Context-Driven Adjustment (`AssistantChatGraph` + `AssistantChatService`):**
   - `AssistantChatGraph` (`apps/backend/src/agentic/workflows/assistant_chat/graph.py`) runs a bounded 2-node LangGraph (`assistant_chat_respond` <-> `assistant_chat_tools`) capped at `MAX_TOOL_ROUNDS = 4`.
   - It enforces at most 1 write tool (`create_itinerary` or `adjust_itinerary`) per turn, blocks unknown or secondary write tools with guardrail traces, and converts `ToolError` into sanitized `ToolMessage` payloads.
   - `AssistantChatService` (`apps/backend/src/modules/assistant_chat/assistant_chat_service.py`) injects dynamic enabled destinations and `SkillRegistry.render_prompt_catalog()` into the system prompt, appends compact non-PII draft context (`trip_id`, `destination_id`, `version`) from `metadata_json["created_plans"]` inside `_history()` so follow-up turns know which draft to adjust, persists `citations_json` and hydrated `PlanBoardCardDTO` cards (`metadata_json["created_plans"]`), and rolls back any read/tool DB transaction before opening `self._db.begin()`.

3. **Truthfulness Guards on `adjust_itinerary` (Fix Rounds 1 & 2):**
   - `adjust_itinerary` (`apps/backend/src/agentic/tools/adjust_itinerary/tool.py`) only revises stops/pacing/lodging within existing trip dates (`start_date..end_date`) and cannot shorten or extend trip duration.
   - `feedback_requests_duration_change(...)` refuses trip-duration changes before mutating trip version and returns `needs_clarification` with `issues=("duration_change_unsupported",)`.
   - Negated preservation phrases (`không đổi số ngày`, `giữ nguyên thời lượng`, etc.) and scoped stop removals (`Bỏ <POI> khỏi Ngày 2`) are ignored by the duration-change guard so valid Day-2 exclusions proceed normally.
   - Before/after day snapshots compare persisted slots and emit `warnings=("no_itinerary_changes_persisted",)` whenever a replan changes no stops, and both the tool description and system prompt forbid claiming unpersisted edits.

4. **Minimal Mobile Chat Tong UI (`AssistantChatScreen`):**
   - `AssistantChatScreen.tsx` keeps the minimal Chat tong surface (no destination picker or extra modals).
   - Grounded RAG replies render citation badges via `ChatBubble` (`citations_json`).
   - Created and adjusted draft itineraries render clickable `PlanBoardCard` items (`testID="assistant-chat-created-plans"`) with destination names and covers, navigating to `ItineraryResult` via `openTripFromAnyTab`.

---

## 3. Git Commits & File Inventory

Commits on `feat/hybrid-chatbot-assistant-chat-integration` branched from `feat/hybrid-llm-chatbot` (`c8a0d1c`):
- `8b7db5b` - `test(assistant-chat): define unpinned tools and grounded chat red baseline`
- `c1b9acc` - `feat(hybrid-chatbot-assistant-chat-integration): implement unpinned assistant chat integration`
- `05ddb32` - `test(assistant-chat): add phase 2 acceptance journeys and browser proof`
- `7262324` - `fix(assistant-chat): refuse unpersisted duration changes`
- `db7fa54` - `fix(assistant-chat): detect no-op adjustments and duration edge cases`

Key modified/created files (`c8a0d1c..db7fa54`):
- **ADRs & Docs:**
  - `docs/adr/20261214-unpinned-chatbot-tools-and-assistant-integration.md`
  - `docs/adr/20261214-hybrid-chatbot-skills-tools.md` (status updated to Superseded)
  - `docs/adr/README.md`
  - `apps/backend/AGENTS.md`
- **Backend Agentic & Service Layer:**
  - `apps/backend/src/agentic/tools/registry.py`
  - `apps/backend/src/agentic/tools/chatbot_bundle.py`
  - `apps/backend/src/agentic/tools/create_itinerary/{contract.py,tool.py}`
  - `apps/backend/src/agentic/tools/adjust_itinerary/{contract.py,tool.py}`
  - `apps/backend/src/agentic/tools/query_location_knowledge/{contract.py,tool.py}`
  - `apps/backend/src/agentic/skills/runner.py`
  - `apps/backend/src/agentic/trace/event_recorder.py`
  - `apps/backend/src/agentic/workflows/assistant_chat/{contract.py,graph.py}`
  - `apps/backend/src/modules/assistant_chat/assistant_chat_service.py`
  - `apps/backend/src/modules/conversation/conversation_service.py`
  - `apps/backend/src/modules/trip/trip_dto.py`
- **Mobile UI & Trace Labels:**
  - `apps/mobile/src/features/assistant_chat/screens/{AssistantChatScreen.tsx,AssistantChatScreen.styles.ts}`
  - `apps/mobile/src/features/trace/screens/TraceRunSummary.tsx`
- **Tests & CI:**
  - `apps/backend/tests/test_chatbot_skills_and_tools.py`
  - `apps/backend/tests/test_assistant_chat_graph.py`
  - `apps/backend/tests/test_assistant_chat_service.py`
  - `apps/backend/tests/test_adjust_itinerary_duration_guard.py`
  - `apps/backend/tests/assistant_chat_provider.py`
  - `apps/backend/tests/companion_fakes.py`
  - `apps/backend/tests/integration/test_assistant_chat_api.py`
  - `apps/mobile/tests/AssistantChatScreen.test.tsx`
  - `apps/mobile/e2e/assistant-chat.spec.ts`
  - `scripts/run-ci.sh`

---

## 4. Verification Evidence Completed So Far

All checks below ran and passed on `db7fa54` (with mobile E2E verified on `05ddb32`, unchanged in `apps/mobile` thereafter):
- **Phase 1 Anti-Tamper Check (`8b7db5b`):** PASS (`apps/backend/tests/test_chatbot_skills_and_tools.py`, `test_assistant_chat_graph.py`, `test_assistant_chat_service.py`, `apps/mobile/tests/AssistantChatScreen.test.tsx` untouched by Coder).
- **Backend Focused Unit Tests:** `uv run --locked python -m unittest tests.test_chatbot_skills_and_tools tests.test_assistant_chat_graph tests.test_assistant_chat_service tests.test_adjust_itinerary_duration_guard tests.test_assistant_chat_api -v` -> **59 passed, 0 failed**.
- **Backend Real PostgreSQL Integration Tests:** `tests.integration.test_assistant_chat_api` + `tests.integration.test_assistant_chat_privacy` -> **20 passed, 0 failed** (against isolated Postgres with migrations `0001..0013` applied).
- **Duration Guard & No-Op Probes:** 6/6 Vietnamese/English duration-guard probes and 2/2 no-op warning tests passed.
- **Live Real-LLM 6-Turn End-to-End Proof:** PASS in one unpinned `assistant_chat` session against live LLM + Qdrant + Open-Meteo + isolated Postgres (`12` persisted messages):
  1. Natural chat (0 tool calls, empty citations/plans).
  2. Da Lat RAG Q&A returning grounded citation (`da-lat:doc:ga-da-lat:vi`) and `da-lat`-scoped trace.
  3. Nha Trang RAG Q&A in the same session returning grounded citations (`nha-trang:doc:hon-chong:vi`, `hon-tam:vi`, `phong-tuc-trang-phuc:vi`) and `nha-trang`-scoped trace.
  4. `create_itinerary` persisting a 2-day Nha Trang draft trip + hydrated `PlanBoardCardDTO`.
  5. Follow-up `adjust_itinerary` using `"Bỏ Làng nghề Trường Sơn khỏi Ngày 2, không đổi số ngày"`, removing the POI from Day 2 and advancing version `2 -> 3`.
  6. Shortening probe (`"rút gọn chuyến đi vừa tạo xuống còn 1 ngày"`) returning a truthful refusal without claiming the 2-day draft became 1 day.
- **Static Checks & Secret Scan:** Backend `ruff format --check .`, `ruff check .`, `mypy --explicit-package-bases src`, mobile `bun run typecheck`, `bun run lint`, `bun run api:check-generated`, and `./scripts/check-secrets.sh` all passed.
- **Mobile Jest & Playwright Browser E2E:** `bun run test` -> **77 suites, 759 tests passed**; `bun run test:e2e -- e2e/assistant-chat.spec.ts` -> **6 passed** on Mobile (`390x844`) and Tablet (`768x1024`), 12 screenshots verified without overflow or broken images.

### Pre-Existing / Environment Notes
- Two pre-existing unrelated backend test suites fail on base commit `8b7db5b` as well (`tests.test_destination_pois_api` / `tests.test_tool_gateway_p2` observing 4 active restriction areas vs 5, and `tests.test_mock_services_and_eval` / `tests.test_ps1_3_7_foundation_gate` `eval_harness` runner baseline).
- The shared configured `DATABASE_URL` did not yet have migration `0013_assistant_chat_session_kind.sql` applied during verification (isolated test DB applied `0001..0013`).

---

## 5. Remaining Tasks for Next Teammate

1. **Finish Code Review:** Review the diff `origin/feat/hybrid-llm-chatbot..origin/feat/hybrid-chatbot-assistant-chat-integration` (specifically security/ownership isolation, `adjust_itinerary` duration guard, and `AssistantChatScreen` UX) since the automated Reviewer worker was stopped for handoff.
2. **Merge & Open PR:** Merge `feat/hybrid-chatbot-assistant-chat-integration` into `feat/hybrid-llm-chatbot`, run `./scripts/run-ci.sh` post-merge, and open a PR to `dev`.
3. **Apply Pending DB Migration:** Before running Chat tong against the shared database, run `cd apps/backend && uv run python scripts/migrate.py upgrade` so `0013_assistant_chat_session_kind.sql` is applied.
4. **Update Master Plan Doc (Optional):** Check off Step 3 in `docs/superpowers/plans/2026-12-14-hybrid-llm-chatbot.md` if desired upon PR merge.
