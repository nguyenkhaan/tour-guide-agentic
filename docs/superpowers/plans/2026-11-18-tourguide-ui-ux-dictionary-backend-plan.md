# Tour Guide Agent UI/UX, Cẩm nang Tab, and Backend Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver a polished native Expo demo for Đà Lạt and Nha Trang with a central fifth-tab Cẩm nang, backend-served corpus content, and trip-scoped assistant sessions while preserving all existing itinerary and API behavior.

**Architecture:** Extend the existing FastAPI contract first, then regenerate the mobile OpenAPI client and consume it through handwritten wrappers. Add a read-only Guide module backed by the validated destination manifests, POI catalog, source inventory, and approved Markdown corpus; add a trip-scoped assistant extension to the existing conversation/session model and agent runtime. On mobile, keep the independent-tab navigation model, add `GuideTab` as the third tab in the five-tab order, share one POI detail component across Cẩm nang and itinerary, and keep unrelated unsupported capabilities visibly marked as Demo or `Chưa khả dụng`.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, SQLAlchemy async, PostgreSQL migrations, LangGraph/LangChain runtime, Expo, React Native, TypeScript, React Navigation, Jest, React Native Testing Library, Bun 1.3.14.

**Spec:** `docs/superpowers/specs/2026-11-17-tourguide-ui-ux-dictionary-design.md`, amended by the latest user decision to include backend implementation and a fifth central tab.

## Global Constraints

- The latest user decision overrides the current spec's mobile-only/no-fifth-tab clauses; the first implementation task must update the affected design and product documents so no contradictory scope remains.
- The authenticated bottom-tab order is exactly `Khám phá | Hội thoại | Cẩm nang | Kế hoạch | Hồ sơ`; Cẩm nang is the central third tab, not a nested Explore route.
- Cẩm nang remains behind the existing authentication boundary and initially loads both `da-lat` and `nha-trang`; no trip is required to browse it.
- Mobile calls FastAPI only through `apps/mobile/src/api/client/` wrappers and generated types; it never reads YAML/Markdown, calls a model, or accesses the database directly.
- Every new backend route uses the `/api` prefix and the error envelope `{path, timestamp, detail}`; `user_id` comes only from the validated JWT `sub`.
- Every trip, session, guide, RAG, and cache operation validates `destination_id`; every user-owned read/write applies the owner filter.
- Guide content may expose only approved, validated corpus metadata and source URLs; never expose filesystem paths, unreviewed documents, raw provider payloads, secrets, exact private coordinates, or invented facts.
- Existing itinerary, authentication, trip CRUD, narration, review, alert, summary, and completed-slot behavior must remain backward compatible unless a task explicitly adds a compatible field or route.
- Reuse the existing `DestinationRegistry`, `rag_corpus`, `get_trip_context`, narration/tool registry, error mapping, and independent-tab infrastructure before creating new abstractions.
- Do not add a dependency unless the existing Expo/backend lockfiles already support it and the repository decision documents approve it.
- Keep the indigo visual system and current font family; introduce semantic tokens for all mobile colors, including `warningText: #B45309`, `warningSurface: #FFF7E6`, and `accent: #B22459` only for the single hero gradient.
- Use compact status copy: informational states say `Chưa khả dụng`; decision-relevant states use `Icon + Chưa xác minh — consequence`; do not duplicate a status in a neighboring badge.
- Verified images require attribution/license/source data; missing images use a text/category fallback and never shift layout or invent an image.
- The UI is Vietnamese-first; only Cẩm nang/narration content switches between `vi` and `en`; light mode is the only supported mode in this slice.
- Maintain a minimum 12 px text size except 11 px tab labels, 48 px touch targets, keyboard-safe composers, and support for 130% font scaling.
- Backend changes require DTO, route/service, tests, migration when applicable, OpenAPI export, generated mobile types, wrapper integration, and contract-drift verification.
- API/provider failures remain failures in the UI; they must not silently fall back to mock data. Demo fixtures are explicit, typed, and marked.

## Review Focus

- Cross-user, cross-trip, and cross-destination access: a session or guide entry must never be readable or writable through another owner/destination; pin this in Guide and Trip Assistant route tests.
- Malformed or unapproved corpus documents, missing language variants, and path-like `doc_id` values: return a typed 404/503 or omit the invalid entry without leaking filesystem details; pin this in GuideService tests.
- Model/provider timeout or unavailable responses during assistant/narration: preserve the user message where the contract allows it, return a typed unavailable result, and never render a fabricated assistant answer; pin this in assistant service and mobile state tests.
- Five-tab navigation and independent stacks: selecting Cẩm nang must not reset Plan or Sessions, and pressing Back from Trip Assistant must return to the same itinerary; pin this in navigation and screen tests.
- Missing/unverified image, long corpus content, 130% font scale, and 360/390/430 px widths: content must remain readable, attributed, and layout-stable; pin this in Guide/shared-component tests and visual verification.

---

### Task 1: Align the scope documents with the backend and fifth-tab decision

**Files:**
- Modify: `docs/superpowers/specs/2026-11-17-tourguide-ui-ux-dictionary-design.md`
- Modify: `docs/product/decisions.md` (add the next available D-xx decision rather than inventing a duplicate number)
- Modify: `docs/product/spec.md`
- Modify: `docs/design/interface.md`
- Modify: `docs/design/application-api-matrix.md`
- Modify: `docs/design/database.md`
- Modify: `docs/plans/chuc_nang_con_thieu_14-11-2026.md`

**Interfaces:**
- Consumes: the current edited design and the latest user decision.
- Produces: one consistent source of truth for the five-tab navigation, Guide API, trip-scoped assistant relation, corpus exposure rules, and remaining deferred/demo surfaces.

