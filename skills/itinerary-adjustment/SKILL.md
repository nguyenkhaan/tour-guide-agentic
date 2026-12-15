# itinerary-adjustment

Version: 1.0.0

## Description

Adjust an existing itinerary preview for targeted days while preserving locked completed slots and untouched days.
All state updates and version bumps remain owned by deterministic FastAPI services after validation succeeds.
Its machine-readable contract is `contract.json`.

## When to use

Edit a saved trip, change pacing or budget, or include/exclude a POI: inspect the server-selected trip before proposing targeted changes.
Do NOT use for a new trip, changed trip dates or duration, location Q&A, booking, or direct persistence.

## Input

A validated list of `target_days` plus server-owned `must_include_poi_ids`, `must_exclude_poi_ids`, and saved trip context.
Use only a server-provided `trip_id`; `target_days` must exist in the trip and an empty list alone is a no-op.
Keep inclusion/exclusion IDs disjoint and destination-matching; send `budget_total_vnd` only for an explicit budget change.
Preserve trip dates and `max_trip_days=5`; `lodging_mode="none"` means explicit opt-out, not missing information.
Ownership (`user_id`, `destination_id`, `trip_id`) is injected only by the server.
Input schema is in `contract.json`.

## Output

Return `destination_id`, `preserved_completed_slots`, and `status=requires_planner_validation`.
In Chat tong, stage the preview without writing the trip and commit only after the user clicks its approval card.
Output schema is in `contract.json`.

## Steps

1. Verify skill permission and read `get_trip_context` and `get_user_preferences`.
2. Identify locked completed slots (`completed_slot_ids`) and days outside `target_days` that must remain verbatim.
3. Gather candidate replacements with `search_poi` (including `accommodation` and `restaurant` candidates when needed for realistic daily anchoring and meals), `get_poi`, `check_restricted_area`, and `get_opening_hours`, excluding `must_exclude_poi_ids` and prioritizing `must_include_poi_ids`.
4. Keep accommodation consistency (check-in, daily return, and check-out logistics) across adjusted days without touching locked completed slots or untouched days.
5. Verify weather forecasts via `get_weather_forecast` and consecutive leg travel times via `get_travel_time`.
6. Call `validate_itinerary_candidate` to confirm `preserved_completed_slots=true` and zero scheduling conflicts before returning.
7. Emit trace events for every skill and tool call.

## Constraints

Completed slots and untouched days may never be moved, edited, or deleted during adjustment.
Preserve `slot_role` and the locked accommodation across adjusted days unless a structured catalog override is permitted by the server.
Keep required arrival, departure, overnight return and final check-out milestones, with no return after check-out.
Unknown lodging hours, luggage storage and routing remain explicitly unverified.
`must_include_poi_ids` and `must_exclude_poi_ids` must belong to the context destination and remain strictly disjoint.
Never include private saved user notes, user IDs, or exact GPS coordinates in model prompts.
Only read-only allowlisted tools in `contract.json` may be invoked.

## Examples

Adjusting `target_days=[2]` on a 2-day `da-lat` trip preserves day 1 and completed slot `d1-s1` verbatim while proposing valid replacements for day 2.
Dates and IDs in `contract.json` are illustrative only.

## Final check

All completed slots and untouched days are unchanged.
All candidate POIs belong to the authenticated destination.
Unverified travel times and ticket prices stay explicitly unverified.
Deterministic validation and reviewer checks gate any final itinerary save.
