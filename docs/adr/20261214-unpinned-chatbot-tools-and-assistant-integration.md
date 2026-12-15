# Unpinned Chatbot Tools and Top-Layer Assistant Chat Integration

- **Status:** `Accepted`
- **Date:** `2026-12-14`
- **Related Spec / PR:** `.pipeline/hybrid-chatbot-assistant-chat-integration/spec.md`
- **Supersedes:** [20261214-hybrid-chatbot-skills-tools.md](20261214-hybrid-chatbot-skills-tools.md)

---

## 1. Context and Problem Statement

The hybrid chatbot architecture separates a top-layer LLM-first conversational assistant (`assistant_chat` / Chat tong) from bottom-layer deterministic-guarded workflows for itinerary planning, adjustment, and location Q&A.
In `docs/adr/20261214-hybrid-chatbot-skills-tools.md`, the `chatbot` actor was locked to a mandatory pre-pinned `context.destination_id`, assuming the UI or session would lock the user into one city before any tool could be bound.
However, Chat tong (`kind="assistant_chat"`) is an unpinned general travel assistant where `agent_sessions` intentionally leaves `destination_id` and `trip_id` as `NULL` so travelers can converse freely.
This lets travelers ask about multiple destinations (such as Da Lat and Nha Trang) in one conversation, create draft trips, and revise them in follow-up turns.
Without fixing this destination-lock assumption on the `chatbot` actor, `AssistantChatService` cannot bind `ChatbotCapabilities` for Chat tong.

## 2. Decision Drivers

- **Unpinned Multi-Destination UX in Chat Tong:** Travelers must be able to chat freely without picking a city upfront, and must be able to query or plan across any enabled destination in the same session.
- **Strict Bottom-Layer Isolation and Ownership:** Every downstream RAG query, POI lookup, weather or routing call, planning run, and trace event must still execute under a validated single `destination_id` and a JWT-derived `user_id`.
- **Zero Regressions on Pinned Actors:** `planner`, `trip_companion` (D-27), and the three reviewers (`local_reviewer`, `budget_reviewer`, `safety_reviewer`) must remain strictly server-pinned, with `destination_id` never exposed in their tool schemas.
- **Minimalism and Truthfulness:** Itinerary adjustments in Chat tong should resolve the target `trip_id` from conversation context or history and verify ownership through `TripService`, without redundant state machines, extra DB columns, or extra trip-listing tools.

## 3. Considered Options

1. **Unpinned `chatbot` Mode with Server-Validated Per-Call Scoping (Chosen):**
   - Allow `context.destination_id is None` exclusively for `actor="chatbot"`.
   - When `context.destination_id is None`, `chatbot` tools expose an optional or required `destination_id`, validated strictly against enabled IDs in `DestinationRegistry`.
   - `adjust_itinerary` instead requires a `trip_id` that is strictly owner-verified through `TripService.get_trip(context.user_id, trip_id)`.
   - Each call constructs a strictly scoped per-call `AuthenticatedRunContext(destination_id=validated_dest, trip_id=scoped_trip_id)` before invoking any skill, `NarrationGraph`, `TripPlanningService`, or trace event.
   - `user_id`, `actor`, and `approval_id` stay excluded from all tool schemas.
   - Pinned `chatbot` mode and all other actors stay strictly locked to the server-provided `context.destination_id`.
   - *Good:* Enables seamless multi-destination Chat tong conversations and follow-up trip adjustments while preserving single-destination and single-owner isolation in every bottom-layer workflow.
   - *Bad:* Introduces a narrow, explicitly audited exception to the "no `destination_id` in tool schemas" rule, scoped strictly to `actor="chatbot"` when `context.destination_id is None`.
2. **Pin `assistant_chat` Sessions to One Destination via a UI Picker (Rejected):**
   - *Good:* Requires zero changes to `AgentToolRegistry` or bottom-layer tool input schemas.
   - *Rejected because:* It breaks the product requirement that Chat tong is a general, unpinned AI travel assistant capable of discussing and planning across multiple destinations in a single conversation.
3. **Allow Downstream Tools and RAG to Run with `destination_id=None` (Rejected):**
   - *Good:* Avoids per-call destination resolution.
   - *Rejected because:* It violates core RAG, catalog, weather, and trace isolation guarantees in `AGENTS.md`, and risks cross-destination data mixing and unverified tool outputs.

## 4. Decision Outcome

Chosen option: **"Unpinned `chatbot` Mode with Server-Validated Per-Call Scoping"**.
This removes the artificial destination lock on Chat tong while keeping every bottom-layer workflow, RAG filter, planning review, and trace record strictly scoped to one validated destination and the authenticated JWT owner.

### Consequences

- **Good:** `AssistantChatGraph` binds all 3 skills and 8 tools cleanly in unpinned `assistant_chat` sessions, populates `citations_json` and `created_plans` (`PlanBoardCardDTO`) on `AssistantChatTurnResponse`, and preserves all pinned actor contracts unchanged.
- **Bad:** Requires updating `AgentToolRegistry`, the 3 chatbot workflow tools, `SkillRunner`, `apps/backend/AGENTS.md`, and the unpinned-rejection test to reflect the approved unpinned `chatbot` exception.
- **Neutral:** The unpinned context remains absent from the database schema and session table; per-call destination resolution happens in memory and is recorded only on scoped trace events.

## 5. Architectural Invariants (Verifiable Constraints)

- **Server-Only Identity and Ownership:** `user_id`, `actor`, and `approval_id` MUST NEVER appear in any `AgentToolRegistry` tool schema.
- **Owner-Verified Adjustment:** `adjust_itinerary` MUST verify trip ownership exclusively through `context.user_id` (the JWT `sub`) before loading or adjusting any itinerary.
- **Validated Per-Call Destination Scoping:** When `context.actor == "chatbot"` and `context.destination_id is None`, every tool call MUST validate `destination_id` through `DestinationRegistry.get(...)` (enabled destinations only) or derive it from the owner-verified trip, and MUST construct a scoped `AuthenticatedRunContext` with that single `destination_id`.
- **Cross-Destination Output Rejected:** A tool result whose `destination_id` differs from the per-call scope MUST be rejected as invalid data.
- **Strict Pinned Actors Preserved:** When `context.destination_id is not None` for `chatbot`, or for any non-chatbot actor (`planner`, `trip_companion`, `local_reviewer`, `budget_reviewer`, `safety_reviewer`), `AgentToolRegistry.for_context(context)` MUST reject `destination_id=None` and omit `destination_id` from the tool schemas.
- **Bounded Graph and Single Write per Turn:** `AssistantChatGraph` MUST stay bounded to at most `MAX_TOOL_ROUNDS = 4` tool rounds, enforce at most one write tool (`create_itinerary` or `adjust_itinerary`) per turn, and record model, tool, skill, and guardrail events through `TraceRecorder`.