**Acceptance Criteria:**
- The documents state the exact tab order `Khám phá | Hội thoại | Cẩm nang | Kế hoạch | Hồ sơ`.
- The design no longer says backend work and a fifth tab are out of scope.
- The plan for missing functions maps all 27 items to an existing API, a new planned API, Demo, or hidden state without marking unimplemented work complete.
- Database documentation describes nullable `agent_sessions.trip_id` for legacy sessions, the owner-safe trip relation, and the new indexes/constraints required by Task 3.

- [ ] **Step 1: Write a scope-conflict checklist**

  Search the six documents for the old phrases `mobile only`, `no fifth tab`, `Cẩm nang in Explore`, `agent_sessions.trip_id migration`, and `backend deferred`, then record every occurrence that must be revised or explicitly retained as a deferred unrelated capability.

- [ ] **Step 2: Update the decision and product documents**

  Keep D-25 aligned with the central GuideTab and backend contract/corpus ownership. This phase adds reviewed guide content and trip-scoped assistant context; incident/resume, memory/consent, and trace viewer remain deferred. Mock booking APIs already exist under PS2.3.5; mobile booking integration belongs to PS2.3.6–PS2.3.7. Real OTA booking and payments remain prohibited.

- [ ] **Step 3: Update interface and database documentation**

  Replace the four-tab order with the five-tab order, document the Plan-stack Trip Assistant entry, and document the Guide API's owner-independent destination reads. Add the `agent_sessions.trip_id` relation and its isolation invariants to the database design.

- [ ] **Step 4: Update the 27-item coverage plan**

  Mark guide browsing/details/sources/narration and trip assistant as real API-backed surfaces, map existing review/alert/summary/completed-slot routes to their UI surfaces, and retain Demo/hidden labels for capabilities with no approved backend contract.

- [ ] **Step 5: Verify there are no contradictory scope statements**

  Run:

  ```bash
  rg -n "mobile only|no fifth|fifth tab|Cẩm nang.*Explore|trip_id|Deferred backend|backend.*out of scope" docs/superpowers/specs/2026-11-17-tourguide-ui-ux-dictionary-design.md docs/product docs/design docs/plans/chuc_nang_con_thieu_14-11-2026.md
  ```

  Expected: each remaining occurrence is intentional and agrees with the new decision.

- [ ] **Step 6: Commit the documentation contract**

  ```bash
  git add docs/superpowers/specs/2026-11-17-tourguide-ui-ux-dictionary-design.md docs/product/decisions.md docs/product/spec.md docs/design/interface.md docs/design/database.md docs/plans/chuc_nang_con_thieu_14-11-2026.md
  git commit -m "docs: approve guide backend and five-tab scope"
  ```

### Task 2: Add the read-only Guide backend vertical slice

**Files:**
- Create: `apps/backend/src/modules/guide/guide_dto.py`
- Create: `apps/backend/src/modules/guide/guide_service.py`
- Create: `apps/backend/src/modules/guide/guide_router.py`
- Create: `apps/backend/src/modules/guide/guide_dependency.py`
- Modify: `apps/backend/src/services/rag_corpus.py`
- Modify: `apps/backend/src/app.py`
- Test: `apps/backend/tests/test_guide_service.py`
- Test: `apps/backend/tests/test_guide_router.py`

**Interfaces:**
- Consumes: `DestinationRegistry`, `load_corpus`, `split_document`, `DestinationPoiSummary`, approved source inventory, and `ErrorEnvelope`.
- Produces: `GET /api/destinations/{destination_id}/guide` and `GET /api/destinations/{destination_id}/guide/{doc_id}`.
- Produces DTOs named `GuideEntrySummary`, `GuideSection`, `GuideEntryDetail`, `GuideListResponse`, and `GuideLanguage` (`vi | en`).

**Acceptance Criteria:**
- `GET /api/destinations/{destination_id}/guide` supports `language`, optional diacritic-insensitive `query`, optional `category`, optional `kind=poi|topic`, bounded `limit`, and a stable cursor or bounded page mechanism.
- The list response includes `doc_id`, `destination_id`, `kind`, optional `poi_id`, title, short excerpt, available languages, category/tags, verified primary-image metadata when present, and source attribution metadata.
- `GET .../guide/{doc_id}` returns structured sections, source URL/license/attribution, related POI facts, and verified gallery metadata without returning the Markdown front matter or filesystem path.
- Only documents accepted by the existing corpus validation rules are returned. A malformed/unapproved document is skipped and counted as unavailable in service diagnostics, not leaked to callers.
- Unknown destination/entry, invalid language/filter, and catalog failure map to the repository's 404/422/503 error envelope.
- The service supports POI entries and reviewed non-POI topic entries; mobile can default to POIs while keeping topics discoverable through the API.

- [ ] **Step 1: Write failing DTO and service tests**

  Add tests named `test_list_returns_only_approved_entries`, `test_detail_returns_sections_sources_and_verified_image`, `test_filters_are_destination_scoped_and_diacritic_insensitive`, `test_invalid_document_is_not_exposed`, `test_unknown_entry_returns_not_found`, and `test_missing_language_is_reported_without_fabricating_translation`.

- [ ] **Step 2: Run the focused backend tests and verify failure**

  ```bash
  cd apps/backend
  uv run --locked python -m unittest tests.test_guide_service tests.test_guide_router -v
  ```

  Expected: FAIL because the Guide DTOs, service, and routes do not exist.

- [ ] **Step 3: Implement the validated corpus adapter**

  Add a small public adapter in `rag_corpus.py` that converts approved `Document` objects into stable guide entries and sections. Use `doc_id` as the stable entry identifier, strip front matter, omit reference sections already excluded by `split_document`, and join POI facts/images only after validating the POI belongs to the requested destination.

