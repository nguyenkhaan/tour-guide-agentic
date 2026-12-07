# Structured Lodging Lifecycle and Deterministic Validation in UC-02 Planner

- **Status:** `Accepted`
- **Date:** `2026-11-20`
- **Related Spec:** `.pipeline/planner-lodging-refinement/spec.md` (PR / Feature: `planner-lodging-refinement`)
- **Supersedes:** `NONE`

---

## 1. Context and Problem Statement
On branch `dev` (commit `8a2f286`), the UC-02 planner fetches `accommodation` POI candidates and instructs the LLM via system prompt to anchor multi-day schedules around one primary accommodation (check-in/luggage drop-off, daily return, and final-day check-out).
However, neither the trip profile nor itinerary slots carry structured lodging metadata or slot roles, `ItineraryValidator` does not check lodging presence, ordering, or cross-day hotel consistency, and `TripPlanningService` does not lock the chosen accommodation during replanning.
As a result, itineraries without lodging or with conflicting hotels across days pass deterministic validation as `valid`/`warning`, and replanning can silently drop or swap the user's hotel.

## 2. Decision Drivers
- **Deterministic Enforcement (AGENTS.md §5, D-19):** Lodging presence, arrival ordering, daily departure/return, checkout semantics, and cross-day hotel consistency must be checked by deterministic Python code in `ItineraryValidator`, never delegated solely to LLM prompts or read-only reviewers.
- **Data Truthfulness & Anti-Hallucination (AGENTS.md §5):** Current catalog `accommodation` POIs have unverified `check_in_time`, `check_out_time`, `reception_hours`, and luggage-storage policies; the system must surface explicit `warning` violations rather than fabricating hours or promising luggage storage.
- **Zero Database Schema Migration:** Existing `trip_states.state_json` rows must remain 100% backward-compatible with optional default fields on `TripProfile` and `SlotDTO`.
- **Trust Boundary & Privacy:** Replan free-text notes remain untrusted data; structured lodging selections travel via typed DTO fields, while free-text lodging cues map only through allowlisted intent labels in `privacy.py`.

## 3. Considered Options
1. **Option A - Structured `LodgingPreference` + `SlotRole` + Deterministic `ItineraryValidator` Rules + Replan Locking (Chosen):** Add optional `LodgingPreference` (`mode`, `accommodation_poi_id`, `drop_off_or_checkin_before_sightseeing`) to `TripProfile`/`TripProfileInput`, optional `SlotRole` to `PlannerDraftStop`/`SlotDTO`/`PatchItineraryRequest`/`CandidateStopInput`, structured lodging fields to `ReplanItineraryRequest`, deterministic lodging checks in `ItineraryValidator`, accommodation locking in `TripPlanningService._prepare_replan_context`, and allowlisted lodging intents in `privacy.py`.
   - *Good:* Enforces one consistent rule set across creation, replanning, manual `PATCH`, confirmation, and `validate_itinerary_candidate`; preserves `enrich_slots` routing so departure/return legs use verified travel times; requires zero DB migrations.
   - *Bad:* Requires regenerating OpenAPI schema and updating mobile contracts, `TimelineSlotCard`, `violationCopy`, and `ItineraryEditScreen`.
2. **Option B - Prompt-Only Tuning + Reviewer Agent Enforcement (Rejected):** Strengthen `SYSTEM_PROMPT` and ask `local_expert` reviewer to flag missing or inconsistent hotels.
   - *Good:* Zero DTO or OpenAPI changes.
   - *Rejected because:* Violates `AGENTS.md` §5 and `apps/backend/AGENTS.md` §3 (reviewers cannot replace deterministic code validation, and manual `PATCH` edits never invoke reviewers).
3. **Option C - Implicit Server-Side Hotel Auto-Injection in `enrich_slots` (Rejected):** Let `enrich_slots` silently inject hotel departure/return slots whenever the model omits them.
   - *Good:* Guarantees hotel slots appear in round 1.
   - *Rejected because:* Breaks time-window and travel-time feasibility on tight schedules, hides model scheduling mistakes instead of repairing them via the bounded validator loop, and risks fabricating unrequested check-in/luggage times.

## 4. Decision Outcome
Chosen option: **"Option A - Structured `LodgingPreference` + `SlotRole` + Deterministic `ItineraryValidator` Rules + Replan Locking"**, because it turns lodging requirements into verifiable, destination-isolated deterministic invariants across every itinerary lifecycle entrypoint while preserving truthfulness and backward compatibility.

### Consequences
- **Good:** Eliminates silent lodging omissions and cross-day hotel mismatches (Handoff Cases A and B), preserves chosen accommodations during replanning and manual edits, surfaces truthful unverified warnings for hotel hours and luggage drop-off, and keeps routing legs to/from the hotel verified via `get_travel_time`.
- **Bad:** Adds lodging rule coverage to `ItineraryValidator` and requires multi-day test fixtures to either include valid lodging anchors or explicitly specify `LodgingPreference(mode="none")`.

## 5. Architectural Invariants (Verifiable Constraints)
> **For Coder, Tester & Reviewer:** Concrete rules that code and tests MUST enforce going forward.
- `LodgingPreference.accommodation_poi_id` and `ReplanItineraryRequest.accommodation_poi_id` MUST be validated server-side against `DestinationRegistry` to belong to `context.destination_id` and have `category == "accommodation"`; invalid or cross-destination IDs MUST fail with `422` before any model call.
- `ItineraryValidator` MUST enforce single-accommodation consistency, Day 1 arrival ordering, stay-day departure/return anchors, final-day check-out with no post-checkout return, and truthful `warning` rules (`lodging_hours_unverified`, `lodging_luggage_dropoff_unverified`) whenever catalog policies are unverified.
- `TripPlanningService._prepare_replan_context` MUST preserve the trip's locked/existing accommodation across replanned `target_days` unless explicitly overridden, and MUST reject with `409 Conflict` any override that conflicts with `completed_slot_ids` or untouched `preserved_days`.
- `sanitize_replan_instruction` MUST NOT forward raw user text, hotel names, or PII across the external model boundary; only server-controlled allowlisted intent labels may be emitted.
- `TripPlanningService.start_itinerary_run` MUST confirm lodging preference via `status="needs_clarification"` (persisting an `"accommodation"` `ClarificationQuestion` whose options are strictly verified catalog `accommodation` POIs plus `"auto"` / `"none"`, returning `trip_version`) for multi-day trips when `profile.lodging` is unset, while `apply_clarification_answers` deterministically resolves `"accommodation"` answers without invoking the intake LLM and without breaking UC-01 `route="plan"` invariants.
- `lodging_*` logistical slots MUST NOT inflate D-07 `total_activity_minutes` and MUST NOT fabricate `cost_vnd`, `check_in_time`, `check_out_time`, or travel durations when catalog or routing data is unavailable.
