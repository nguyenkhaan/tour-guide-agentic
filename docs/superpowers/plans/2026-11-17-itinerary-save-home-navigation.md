# Itinerary Save Home Navigation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Send the user to the first bottom-navigation tab, “Khám phá” (`ExploreTab`), after a draft itinerary is saved successfully.

**Architecture:** Keep the existing `ItineraryResultScreen` save flow and call the shared `navigateFooterTab` helper only after `confirmItinerary` resolves successfully. This changes only the active tab and preserves the independent Plan tab stack.

**Tech Stack:** Expo/React Native, TypeScript, React Navigation, Jest, React Native Testing Library, Bun.

**Spec:** `docs/superpowers/specs/2026-11-17-itinerary-save-home-navigation-design.md`

## Global Constraints

- Mobile uses Expo + React Native + TypeScript and Bun; do not add dependencies.
- Mobile navigation must continue to use the existing independent-tab structure.
- Failed or conflicting saves remain on the itinerary screen and show the existing error.
- Preserve unrelated working-tree changes, including `docs/product/ownership.md`.

## Review Focus

- Successful confirmation: the parent tab navigator receives a jump to `ExploreTab` after the draft is confirmed.
- Failed confirmation: no tab navigation is dispatched and the existing save error remains visible.
- Existing Plan tab state: the fix must not reset or replace the Plan stack.

### Task 1: Route to Explore after itinerary confirmation

**Files:**
- Modify: `apps/mobile/tests/ItineraryResultScreen.test.tsx`
- Modify: `apps/mobile/src/features/trip/ItineraryResultScreen.tsx:456-478`

**Interfaces:**
- Consumes: `navigateFooterTab(navigation, tab, activeTab)` from `src/navigation/footerNavigation.ts`.
- Produces: a successful save flow that dispatches the existing `ExploreTab` jump action after `confirmItinerary` and draft state update.

**Acceptance Criteria:**
- Pressing `confirm-itinerary-button` on a valid draft calls `confirmItinerary` and dispatches a tab action targeting `ExploreTab`.
- A rejected `confirmItinerary` call does not dispatch a tab action and keeps the existing error message visible.
- No API contract, backend, or navigation-stack reset changes are introduced.

- [ ] **Step 1: Add the failing success-path regression test**

  In `ItineraryResultScreen.test.tsx`, render a draft itinerary with a navigation mock whose `getParent()` returns a mock `dispatch`. Resolve `confirmItinerary` with a confirmed `TripResponse`, press `confirm-itinerary-button`, and assert that the dispatched action has type `JUMP_TO` and payload name `ExploreTab`.

- [ ] **Step 2: Add the failing error-path regression test**

  Reject `confirmItinerary` with `ApiClientError("unavailable", ...)`, press the same button, wait for the existing save error text, and assert that the parent `dispatch` was not called.

- [ ] **Step 3: Run the focused tests and verify they fail for the missing navigation**

  Run from `apps/mobile/`:

  ```bash
  bunx jest tests/ItineraryResultScreen.test.tsx --runInBand
  ```

  Expected before implementation: the success-path test fails because no `ExploreTab` jump is dispatched; the error-path test remains green.

- [ ] **Step 4: Implement the minimal success-path navigation**

  In `handleConfirmItinerary`, after `updateDraft(...)` completes in the successful `try` branch, call `navigateFooterTab(navigation, "explore", "plan")`. Add `navigation` to the callback dependency list. Do not add navigation to the `catch` or `finally` branches.

- [ ] **Step 5: Run the focused tests and verify they pass**

  ```bash
  bunx jest tests/ItineraryResultScreen.test.tsx --runInBand
  ```

  Expected: PASS, including both new navigation assertions and existing itinerary-result coverage.

- [ ] **Step 6: Run mobile verification**

  ```bash
  bun run lint
  bun run typecheck
  bun run api:check-generated
  bun run test
  ```

  Expected: all commands exit successfully; generated API files remain unchanged.