- [ ] **Step 4: Implement `GuideService` with exact signatures**

  Implement:

  ```python
  async def list_entries(
      self,
      destination_id: str,
      *,
      language: Literal["vi", "en"],
      query: str | None,
      category: str | None,
      kind: Literal["poi", "topic"] | None,
      limit: int,
      cursor: str | None,
  ) -> GuideListResponse

  async def get_entry(
      self,
      destination_id: str,
      doc_id: str,
      *,
      language: Literal["vi", "en"],
  ) -> GuideEntryDetail
  ```

  Normalize Vietnamese diacritics for matching, preserve canonical display text, and never use a missing language document as a silently translated fallback.

- [ ] **Step 5: Implement the two authenticated read routes**

  Register the Guide router under `/api`, use the existing destination registry dependency, bound all query parameters, and map service failures to `ErrorEnvelope` responses. Destination catalog reads need no owner filter, but must always validate `destination_id`.

- [ ] **Step 6: Run focused tests and verify the contract**

  ```bash
  cd apps/backend
  uv run --locked python -m unittest tests.test_guide_service tests.test_guide_router -v
  uv run --locked ruff format --check src/modules/guide src/services/rag_corpus.py tests/test_guide_service.py tests/test_guide_router.py
  uv run --locked ruff check src/modules/guide src/services/rag_corpus.py tests/test_guide_service.py tests/test_guide_router.py
  ```

  Expected: all Guide tests pass and the module follows backend formatting/lint rules.

- [ ] **Step 7: Commit the Guide vertical slice**

  ```bash
  git add apps/backend/src/modules/guide apps/backend/src/services/rag_corpus.py apps/backend/src/app.py apps/backend/tests/test_guide_service.py apps/backend/tests/test_guide_router.py
  git commit -m "feat: expose reviewed destination guide content"
  ```

### Task 3: Make the assistant genuinely trip-scoped on the backend

**Files:**
- Create: `apps/backend/src/agentic/workflows/trip_assistant/__init__.py`
- Create: `apps/backend/src/agentic/workflows/trip_assistant/contract.py`
- Create: `apps/backend/src/agentic/workflows/trip_assistant/graph.py`
- Create: `apps/backend/src/agentic/workflows/trip_assistant/nodes.py`
- Modify: `apps/backend/src/models/agent_sessions.py`
- Modify: `apps/backend/src/models/messages.py` only if the new response metadata requires a compatible column
- Modify: `apps/backend/src/api/dtos/agent_session.py`
- Modify: `apps/backend/src/api/dtos/message.py`
- Modify: `apps/backend/src/modules/conversation/conversation_service.py`
- Modify: `apps/backend/src/modules/conversation/conversation_router.py`
- Modify: `apps/backend/src/modules/conversation/conversation_dependency.py`
- Create: `apps/backend/migrations/<next>_trip_scoped_agent_sessions.sql`
- Create: `apps/backend/migrations/<next>_trip_scoped_agent_sessions.down.sql`
- Test: `apps/backend/tests/test_trip_assistant.py`
- Test: `apps/backend/tests/integration/test_trip_assistant_isolation.py`

**Interfaces:**
- Consumes: existing `AgentSessionModel`, `MessageModel`, `TripService`, `get_trip_context`, `AuthenticatedRunContext`, `AgentToolRegistry`, and model/runtime error mapping.
- Produces: `agent_sessions.trip_id: UUID | None` for backward-compatible legacy sessions and these routes:
  - `POST /api/trips/{trip_id}/assistant/sessions`
  - `GET /api/trips/{trip_id}/assistant/sessions`
  - `GET /api/trips/{trip_id}/assistant/sessions/{agent_session_id}/messages`
  - `POST /api/trips/{trip_id}/assistant/sessions/{agent_session_id}/messages`
- Produces `TripAssistantMessageResponse` with `user_message`, nullable `assistant_message`, `status: completed | insufficient_evidence | provider_unavailable`, `citations`, `retryable`, and optional progress.

**Acceptance Criteria:**
- Creating a trip assistant session validates that the authenticated user owns the trip and that the session destination matches the trip destination.
- A session can be reused across app restarts because `trip_id` is persisted; creating a new session keeps the same trip context.
- The assistant receives server-derived trip profile, itinerary, completed slots, alerts, and destination context; the client cannot inject `user_id`, owner, destination, or trip state into the model context.
- The workflow is bounded and read-only: it may answer using existing trip/destination tools but cannot mutate itinerary, booking, memory, or alerts.
- A successful response persists user and assistant messages with citations. Provider unavailable/timeout returns the typed unavailable response, preserves prior messages, and never creates a fabricated assistant message.
- Existing destination-only sessions and generic conversation endpoints continue to work.
- Migration down removes only the new relation/indexes and does not delete legacy session data.

- [ ] **Step 1: Write failing DTO, ownership, and workflow tests**

  Add `test_trip_session_rejects_foreign_owner`, `test_trip_session_rejects_destination_mismatch`, `test_new_session_preserves_trip_context`, `test_success_persists_user_and_assistant_messages`, `test_provider_unavailable_returns_retryable_without_fake_answer`, and `test_legacy_destination_session_remains_compatible`.

- [ ] **Step 2: Run focused tests to verify failure**

  ```bash
  cd apps/backend
  uv run --locked python -m unittest tests.test_trip_assistant -v
  ```

  Expected: FAIL because the trip relation, assistant contract, and routes are not implemented.

