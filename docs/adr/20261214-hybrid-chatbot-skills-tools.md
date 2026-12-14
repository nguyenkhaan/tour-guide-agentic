# Hybrid Chatbot Bottom-Layer Skills, Tools, and Tool-Calling Model Provider

- **Status:** `Superseded` by [20261214-unpinned-chatbot-tools-and-assistant-integration.md](20261214-unpinned-chatbot-tools-and-assistant-integration.md)
- **Date:** `2026-12-14`
- **Related Spec / PR:** `.pipeline/hybrid-chatbot-skills-tools/spec.md`
- **Supersedes:** `NONE`

---

## 1. Context and Problem Statement

The project is adopting a two-layer hybrid chatbot architecture (`docs/superpowers/plans/2026-12-14-hybrid-llm-chatbot.md`): a top-layer LLM-first conversational assistant and a bottom-layer deterministic-guarded workflow layer.
Currently, `skills/` only contains `itinerary-planning` and `itinerary-adjustment` (with no declarative skill for location data Q&A / RAG), `PlannerAgent` and `NarrationGraph` are not exposed as callable `StructuredTool`s, `SkillRunner` only permits the `"planner"` actor, and `LangChainModelFactory` only exposes `.structured(schema)` without governed `.bind_tools(...)` support.
In addition, `workflows/planning/` hardcodes `"itinerary-planning"` even during replanning instead of loading `"itinerary-adjustment"`.
Step 2 must prepare, expose, and independently verify the bottom-layer skills, tools, and tool-calling model boundary so the top-layer chatbot can invoke itinerary planning, scoped adjustment, location Q&A / RAG, and read-only lookups reliably and safely.

## 2. Decision Drivers

- **Strict Identity & Destination Isolation (`AGENTS.md`, `apps/backend/AGENTS.md`):** `user_id`, `trip_id`, `destination_id`, `actor`, and `approval_id` must remain strictly server-injected via `AuthenticatedRunContext`, never exposed in agent-visible tool argument schemas.
- **Preserved Multi-Agent Quality & Persistence Parity:** Chatbot-triggered itinerary creation and adjustment must execute the full verified `PlannerAgent` + 3-reviewer `PlanningReviewAgent` pipeline and persist `draft` trips via `TripPlanningService`.
- **Zero Breaking Changes to Existing Actors & Test Fakes:** Existing `planner`, `trip_companion` (D-27), and reviewer toolsets, as well as existing structured-only `AgentModelProvider` fakes, must continue operating identically.
- **Truthfulness, Prompt Injection Defense & Traceability:** Every skill load, model call, tool invocation, and guardrail denial must be traced through `TraceRecorder` with `TOOL_PERMISSIONS` coverage and PII/secret redaction.

## 3. Considered Options

1. **Dedicated `chatbot` actor + Declarative `location-qa` skill + Wrapped Workflow Tools + Separate `ToolCallingModelProvider` Protocol (Chosen):**
   - Add `"location-qa"` to `skills/` and `SKILL_ALLOWLIST` plus a prompt-catalog renderer on `SkillRegistry`.
   - Add `"chatbot"` to `Actor`, `SKILL_ACTORS`, and `AgentToolRegistry` exposing 3 workflow tools (`create_itinerary`, `adjust_itinerary`, `query_location_knowledge`) and 5 read-only lookup tools (`search_poi`, `get_poi`, `get_opening_hours`, `get_weather_forecast`, `get_travel_time`), strictly session-pinned on `context.destination_id`.
   - Expose `LangChainModelFactory.bind_tools(...)` and `invoke_tool_calling_model(...)` behind a separate `@runtime_checkable` `ToolCallingModelProvider` protocol.
   - *Good:* Zero regressions on existing actors or structured-only test doubles, strict session-pinned destination isolation, full planning + 3-reviewer + persistence parity, and clean Step 3 integration.
   - *Bad:* Requires the session/UI layer to pin `destination_id` before invoking destination-scoped chatbot tools (already standard in `AgentSessionModel` / `AuthenticatedRunContext`).
