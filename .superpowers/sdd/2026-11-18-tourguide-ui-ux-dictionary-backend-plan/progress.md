# SDD ledger — plan: docs/superpowers/plans/2026-11-18-tourguide-ui-ux-dictionary-backend-plan.md

## Pre-flight

- Branch: `fix/enhance-ui-ux`; current unrelated change: `docs/product/ownership.md` (preserve, do not stage).
- Plan/spec files are untracked but explicitly in scope; preserve their existing content and apply targeted changes only.
- Interface: Task 1 → Tasks 2–10 — scope/decision documents must authorize the backend Guide API, trip-scoped assistant relation, and five-tab navigation before implementation.
- Interface: Task 2 → Task 4 → Task 6 — Guide DTOs/routes are exported through OpenAPI and consumed by typed mobile Guide screens.
- Interface: Task 3 → Task 4 → Task 8 — trip-scoped session/message DTOs and routes are generated, wrapped, and consumed by Plan-stack Trip Assistant.
- Interface: Task 4 → Tasks 6–8 — mobile wrappers and generated types are the contract consumed by UI slices.
- Interface: Task 5 → Tasks 6–9 — semantic tokens and shared status/image primitives are the visual foundation for mobile screens.
- Interface: Tasks 6–8 → Task 9/10 — real surfaces and tests are mapped into the 27-item coverage registry and final verification.
- Ruling: Existing untracked design spec is an intentional user-owned input; amend it in Task 1 rather than replacing it or creating an isolated copy, because the latest user request explicitly changes its scope.
- Ruling: The installed executing-plans scripts provide `task-brief` but not the documented `task-start`/`task-done`; use `task-brief`, manual task status updates, and equivalent final test commands while preserving the same evidence requirements.
- Ruling: `docs/design/application-api-matrix.md` is a source-of-truth contract document omitted from the original Task 1 file list; add the Guide and Trip Assistant rows before backend implementation so the API inventory cannot contradict D-25.

### Pre-flight scan

| Scope | Finding | Ruling |
|---|---|---|
| Task 1 → Task 2 | Documents must authorize Guide routes before backend files are added. | Keep Task 1 first. |
| Task 1 → Task 3 | Database docs must describe `agent_sessions.trip_id` before the migration. | Keep Task 1 first. |
| Task 2 → Task 4 → Task 6 | Guide DTOs are the OpenAPI/mobile/UI contract chain. | No conflict; regenerate only after Task 2. |
| Task 3 → Task 4 → Task 8 | Trip assistant route and DTO names flow backend → wrapper → screen. | No conflict; preserve exact names. |
| Task 4 → Task 7 | Existing trip status surfaces consume wrappers added in Task 4. | No conflict; Task 7 waits for Task 4. |
| Task 5 → Tasks 6–9 | Token and shared primitives are common UI dependencies. | No conflict; keep visual foundation before screens. |
| Task 7 ↔ Task 8 | Both touch itinerary screens. | Task 7 owns status/polish; Task 8 owns only assistant entry/route, with no competing handler logic. |
| Task 6 ↔ Task 9 | Guide real surfaces are referenced by coverage mapping. | No conflict; Task 9 records evidence after Task 6. |
| Every task | Tests and implementation files match their stated interfaces; broad `git add apps/mobile/src/features` commands may stage unrelated feature edits. | Preserve unrelated work and stage only the task's changed files during execution. |

## Task status

- Task 1: complete (commit 7a4496d; verification: scope `rg` + `git diff --check` passed)
- Task 2: complete (commit be86ee7; tests: `uv run --locked python -m unittest tests.test_guide_service tests.test_guide_router -v` → 10 passed; format/lint passed)
- Task 3: complete (focused tests: `tests.test_trip_assistant`, `tests.test_conversation_api`, `tests.test_models`, `tests.test_poi_images_migration` → 32 passed; format/lint passed; OpenAPI route smoke check passed)
- Task 4: complete (OpenAPI regenerated; wrapper tests 28 passed; `bun run api:check-generated`, `bun run typecheck`, and `bun run lint` passed)
- Task 5: complete (semantic tokens and shared primitives added; focused Jest 4 passed; lint/typecheck passed; native source has no hard-coded hex outside token/vendor/map asset files)
- Task 6: complete (commit d925980; central five-tab navigation, Guide list/detail for Đà Lạt + Nha Trang, language/search/filter/gallery/narration states; focused Jest 12 passed; lint/typecheck passed)
- Task 7: complete (commit 08766b2; Home/itinerary/status/conversation UX, completed-slot API wiring; focused Jest 91 passed across Task 7 suites; lint/typecheck/secret scan passed)
- Task 8: complete (commit 1995e72; plan-stack TripAssistant, session reuse/new session, trip context, itinerary entry points; focused Jest 62 passed; lint/typecheck passed)
- Task 9: complete (registry for all 27 items, truthful API/Demo/hidden classification, Profile catalog, coverage/documentation tests; focused Jest 5 passed; lint/typecheck passed)
- Task 10: complete with caveat (backend format/lint/mypy + focused 60 tests passed; mobile lint/typecheck/API drift + Jest 321 tests + integration 5 tests passed; secret scan passed; native visual smoke evidence captured; responsive Home/itinerary fixes committed in 6006de7; full legacy `run-ci.sh` was manually interrupted after an observed `F`, and the later full unit discovery was stopped while an external/agentic integration path remained active; details are documented in `docs/quality/2026-11-18-tourguide-ui-ux-evidence.md`)