- [ ] **Step 3: Add the owner-safe database relation**

  Add nullable `trip_id` to `agent_sessions`, a composite owner-safe foreign key to the trips table, an index on `(user_id, trip_id, updated_at DESC)`, and any required check that prevents a session's destination from disagreeing with its trip. Keep the existing destination-only session path valid.

- [ ] **Step 4: Implement the bounded trip assistant contract and graph**

  Define `TripAssistantInput` and `TripAssistantOutput` in `contract.py`, create the graph in `graph.py`, and inject server-owned context through `AuthenticatedRunContext`. Reuse the existing model factory, tool registry, trace recorder, timeout, retry, and redaction rules; do not import a provider SDK directly.

- [ ] **Step 5: Extend conversation service and routes**

  Add `create_trip_session`, `list_trip_sessions`, `list_trip_messages`, and `send_trip_message` methods with owner/trip/destination checks. Keep the generic `/api/agent-sessions` methods behavior-compatible and route all errors through the existing envelope.

- [ ] **Step 6: Run unit, migration, and isolation tests**

  ```bash
  cd apps/backend
  uv run --locked python -m unittest tests.test_trip_assistant -v
  uv run --locked python -m unittest discover -s tests/integration -t . -p 'test_trip_assistant_isolation.py' -v
  uv run --locked ruff format --check src/agentic/workflows/trip_assistant src/modules/conversation src/models tests/test_trip_assistant.py
  uv run --locked ruff check src/agentic/workflows/trip_assistant src/modules/conversation src/models tests/test_trip_assistant.py
  uv run --locked mypy --explicit-package-bases src
  ```

  Expected: ownership, destination isolation, provider failure, migration, formatting, lint, and type checks pass.

- [ ] **Step 7: Commit the trip-scoped assistant backend**

  ```bash
  git add apps/backend/src/agentic/workflows/trip_assistant apps/backend/src/modules/conversation apps/backend/src/models apps/backend/src/api/dtos/agent_session.py apps/backend/src/api/dtos/message.py apps/backend/migrations apps/backend/tests/test_trip_assistant.py apps/backend/tests/integration/test_trip_assistant_isolation.py
  git commit -m "feat: add trip-scoped assistant sessions"
  ```

### Task 4: Export the contracts and add typed mobile API wrappers

**Files:**
- Modify/generated: `apps/mobile/openapi.json`
- Modify/generated: `apps/mobile/src/api/generated/schema.ts`
- Modify: `apps/mobile/src/api/client/tourGuideApi.ts`
- Modify: `apps/mobile/src/api/client/errors.ts` only if a new backend status needs explicit mapping
- Test: `apps/mobile/tests/tourGuideApi.test.ts` or the existing API wrapper test file
- Test: `apps/mobile/tests/api.integration.bun.test.ts`

**Interfaces:**
- Consumes: Guide and Trip Assistant routes from Tasks 2–3 and existing generated schemas for destinations, narration, reviews, alerts, summary, and completed slots.
- Produces typed methods named `listGuideEntries`, `getGuideEntry`, `createTripAssistantSession`, `listTripAssistantSessions`, `listTripAssistantMessages`, `sendTripAssistantMessage`, `getTripReviews`, `getTripAlerts`, `resolveTripAlert`, `getTripSummary`, and `updateCompletedSlots`.

**Acceptance Criteria:**
- Generated types contain the backend DTOs and no generated file is edited by hand.
- Wrapper methods use `components["schemas"]` types from `schema.ts`, preserve the existing `ApiClientError` mapping, and do not create parallel response interfaces.
- The integration test exercises at least one Guide list/detail request and one trip-assistant create/message request against FastAPI.
- `bun run api:check-generated` passes after regeneration.

- [ ] **Step 1: Export OpenAPI and regenerate the client**

  From `apps/mobile/`, run `bun run api:generate`; review the diff to confirm only the intended backend contracts changed.

- [ ] **Step 2: Write failing wrapper tests**

  Assert exact paths, HTTP methods, query/body fields, and returned generated types for Guide list/detail, trip session creation, trip message send, and the existing review/alert/summary/completed-slot methods.

- [ ] **Step 3: Implement the wrapper methods**

  Add the methods to the existing API client surface and keep all screens dependent on this wrapper rather than calling `openapi-fetch` directly.

- [ ] **Step 4: Run wrapper and contract checks**

  ```bash
  cd apps/mobile
  bunx jest tests/tourGuideApi.test.ts --runInBand
  bun run api:check-generated
  bun run typecheck
  ```

  Expected: wrapper assertions, generated-file drift, and TypeScript checks pass.

- [ ] **Step 5: Commit the shared contract integration**

  ```bash
  git add apps/mobile/openapi.json apps/mobile/src/api/generated/schema.ts apps/mobile/src/api/client/tourGuideApi.ts apps/mobile/src/api/client/errors.ts apps/mobile/tests/tourGuideApi.test.ts apps/mobile/tests/api.integration.bun.test.ts
  git commit -m "feat: integrate guide and trip assistant API contracts"
  ```

### Task 5: Establish semantic mobile tokens and shared compact-status primitives

**Files:**
- Modify: `apps/mobile/src/theme/tokens.ts`
- Modify: `apps/mobile/src/theme/theme.ts`
- Create: `apps/mobile/src/components/StatusRow.tsx`
- Create: `apps/mobile/src/components/StatusRow.styles.ts`
- Create: `apps/mobile/src/components/VerifiedImage.tsx`
- Create: `apps/mobile/src/components/VerifiedImage.styles.ts`
- Create: `apps/mobile/src/components/EmptyState.tsx`
- Modify: all mobile source files returned by `rg -l '#[0-9A-Fa-f]{6}' apps/mobile/src --glob '*.{ts,tsx}'`, except the token definition file
- Test: `apps/mobile/tests/themeTokens.test.ts`
- Test: `apps/mobile/tests/sharedStatusComponents.test.tsx`

