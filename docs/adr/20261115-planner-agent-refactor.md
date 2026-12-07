# AI Planner Refactor with User Memory, Rich 2026.11.14 Dataset, and Agentic Plan Adjustment Contracts

- **Status:** `Accepted`
- **Date:** `2026-11-15`
- **Related Spec:** `.pipeline/ps2-1-4-planner-agent-refactor/spec.md` (PR / Feature: `ps2-1-4-planner-agent-refactor`)
- **Supersedes:** `NONE`

---

## 1. Context and Problem Statement
Following the `2026.11.14` destination dataset update (`pois.yaml`, `travel_matrix.json`, and bilingual RAG corpus), the backend planner (PS2.1.4 / UC-02) needs to fully leverage structured user context (group composition, child heights, preferences, active long-term memories) and rich POI metadata (group ticket pricing rules, visit duration ranges, operating notes, last entry times, and corpus knowledge).
Additionally, users need complete manual slot editing (`add_slot`, `remove_slot`, `completed-slots` locking) alongside declarative skills and tools (`itinerary-adjustment`, `get_user_preferences`, `get_trip_context`, `validate_itinerary_candidate`) so an integrated Chat AI Agent can safely inspect and adjust saved plans in the user's plan repository without bypassing deterministic validation or optimistic concurrency control (OCC).

## 2. Decision Drivers
- **Data Truthfulness & D-23/D-24 Compliance:** All POI prices, opening hours, durations, and travel legs must come from verified dataset rules (`quote_ticket_price` and `DestinationRegistry`), never invented by the model.
- **User Context & Memory Personalization:** The planner and future chat agent must read both current `TripProfile` constraints and active, consented `memory_items` / `user_profiles` defaults scoped to the authenticated user and destination.
- **Safe Agentic Plan Adjustment:** Both manual UI edits and Chat AI Agent adjustments must preserve `completed_slot_ids`, enforce destination isolation, run `ItineraryValidator`, and require explicit user confirmation (`draft` -> `confirmed`) for AI-generated replans.
- **Strict Trust Boundaries:** Agent-visible tool schemas must never expose `user_id`, `destination_id`, raw PII, or direct database write capabilities.

## 3. Considered Options
1. **Option A - Read-Only Context/Validation Tools + Declarative `itinerary-adjustment` Skill + Deterministic OCC Mutation Endpoints (Chosen):** Expose sanitized read/validation tools (`get_user_preferences`, `get_trip_context`, `validate_itinerary_candidate`, `retrieve_knowledge`) in `AgentToolRegistry`, add the declarative `skills/itinerary-adjustment` skill, extend `PATCH /api/trips/{trip_id}/itinerary` with `add_slot`/`remove_slot`, add `POST /api/trips/{trip_id}/completed-slots`, and enhance `POST /api/trips/{trip_id}/itinerary/replan` with scoped constraints (`target_days`, `must_include_poi_ids`, `must_exclude_poi_ids`).
   - *Good:* Preserves the non-negotiable rule that LangGraph/tools remain read-only while state mutations go through deterministic OCC + `ItineraryValidator` in `TripService` / `TripPlanningService`.
   - *Bad:* Requires regenerating OpenAPI types after extending DTO unions.
2. **Option B - Direct Database Write Tools Inside `AgentToolRegistry` (Rejected):** Give the LLM direct `update_itinerary_db` or `mutate_slot_db` write tools inside the tool registry.
   - *Good:* Fewer orchestration steps when a future chat agent edits a plan.
   - *Rejected because:* Violates `AGENTS.md` §5 and `apps/backend/AGENTS.md` §3 ("Only allowlisted read tools exist... Deterministic operations are ordinary FastAPI code, never delegated to a model").

## 4. Decision Outcome
Chosen option: **"Option A - Read-Only Context/Validation Tools + Declarative `itinerary-adjustment` Skill + Deterministic OCC Mutation Endpoints"**, because it satisfies all personalization, manual editing, and future Chat AI Agent adjustment requirements while strictly upholding repository security, OCC, and read-only tool invariants.

### Consequences
- **Good:** Planner produces higher-accuracy itineraries on round 1 using real duration ranges, group pricing quotes, and user memories; future Chat AI Agent can either invoke `itinerary-adjustment` (for multi-slot AI replanning) or prepare validated slot edits without risking state corruption.
- **Bad:** Adds three read-only tools and one declarative skill directory that must be maintained alongside OpenAPI contract generation.

## 5. Architectural Invariants (Verifiable Constraints)
> **For Coder, Tester & Reviewer:** Concrete rules that code and tests MUST enforce going forward.
- `get_user_preferences`, `get_trip_context`, and `validate_itinerary_candidate` MUST NOT accept `user_id` or `destination_id` in their agent-visible argument schemas; both values MUST be injected from `AuthenticatedRunContext`.
- `MemoryReader` MUST filter `memory_items` by `user_id`, active `expires_at > now()`, `scope == "global"` or `destination_id == context.destination_id`, and require `consent_at IS NOT NULL` when `sensitivity == "sensitive"`.
- `PATCH /api/trips/{trip_id}/itinerary` (`add_slot`, `remove_slot`, `replace_poi`, `reschedule`, `note`) and `POST /api/trips/{trip_id}/itinerary/replan` MUST reject modifications to any slot in `completed_slot_ids` with `409 Conflict` and preserve untouched days when `target_days` is specified.
- Every AI-generated or replanned itinerary MUST be stored with `itinerary_confirmation = "draft"` and require `POST /api/trips/{trip_id}/itinerary/confirm` to transition to `"confirmed"`.
