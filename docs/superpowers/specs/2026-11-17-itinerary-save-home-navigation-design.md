# Design: Return to Home After Saving an Itinerary

## Intent

After a draft itinerary is successfully saved from `ItineraryResultScreen`, return the user to the first bottom-navigation tab, “Khám phá” (`ExploreTab`), instead of leaving them on the itinerary result screen.

## Goals

- Navigate only after `confirmItinerary` succeeds.
- Reuse the existing independent-tab navigation helper.
- Preserve the existing Plan tab stack for later use.
- Keep the current error behavior: failed saves remain on the itinerary screen and show the error.

## Non-goals and anti-goals

- No backend, API contract, or data-model changes.
- Do not reset all tab stacks or discard the in-progress plan state.
- Do not navigate when saving fails or conflicts.

## Constraints

- The mobile app uses `navigateFooterTab` for bottom-tab changes.
- The first tab is `ExploreTab`, represented by the `explore` footer tab.
- Existing unrelated working-tree changes must remain untouched.

## Approaches

1. Navigate to `PlansList` after save: rejected because it keeps the user in the Plan tab and does not meet the requested home destination.
2. Reset the whole navigator to the first screen: rejected because it can discard independent tab history and draft context.
3. Call `navigateFooterTab(navigation, "explore", "plan")` after a successful save: chosen because it uses the existing tab abstraction, changes only the active tab, and preserves the Plan stack.

## Implementation and verification

- Add the navigation call immediately after the successful save response and draft update.
- Add or update a focused component test proving success switches to the Explore tab and an API failure does not.
- Run the mobile test, lint, typecheck, and generated-contract drift check.