**Interfaces:**
- Consumes: the indigo palette and exact spacing/radius requirements in the design, plus existing screen styles.
- Produces: semantic `warningText`, `warningSurface`, `accent`, `dangerSurface`, route/map aliases, `StatusRow`, `VerifiedImage`, and `EmptyState` components used by all later screens.

**Acceptance Criteria:**
- No hard-coded hex color remains in `apps/mobile/src` outside the token definition file; the test fails if a new literal is introduced.
- `#ffcc00` is removed from UI usage and decision-relevant warnings meet WCAG AA contrast using `#B45309` on `#FFF7E6`.
- Compact warnings render one orange line such as `Chưa xác minh` unless a consequence is required; no duplicate status badge is rendered beside the same text.
- `VerifiedImage` renders an attributed verified image, a stable category fallback, or an explicit unavailable state without collapsing layout.
- All shared control hit areas are at least 48 px and existing business/event handlers remain unchanged.

- [ ] **Step 1: Write the token and primitive tests**

  Add assertions for the exact token values, the hex-literal guard, warning contrast, `StatusRow` variants, and `VerifiedImage` behavior for verified, missing, and unavailable images.

- [ ] **Step 2: Run focused tests to verify failure**

  ```bash
  cd apps/mobile
  bunx jest tests/themeTokens.test.ts tests/sharedStatusComponents.test.tsx --runInBand
  ```

  Expected: FAIL on the missing semantic tokens, hard-coded-color guard, or missing primitives.

- [ ] **Step 3: Add semantic tokens and migrate styles**

  Preserve the current indigo values, add the new warning/accent aliases, and replace every screen-level literal with token references. Keep the hero gradient as the only normal use of `accent`.

- [ ] **Step 4: Implement the shared primitives**

  Give `StatusRow` a typed status/consequence contract, `VerifiedImage` a fixed aspect ratio and attribution slot, and `EmptyState` the shared loading/empty/unavailable/unauthorized/conflict wording used by Guide and plan screens.

- [ ] **Step 5: Run focused tests and mobile lint/typecheck**

  ```bash
  bunx jest tests/themeTokens.test.ts tests/sharedStatusComponents.test.tsx --runInBand
  bun run lint
  bun run typecheck
  ```

  Expected: all tests and checks pass with no new package.

- [ ] **Step 6: Commit the visual foundation**

  ```bash
  git add apps/mobile/src/theme apps/mobile/src/components apps/mobile/src/features apps/mobile/tests/themeTokens.test.ts apps/mobile/tests/sharedStatusComponents.test.tsx
  git commit -m "refactor: migrate mobile UI to semantic design tokens"
  ```

### Task 6: Add the central fifth tab and complete the Cẩm nang vertical slice

**Files:**
- Modify: `apps/mobile/App.tsx`
- Modify: `apps/mobile/src/navigation/types.ts`
- Modify: `apps/mobile/src/navigation/IndependentTabs.tsx`
- Modify: `apps/mobile/src/navigation/footerNavigation.ts`
- Modify: `apps/mobile/src/components/BottomNavigator.tsx`
- Modify: `apps/mobile/src/components/BottomNavigator.styles.ts`
- Create: `apps/mobile/src/features/guide/GuideListScreen.tsx`
- Create: `apps/mobile/src/features/guide/GuideListScreen.styles.ts`
- Create: `apps/mobile/src/features/guide/GuideDetailScreen.tsx`
- Create: `apps/mobile/src/features/guide/GuideDetailScreen.styles.ts`
- Create or modify: `apps/mobile/src/features/trip/components/PoiDetailContent.tsx`
- Create or modify: `apps/mobile/src/features/trip/components/PoiDetailContent.styles.ts`
- Test: `apps/mobile/tests/navigation.test.tsx`
- Test: `apps/mobile/tests/GuideListScreen.test.tsx`
- Test: `apps/mobile/tests/GuideDetailScreen.test.tsx`
- Test: `apps/mobile/tests/PoiDetailContent.test.tsx`

**Interfaces:**
- Consumes: `listGuideEntries`, `getGuideEntry`, `narrate`, `VerifiedImage`, `StatusRow`, and the generated Guide DTOs from Task 4–5.
- Produces: `GuideTab` with a `GuideStack`, central tab navigation, `GuideList` and `GuideDetail` routes, and one shared POI detail presentation component.

**Acceptance Criteria:**
- After login, the bottom bar renders exactly five tabs in the specified order; Cẩm nang has the central visual emphasis without hiding labels or reducing the 48 px touch target.
- Each tab retains its own stack. Moving to Cẩm nang does not reset Plan, Sessions, or Profile state; jumping to Cẩm nang from Home targets `GuideTab` root.
- GuideList loads both cities by default, supports destination segmented filtering, diacritic-insensitive name/tag search, category chips, loading, empty, unauthorized, conflict, validation, and unavailable states.
- Guide cards are text-first, show verified thumbnails only when metadata permits, and use the category fallback otherwise.
- GuideDetail renders corpus sections, POI facts, gallery/source attribution, language toggle (`VI/EN`), narration mode (`Ngắn/Chi tiết`), citations, insufficient-evidence, provider-unavailable, retry, and progress states.
- No screen reads a `.yaml` or `.md` file and no citation/source is invented.
- The same `PoiDetailContent` is used by GuideDetail and itinerary POI presentation; it does not duplicate business logic.

- [ ] **Step 1: Write failing navigation and Guide screen tests**

  Cover five-tab order, central GuideTab selection, stack preservation, both-destination loading, search/filter results, no-image fallback, gallery attribution, language switching, narration error/progress states, and shared POI rendering.