2. **Expose optional `destination_id` in tool schemas when `context.destination_id` is unset (Rejected):**
   - *Good:* Allows a single unpinned session to query both Đà Lạt and Nha Trang without server-side session pinning.
   - *Rejected because:* Violates the non-negotiable `apps/backend/AGENTS.md` rule that agent-visible tool schemas never carry `destination_id`, creating unnecessary prompt-injection surface for cross-destination probing.
3. **Skip `PlanningReviewAgent` or DB persistence inside `create_itinerary` (Rejected):**
   - *Good:* Lower latency and stateless in-memory drafts.
   - *Rejected because:* Breaks parity with `TripPlanningService` (missing 3-reviewer safety/budget/local checks and persistent `trip_id` required for follow-up `adjust_itinerary` calls).
4. **Extend existing `trip_companion` actor permissions instead of adding `chatbot` (Rejected):**
   - *Good:* Avoids adding a new `Actor` literal.
   - *Rejected because:* Violates D-27 (on-trip companion must remain strictly read-only with no state writes or planning mutations).
5. **Add `bind_tools` directly to `AgentModelProvider` (Rejected):**
   - *Good:* Single model provider protocol.
   - *Rejected because:* Breaks mypy compatibility across existing unit test fakes that only implement `.structured(schema)`.

## 4. Decision Outcome

Chosen option: **"Dedicated `chatbot` actor + Declarative `location-qa` skill + Wrapped Workflow Tools + Separate `ToolCallingModelProvider` Protocol"**, because it satisfies every non-negotiable isolation rule, preserves all existing actor boundaries and test fakes, and delivers production-ready skills and tools for Step 3.

### Consequences

- **Good:** Top-layer chatbot prompts stay concise using `SkillRegistry.render_prompt_catalog()`; replanning accurately loads and traces `itinerary-adjustment`; all 8 chatbot tools share one governed `AgentToolRegistry.invoke_bound` + `TOOL_PERMISSIONS` + `TraceRecorder` pipeline.
- **Bad:** Adds 3 new workflow tool packages and requires updating `test_agentic_skills.py` and `scripts/run-ci.sh` to cover the expanded skill allowlist and new test modules.

## 5. Architectural Invariants (Verifiable Constraints)

> Concrete rules that code, tests, and reviews MUST enforce going forward.

- **Server-Only Ownership & Scoping:** None of `create_itinerary`, `adjust_itinerary`, `query_location_knowledge`, or any other `AgentToolRegistry` tool schema may declare `destination_id`, `user_id`, `trip_id`, `actor`, or `approval_id`; `AgentToolRegistry.for_context(context)` MUST reject `destination_id=None` with `ToolError("invalid_data", "tool_registry")`.
- **Least-Privilege `chatbot` Actor:** The `chatbot` actor MUST only receive the 8 allowlisted tools (`create_itinerary`, `adjust_itinerary`, `query_location_knowledge`, `search_poi`, `get_poi`, `get_opening_hours`, `get_weather_forecast`, `get_travel_time`) and MUST NEVER receive `memory_write`, `hold_booking`, `confirm_booking`, or `cancel_booking`; `trip_companion` and all 3 reviewer actors MUST retain their exact existing toolsets.
- **Declarative Skills Only:** Every directory in `skills/` MUST pass `SkillRegistry.check_all()` (only `SKILL.md` + `contract.json`, all 8 sections, zero executable content, allowlisted tools only); replanning in `PlannerAgent` MUST require and trace `itinerary-adjustment`.
- **Governed Tool-Calling Model Calls:** `LangChainModelFactory.bind_tools(...)` MUST disable SDK retries (`max_retries=0`), wrap execution with `with_transient_retry` and hard attempt timeouts, and omit `tool_choice` when `None`; callers MUST trace attempts through `invoke_tool_calling_model(...)`.
- **Complete Trace Coverage:** Every tool in `AgentToolRegistry` MUST be registered in `TOOL_PERMISSIONS` and emit safe non-PII summaries via `_tool_summary`.
