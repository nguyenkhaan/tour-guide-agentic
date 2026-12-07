# Full Travel Matrix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Make `build_travel_matrix.py` generate routes for every current POI in a destination instead of the legacy seed subset.

**Architecture:** `DestinationRegistry` remains the source of truth. A small helper reads validated POI IDs, and the existing builder generates walking/driving permutations while retaining atomic writes and old-route fallback.

**Tech Stack:** Python 3.12, `uv`, Pydantic registry validation, unittest.

**Spec:** `docs/superpowers/specs/2026-11-14-full-travel-matrix-design.md`

## Global Constraints

- Do not invent route measurements; only successful OpenRouteService responses enter the matrix.
- Keep destination isolation and the existing matrix schema.
- Do not call live providers in unit tests.

## Review Focus

- Current catalog contains 30 POIs per enabled destination: test the exact count.
- A small fixture still produces both directions and both modes: retain the refresh test with a two-POI helper override.
- Total provider failure preserves the existing file: retain the existing atomic-write assertion.

### Task 1: Use the current POI catalog

**Files:**
- Modify: `apps/backend/scripts/build_travel_matrix.py`
- Test: `apps/backend/tests/test_tool_gateway_p2.py`

**Interfaces:**
- Produces `_matrix_poi_ids(destinations: DestinationRegistry, destination_id: str) -> tuple[str, ...]`.
- `build_matrix()` consumes that helper and no longer reads `ps1.2.5-seed.yaml`.

**Acceptance Criteria:**
- The helper returns 30 IDs for both enabled destinations.
- The existing two-POI refresh test remains fast and verifies atomic failure behavior.

- [x] Write the failing catalog-count test.
- [x] Run the focused test and observe failure under the seed-based implementation.
- [x] Implement the helper and replace the seed lookup.
- [x] Update the refresh test to override the helper with its two-POI fixture.
- [x] Run focused matrix tests and format/lint checks.

> Verification note: the current working tree's Nha Trang catalog is not
> loadable because `nha-trang:poi:020` has scalar `ticket_prices: 800000`
> instead of the declared ticket-price-rule list. The builder correctly fails
> closed until that data entry is repaired.