- [ ] **Step 2: Run focused tests to verify failure**

  ```bash
  cd apps/mobile
  bunx jest tests/navigation.test.tsx tests/GuideListScreen.test.tsx tests/GuideDetailScreen.test.tsx tests/PoiDetailContent.test.tsx --runInBand
  ```

  Expected: FAIL because GuideTab, Guide screens, and shared detail component are not present.

- [ ] **Step 3: Add the independent Guide stack**

  Register `GuideTab` in `App.tsx`, add `GuideList` and `GuideDetail` route params, update `footerNavigation` and `IndependentTabs`, and preserve the existing active-tab behavior for the other four tabs.

- [ ] **Step 4: Implement GuideList data loading and filtering**

  Request `da-lat` and `nha-trang` in parallel through the wrapper, keep successful destination results visible when the other destination fails, normalize search text for Vietnamese diacritics, and expose a retry action for failed requests.

- [ ] **Step 5: Implement GuideDetail and narration states**

  Render structured backend sections and source metadata; call `narrate({ destination_id, poi_id, question, language, mode })` only on user action; preserve the previous answer on retryable failure and never substitute mock content.

- [ ] **Step 6: Replace divergent POI presentations with the shared component**

  Move facts, verified image handling, source attribution, compact warning rows, and unavailable-value copy into `PoiDetailContent`; keep itinerary-specific slot/transit/edit actions outside the shared read-only component.

- [ ] **Step 7: Run focused tests and visual checks**

  ```bash
  bunx jest tests/navigation.test.tsx tests/GuideListScreen.test.tsx tests/GuideDetailScreen.test.tsx tests/PoiDetailContent.test.tsx --runInBand
  bun run lint
  bun run typecheck
  ```

  Expected: all focused tests pass and the five-tab UI remains type-safe.

- [ ] **Step 8: Commit the Cẩm nang vertical slice**

  ```bash
  git add apps/mobile/App.tsx apps/mobile/src/navigation apps/mobile/src/components/BottomNavigator* apps/mobile/src/features/guide apps/mobile/src/features/trip/components apps/mobile/tests/navigation.test.tsx apps/mobile/tests/GuideListScreen.test.tsx apps/mobile/tests/GuideDetailScreen.test.tsx apps/mobile/tests/PoiDetailContent.test.tsx
  git commit -m "feat: add central five-tab travel guide"
  ```

### Task 7: Refine Home, planning, itinerary, and existing API-backed status surfaces

**Files:**
- Modify: `apps/mobile/App.tsx` (`ExploreStack`/`CatalogEntry`, the current Explore root entry)
- Modify: `apps/mobile/src/features/trip/TripCatalogScreen.tsx`
- Modify: `apps/mobile/src/features/trip/PlansListScreen.tsx`
- Modify: `apps/mobile/src/features/trip/TripBasicScreen.tsx`
- Modify: `apps/mobile/src/features/trip/TripPreferencesScreen.tsx`
- Modify: `apps/mobile/src/features/trip/TripSuggestionsScreen.tsx`
- Modify: `apps/mobile/src/features/trip/TripProfileSummaryScreen.tsx`
- Modify: `apps/mobile/src/features/trip/PlanGeneratingScreen.tsx`
- Modify: `apps/mobile/src/features/trip/ItineraryResultScreen.tsx`
- Modify: `apps/mobile/src/features/trip/ItineraryEditScreen.tsx`
- Modify: existing itinerary/POI components such as `TimelineSlotCard.tsx`, `PoiDetailSheet.tsx`, and `AreaPoiCatalogModal.tsx`
- Create or modify: `apps/mobile/src/features/trip/components/TripAlertRow.tsx`
- Create or modify: `apps/mobile/src/features/trip/components/ReviewSummary.tsx`
- Test: existing Home/Plans/Itinerary screen tests
- Test: `apps/mobile/tests/TripStatusSurfaces.test.tsx`

**Interfaces:**
- Consumes: wrapper methods for `getTripSummary`, `getTripReviews`, `getTripAlerts`, `resolveTripAlert`, and `updateCompletedSlots`, plus the shared components from Tasks 4–6.
- Produces: the polished existing trip flow without changing itinerary API semantics, save routing, or planner state transitions.

**Acceptance Criteria:**
- Home chooses the correct state: in-progress trip first, then nearest planned trip, then most recently updated draft, with explicit “all plans” access; it never silently merges or switches trips.
- Drafts continue the wizard; planned trips show dates/schedule; completed trips use the summary endpoint; cancelled trips remain in Plan list.
- Existing itinerary cards use compact single-line warning rows, supplied `Miễn phí` for verified zero price, and explicit unverified/unavailable copy for null facts.
- Review findings, alerts, alert resolve, summary stale state, and completed-slot updates are wired to their existing APIs with all required loading/error/conflict states.
- The itinerary surface leaves a safe-area-aware action slot for the Trip Assistant; Task 8 owns the route registration and button-to-session behavior. Existing successful save behavior still routes to Explore as already fixed.
- Profile defects, duplicated headings, raw preference keys, nested archive actions, keyboard-safe composer, timestamps, and back hitSlop are corrected without changing API ownership logic.

- [ ] **Step 1: Write failing state-mapping and API-surface tests**

  Add tests for all Home trip-priority branches, stale summary, high/low review findings, alert resolve, completed-slot conflict, compact warning rendering, and successful/failed itinerary save navigation.

- [ ] **Step 2: Run the focused existing screen tests**

  ```bash
  cd apps/mobile
  bun run test -- tests/PlansListScreen.test.tsx tests/ItineraryResultScreen.test.tsx tests/TripStatusSurfaces.test.tsx
  ```

  Expected: the new state-surface assertions fail before implementation while existing API behavior remains covered.

- [ ] **Step 3: Implement Home and Plan state mapping**

  Add explicit selectors for the priority order and render each branch from server data. Keep trip IDs in navigation params and never infer ownership from a title or index.

- [ ] **Step 4: Wire existing review, alert, summary, and completed-slot APIs**

  Load each surface through the wrapper, map `401/409/422/503` through the existing error states, and call `resolveTripAlert` or `updateCompletedSlots` only after the user action and expected version are available.

- [ ] **Step 5: Apply compact visual and interaction refinements**

  Replace large decorative warning borders with `StatusRow`, keep the primary CTA hierarchy, add safe-area/bottom inset behavior, fix profile/conversation copy and archive interactions, and preserve all existing handler/API calls.

- [ ] **Step 6: Run focused tests and commit**

  ```bash
  bun run test -- tests/PlansListScreen.test.tsx tests/ItineraryResultScreen.test.tsx tests/TripStatusSurfaces.test.tsx
  bun run lint
  bun run typecheck
  git add apps/mobile/src/features apps/mobile/tests
  git commit -m "refactor: polish plan flow and truthful trip statuses"
  ```

### Task 8: Connect the Plan-stack Trip Assistant to persisted trip context

**Files:**
- Create: `apps/mobile/src/features/conversation/TripAssistantScreen.tsx`
- Create: `apps/mobile/src/features/conversation/TripAssistantScreen.styles.ts`
- Modify: `apps/mobile/src/features/conversation/AgentSessionsScreen.tsx`
- Modify: `apps/mobile/src/features/conversation/AgentSessionDetailScreen.tsx`
- Modify: `apps/mobile/src/navigation/types.ts`
- Modify: `apps/mobile/App.tsx`
- Modify: `apps/mobile/src/features/trip/ItineraryResultScreen.tsx`
- Modify: `apps/mobile/src/features/trip/ItineraryEditScreen.tsx`
- Test: `apps/mobile/tests/TripAssistantScreen.test.tsx`
- Test: `apps/mobile/tests/AgentSessionDetailScreen.test.tsx`

**Interfaces:**
- Consumes: `createTripAssistantSession`, `listTripAssistantSessions`, `listTripAssistantMessages`, `sendTripAssistantMessage`, the Plan stack, and generated `TripAssistantMessageResponse`.
- Produces: `TripAssistant` route params `{ tripId: string; destinationId: string }`, persisted session reuse, new-session action, and Back behavior to the same itinerary.

**Acceptance Criteria:**
- The itinerary shows a compact chatbot/mascot button above the bottom navigation with safe-area inset; tapping it pushes `TripAssistant` onto the Plan stack.
- Back returns to the originating itinerary, not Plan root or another tab.
- The first open reuses the latest active session for the trip; “Phiên mới” creates another server session with the same trip context.
- User and assistant messages display timestamps, citations, loading/progress, insufficient evidence, provider unavailable, retry, and validation states.
- A trip assistant session cannot be accidentally reused for another trip; route params and backend response are checked before rendering.
- The composer stays above the keyboard and the existing general Sessions tab remains usable for destination-only legacy sessions.

- [ ] **Step 1: Write failing screen/navigation tests**

  Cover assistant button visibility, Plan-stack push/back, session reuse, new session, message send, assistant unavailable, retry, and keyboard-safe composer states.

- [ ] **Step 2: Run the focused tests to verify failure**

  ```bash
  cd apps/mobile
  bunx jest tests/TripAssistantScreen.test.tsx tests/AgentSessionDetailScreen.test.tsx --runInBand
  ```

  Expected: FAIL because the Plan-stack route and trip-scoped assistant screen are absent.

- [ ] **Step 3: Register the Plan-stack route and itinerary entry**

  Add the typed route params, render `TripAssistant` inside `PlanStack`, and add the safe-area-aware assistant button to `ItineraryResultScreen` and `ItineraryEditScreen`. Push it without changing the active bottom tab or resetting the Plan stack.

- [ ] **Step 4: Implement session loading and message actions**

  Load/reuse the server session for `tripId`, create a new one on demand, send messages through the wrapper, and map backend statuses to visible states. Do not append a fake local assistant response.

- [ ] **Step 5: Run focused tests and commit**

  ```bash
  bunx jest tests/TripAssistantScreen.test.tsx tests/AgentSessionDetailScreen.test.tsx --runInBand
  bun run lint
  bun run typecheck
  git add apps/mobile/App.tsx apps/mobile/src/navigation apps/mobile/src/features/conversation apps/mobile/src/features/trip apps/mobile/tests/TripAssistantScreen.test.tsx apps/mobile/tests/AgentSessionDetailScreen.test.tsx
  git commit -m "feat: connect trip-scoped assistant in plan flow"
  ```

### Task 9: Make every missing-function item discoverable and truthful

**Files:**
- Create: `apps/mobile/src/features/demo/demoSurfaces.ts`
- Create: `apps/mobile/src/features/demo/demoSurfaceTypes.ts`
- Create or modify: feature-local `*.demo.ts` fixtures for Incident, Memory, Privacy, Trace, and Preference surfaces
- Modify: screens/routes that expose the 27 mapped functions
- Modify: `docs/plans/chuc_nang_con_thieu_14-11-2026.md`
- Test: `apps/mobile/tests/missingFunctionCoverage.test.ts`
- Test: feature tests for demo badges and hidden booking state

**Interfaces:**
- Consumes: real surfaces from Tasks 6–8 and existing review/alert/summary/narration APIs.
- Produces: one typed `demoSurfaces` registry, explicit `Demo` badges, `Dữ liệu minh hoạ, chưa kết nối máy chủ`, and a checked mapping for all 27 missing-function items.

**Acceptance Criteria:**
- Items 1–3, 10, 12–15, 23–25, and 27 use the real backend/API surfaces where the approved contract exists.
- Incident/resume, memory/consent, privacy toggles, trace viewer, chat preference saving, and other unsupported capabilities are either explicitly Demo with a persistent badge or hidden when the design says hidden.
- Booking remains hidden by default; if a demo flag exposes it, it uses synthetic values and a simulated approval flow, never a real payment or provider.
- No Demo fixture contains a secret, exact private coordinate, approval token, real personal data, or copied unreviewed corpus text.
- The test fails if any of the 27 numbered items has no owner surface, source classification, or truthful status.

- [ ] **Step 1: Write the coverage-registry test**

  Define the required item IDs `1..27` and assert each has `surface`, `source: api | demo | hidden`, `route`, and `statusCopy`.

- [ ] **Step 2: Implement typed demo fixtures and registry**

  Keep fixtures beside their consuming feature, export only through `demoSurfaces.ts`, and render the badge plus exact unavailable/demo copy at the boundary rather than blending fixtures into API data.

- [ ] **Step 3: Wire the registry to the remaining screens**

  Add discoverable cards or menu rows for Demo capabilities, keep unsupported operations disabled with a small `Chưa khả dụng` label, and ensure API errors never select Demo data.

- [ ] **Step 4: Update and verify the missing-function document**

  Record API path, source of truth, screen, state coverage, and evidence for all 27 items. Do not check off an item until its screen test or API test exists.

- [ ] **Step 5: Run coverage and safety checks**

  ```bash
  cd apps/mobile
  bunx jest tests/missingFunctionCoverage.test.ts --runInBand
  bun run lint
  bun run typecheck
  cd ../..
  ./scripts/check-secrets.sh
  ```

  Expected: all 27 IDs are mapped, Demo fixtures are typed, and the secret scan passes.

- [ ] **Step 6: Commit the truthful fallback surfaces**

  ```bash
  git add apps/mobile/src/features/demo apps/mobile/src/features apps/mobile/tests/missingFunctionCoverage.test.ts docs/plans/chuc_nang_con_thieu_14-11-2026.md
  git commit -m "feat: map unsupported travel capabilities truthfully"
  ```

### Task 10: Run full verification and produce visual evidence

**Files:**
- Modify: `docs/design/interface.md` if screenshots reveal a documented mismatch
- Create: `docs/quality/2026-11-18-tourguide-ui-ux-evidence.md`
- Test/verification: all backend and mobile test suites

**Interfaces:**
- Consumes: all implementation tasks and their committed contracts.
- Produces: verified backend/mobile build state, generated OpenAPI with no drift, visual evidence at required widths, and a final checklist with no false completion claims.

**Acceptance Criteria:**
- Backend format, lint, type checks, unit tests, and relevant integration tests pass.
- Mobile lint, typecheck, component tests, integration tests, and `api:check-generated` pass.
- Screenshots or emulator evidence cover 360, 390, and 430 px widths for Home, itinerary, Cẩm nang list/detail, GuideDetail with no image, and TripAssistant; 130% font scaling is readable.
- WCAG AA contrast is verified for primary text, warning row, tab labels, selected central tab, and buttons; touch targets remain at least 48 px.
- Existing successful itinerary save still routes to Explore, failed/conflicting saves remain on the itinerary, and no unrelated dirty working-tree change is overwritten.

- [ ] **Step 1: Run backend verification**

  ```bash
  cd apps/backend
  uv run --locked ruff format --check .
  uv run --locked ruff check .
  uv run --locked mypy --explicit-package-bases src
  uv run --locked python -m unittest discover -s tests -v
  uv run --locked python -m unittest discover -s tests/integration -t . -p 'test_*.py' -v
  ```

- [ ] **Step 2: Run mobile verification**

  ```bash
  cd apps/mobile
  bun run lint
  bun run typecheck
  bun run api:check-generated
  bun run test
  bun run test:integration
  ```

- [ ] **Step 3: Run repository CI and secret checks**

  ```bash
  cd ../..
  ./scripts/check-secrets.sh
  ./scripts/run-ci.sh --all
  ```

- [ ] **Step 4: Capture visual/accessibility evidence**

  Inspect the required screen set at 360/390/430 px and 130% font scale. Record any mismatch as a follow-up task rather than weakening the tests or hiding the state.

- [ ] **Step 5: Review the plan against the design and commit the evidence**

  Confirm every design section has a task, every consumed interface has an earlier producer, every 27-item mapping has evidence, and generated files are in sync. Commit only the evidence/docs changes that belong to this feature.

  ```bash
  git status --short
  git diff --check
  git add docs/design/interface.md docs/quality/2026-11-18-tourguide-ui-ux-evidence.md
  git commit -m "test: verify guide backend and five-tab demo"
  ```

## Execution Notes

- Tasks 2 and 3 are independent after Task 1, but Task 4 must wait for both backend contracts. Tasks 5–6 can begin after the visual scope is documented, while Guide screen integration waits for Task 4 generated types.
- The highest-risk assumptions are corpus validation/exposure and trip/session isolation; they are intentionally implemented and tested before visual polish.
- Do not use a worktree unless the executor explicitly requests isolation or a concrete overlap/revision conflict requires it. Preserve unrelated working-tree changes, especially `docs/product/ownership.md`.
- If a backend contract differs from the current generated schema, update the backend DTO/route/tests first, regenerate OpenAPI, then update mobile wrappers and screens.
