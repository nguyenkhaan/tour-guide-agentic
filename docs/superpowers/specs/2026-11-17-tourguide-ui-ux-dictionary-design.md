# Tour Guide Agent UI/UX Refinement and Travel Guide (Cẩm nang) Design

## Intent

Create a polished, coherent mobile demo for both Đà Lạt and Nha Trang while preserving existing API behavior and adding the smallest backend contracts required for a real travel guide and trip-scoped assistant. The work refines the existing, approved visual language (indigo-led, see `docs/design/screens/`) instead of rebranding it, adds a read-only travel guide (`Cẩm nang`) as the central fifth tab, connects mobile to existing endpoints it does not use yet, and gives every item in `docs/plans/chuc_nang_con_thieu_14-11-2026.md` an explicit, truthful UI treatment.

The app remains Vietnamese-first; only narration content in the guide can switch between VI and EN in this phase.

## Scope boundary: mobile, backend contracts, and documentation

This phase changes `apps/backend`, `apps/mobile`, migrations, generated OpenAPI artifacts, and documentation.

- New backend work is limited to the reviewed Guide read API and trip-scoped assistant session/message API described below; existing route behavior must remain compatible.
- Backend changes require Pydantic DTOs, FastAPI routes/services, owner/destination isolation, tests, OpenAPI export, generated mobile types, and `bun run api:check-generated` with no drift.
- Mobile uses only generated OpenAPI types through `src/api/client/tourGuideApi.ts`; it never reads YAML/Markdown or calls a model/provider/database directly.
- Capabilities outside these contracts are shown as a labeled demo surface or hidden, and remain listed under [Deferred capabilities](#deferred-capabilities).

## Revision history

**2026-11-18 — UI/UX review.** Replaced the 2026-11-17 draft after reviewing code, data and approved designs:

- Keep the indigo palette from the approved mockups and the current `tokens.ts`. The sky-blue `#0EA5E9` proposal failed WCAG AA (2.77:1 on white) and drifted from `docs/design/screens/`.
- Add a mandatory token migration: 372 hard-coded hex literals in 29 files would otherwise leave the app half old, half new.
- Keep the indigo palette and add a central fifth tab: `Khám phá | Hội thoại | Cẩm nang | Kế hoạch | Hồ sơ`.
- Text-first cards are the primary layout: 28 of 60 POIs have no verified image (Nha Trang 19/30, Đà Lạt 9/30).
- One shared POI detail component instead of separate guide, narration and itinerary detail views.
- The trip assistant opens inside the `Kế hoạch` stack so Back returns to the itinerary.
- Wire existing endpoints (reviews, alerts, summary, completed slots, narration) instead of demo or unavailable states.
- Map all 27 missing-function items, not eight groups, and fix the existing UX defects found in review.
- Add visual and accessibility acceptance criteria.

**2026-11-18 — Scope update.** The latest approved direction restores a bounded backend slice: reviewed corpus/Guide API, `agent_sessions.trip_id`, trip-scoped assistant replies, migrations, and backend tests. It also promotes `Cẩm nang` from an Explore-stack screen to the central fifth tab. Unrelated incident, memory/consent, and trace APIs remain deferred. D-25 confirms that mock booking APIs already exist under PS2.3.5; mobile booking integration remains under PS2.3.6–PS2.3.7.

## Prerequisites

- The central fifth tab, Guide API, and trip-scoped assistant are approved by D-25; incident/resume, memory/consent, trace, and mobile booking integration remain outside this phase.
- `Cẩm nang`, `GuideTab`, and the assistant surfaces are new UI; record screens and navigation in `docs/design/interface.md` in the same change as the code.
- The assistant backend must derive trip context from the authenticated owner and `trip_id`; the client cannot supply ownership, destination, or trip state to the model.

## Goals

- Refine the current screens (Explore/home, trip list, trip wizard, suggestions, profile summary, planning progress, itinerary, itinerary editing, conversations, session detail and profile) within the existing visual language.
- Replace oversized informational borders and duplicated labels with compact semantic rows, chips and inline status text.
- Move every color in `apps/mobile/src` to semantic tokens so later visual changes propagate.
- Add a read-only `Cẩm nang` for both destinations from a backend Guide API backed by the validated POI catalog and approved corpus: browse, search/filter, verified facts and images with attribution, corpus sections/topics, sources, and on-demand narration in VI/EN with citations.
- Add a trip-scoped assistant API that persists the session/trip relation, returns bounded agent replies, and exposes the existing trip context without mutating itinerary state.
- Connect mobile to existing endpoints: `GET /api/trips/{trip_id}/reviews`, `GET /api/trips/{trip_id}/alerts`, `POST /api/trips/{trip_id}/alerts/{trip_alert_id}/resolve`, `GET /api/trips/{trip_id}/summary`, `POST /api/trips/{trip_id}/completed-slots` and `POST /api/narration`.
- Give each of the 27 missing-function items a discoverable entry point with a declared data source: existing API, labeled demo fixture, or hidden.
- Fix the defects listed in [Existing defects to fix](#existing-defects-to-fix).
- Update `docs/plans/chuc_nang_con_thieu_14-11-2026.md` as an evidence checklist without marking behavior complete before code and tests prove it.

## Non-goals and anti-goals

- No unrelated backend capability beyond the Guide API and trip-scoped assistant contracts described in this spec.
- Do not rebrand: no new primary hue, no new font dependency, no Traveloka-style palette.
- Do not change how existing connected API calls behave or handle errors.
- Do not read YAML or Markdown files from the mobile bundle and do not copy corpus text into fixtures; corpus content reaches mobile only through existing APIs (narration).
- Do not invent prices, opening hours, routes, warnings, citations, review findings or measurements.
- Do not add real OTA booking, payment, model calls, database access or provider credentials to mobile.
- Do not add a global language system; UI chrome stays Vietnamese.
- Keep the app light-mode-only; semantic tokens make dark mode possible later.
- Do not add external images to fill gaps.
- Do not add a sixth tab or let an entry point push into another tab's stack.

## Current state and constraints

Verified on 2026-11-18:

- **Navigation.** Four independent tab stacks currently exist (`ExploreTab`, `PlanTab`, `SessionsTab`, `ProfileTab`) through `src/navigation/IndependentTabs.tsx`; this phase adds an independent `GuideTab` as the central third tab.
- **Theme.** `src/theme/tokens.ts` holds the indigo palette matching the mockups (`primary #4458C5`), but screens bypass it: 372 hex literals in 29 files, mostly in the itinerary feature (`ItineraryResultScreen`, `TimelineSlotCard`, `PoiDetailSheet`, `ViolationBanner`, `WeatherAndToolBanner`, map builders). The current `warning #ffcc00` reaches only 1.51:1 on white. 33 style entries use `fontSize` 9–11.
- **POI catalog API.** `GET /api/destinations` and `GET /api/destinations/{destination_id}/pois` (only `destination_id` parameter; 30 POIs per destination). `DestinationPoiSummary` includes names VI/EN, category, tags, opening hours with status, ticket prices with status, `primary_image`, `images` (with `attribution`, `license`, `source_url`, captions, `image_status`) and `source_urls` with license/status.
- **POI images.** 9/30 Đà Lạt and 19/30 Nha Trang POIs have no image; only a few Đà Lạt POIs have a second image. URLs are Wikimedia `Special:FilePath` originals (often several MB).
- **Narration API.** `POST /api/narration` takes `destination_id`, `poi_id`, `question` (required, 1–500 chars), `language` (`vi | en`), `mode` (`short | detailed`), optional `agent_session_id`; returns `answer`, `citations`, `status` (`completed | insufficient_evidence | provider_unavailable`), `retryable` and `progress`. `narrate()` exists in `tourGuideApi.ts` but no screen calls it.
- **Sessions.** `agent_sessions` currently has `destination_id` and `title` but no `trip_id`; this phase adds a nullable legacy-compatible `trip_id` and trip-scoped assistant message replies.
- **Existing APIs not used by mobile.** Reviews, alerts, alert resolve, summary (with `is_stale`), completed slots, and mock booking (`POST /api/trips/{trip_id}/booking/{search,hold,refresh-hold,approval,confirm,cancel}`).
- **APIs absent or incomplete.** Incident/resume, memory, privacy/consent, and trace viewing remain absent; the Guide and trip-scoped assistant APIs are added by this phase.
- **Trip status.** `draft | planned | in_progress | completed | cancelled`.

## Approach

**Refine-first plus guide on existing APIs (chosen).**

1. Token migration and existing-defect fixes (no visual rebrand, lowest regression risk, biggest perceived quality gain).
2. Wrapper methods and screens for existing endpoints (reviews, alerts, summary, completed slots, narration).
3. Guide backend contract and shared POI detail component, then `Cẩm nang` screens.
4. Trip-scoped assistant backend and Plan-stack screen.
5. Labeled demo surfaces for flows without a backend API.

Rejected: building every missing flow before fixing the shell (inconsistent hierarchy while structure changes), and adding unrelated backend APIs without a bounded product contract.

## Visual system

### Tone

Calm, trustworthy and travel-oriented, following the approved mockups: white surfaces, deep navy text, indigo primary, and the indigo→magenta gradient reserved for the single hero call-to-action on Home. Hierarchy comes from spacing and surface changes before borders. Imagery enhances cards when present; layouts must look complete without it.

### Tokens

Existing tokens remain the base. Changes are additive except `warning`, which is replaced because it fails contrast. Every text/background pair below meets WCAG AA (≥ 4.5:1) for normal text.

| Token | Value | Use | Contrast |
| --- | --- | --- | --- |
| `primary` | `#4458C5` (unchanged) | Actions, active tab, links | 6.09:1 on white |
| `primaryPressed` | `#3345AD` (unchanged) | Pressed state | 8.09:1 on white |
| `primarySoft` / `subtle` | unchanged | Soft surfaces, chips | — |
| `text` | `#171B30` (unchanged) | Body and titles | 15.6:1 on `subtle` |
| `muted` | `#687087` (unchanged) | Secondary text | 4.93:1 white, 4.54:1 `subtle` |
| `warningText` (new, replaces `warning`) | `#B45309` | Warning text/icons | 5.02:1 on white |
| `warningSurface` (new) | `#FFF7E6` | Warning row background | `warningText` 4.71:1 |
| `success` / `danger` | unchanged | Status | 5.85:1 / 6.57:1 on white |
| `accent` (new) | `#B22459` | Gradient end, hero only | white text 6.38:1 |

Add semantic aliases where screens need them (for example `dangerSurface`, `overlay`, map route colors). Map-HTML builders receive colors from tokens through their parameters instead of literals.

Spacing (`2/4/8/16/24/32/40`) and radius (`8/12/18/24/pill`) stay as they are. Touch targets stay at 48 px; icon-only actions add `hitSlop` to reach it.

### Typography

- System fonts, Lucide icons, no new dependency.
- Minimum 12 px for body, metadata and chips; 11 px only for bottom-tab labels.
- Layouts must survive 130 % system font scale without clipping Vietnamese diacritics.

### Token migration (step 1, required)

- Replace every hex literal in `apps/mobile/src` (outside `src/theme/`) with a token. Add a test guard that fails on new hex literals outside `src/theme/`.
- Visual output stays identical except the `warning` replacement; verify with before/after screenshots.

### Status levels and copy rules

Two levels for missing or uncertain data:

- **Informational** (`muted`, small): content that does not affect a decision, such as a missing image or a narration language with no evidence. Copy: `Chưa khả dụng`.
- **Decision-relevant** (`warningText` + icon): uncertainty that can affect the trip, such as unverified opening hours or prices on a scheduled slot, or an unavailable route. Copy: `Chưa xác minh` plus the consequence when short, for example `Giờ mở cửa chưa xác minh — nên kiểm tra trước khi đi`.

Other rules:

- One signal per fact: `Icon + Chưa xác minh`, not a sentence plus a duplicate badge.
- The itinerary warning area (`Có N lưu ý về lịch trình`) becomes a compact warning row that expands to the list; high-severity findings stay expanded and are never collapsed by default.
- Missing content never becomes a large disabled panel or a disabled button that only says unavailable.
- Errors explain the next action in plain Vietnamese and preserve retry/previous data.
- No emoji; Lucide icons with accessible labels.
- A verified free price (`price_vnd: 0` with verified status) renders as `Miễn phí`, not `0 ₫`.
- No duplicated screen titles: a screen has either a navigation title or a page title, not both with the same text.

## Navigation and information architecture

Bottom tabs use five independent stacks in this exact order: `Khám phá | Hội thoại | Cẩm nang | Kế hoạch | Hồ sơ`. Cẩm nang is the central third tab and is not nested inside Explore.

1. `Khám phá` — Home: trip resume, create-trip hero, destination cards, and a jump to the Cẩm nang tab.
2. `Hội thoại` — all agent sessions.
3. `Cẩm nang` — all-destination GuideList and GuideDetail screens.
4. `Kế hoạch` — plans list, trip wizard, itinerary, edit, and the trip assistant screen.
5. `Hồ sơ` — account, preferences, and the memory/privacy/location surfaces.

Each tab keeps its own stack. No entry point pushes into another tab's stack; cross-tab links use `jumpTo` only to a tab's root.

### Home trip-state mapping

Use the trip status returned by the existing trips API:

| Trips | Home shows |
| --- | --- |
| None | Destination discovery, hero `Tạo lịch trình`, `Cẩm nang` |
| One `in_progress` | `Đang đi` card with today's next slot and `Mở lịch trình` |
| One `planned` | `Sắp khởi hành` card with dates and `Xem lịch trình` |
| Only `draft` | `Tiếp tục lập kế hoạch` card that reopens the wizard step |
| Several | Priority `in_progress` → nearest `planned` → most recently updated `draft`; plus `Xem tất cả` to Plans. Never merge or silently switch trip context |
| `completed` only | `Xem tóm tắt chuyến đi` (summary API) and create-trip hero |

`cancelled` trips appear only in the Plans list. If the trips API does not return a field needed for a row (for example dates or next slot), that row shows only the fields it has; it does not compute or guess them.

### Trip assistant entry

- The itinerary screen shows a compact assistant button anchored above the bottom navigation. Timeline and map content add bottom inset equal to button height plus spacing so it never covers the last slot or map controls.
- It pushes a `TripAssistant` screen onto the `Kế hoạch` stack, reusing the session detail components; Back returns to the itinerary.
- The screen creates or reuses a persisted trip-scoped session through the assistant API; the server validates `trip_id`, owner, and destination. Reopening the app can reuse the same trip session, while earlier sessions remain in the `Hội thoại` tab.
- `Cuộc trò chuyện mới` creates another session linked to the same trip.
- Successful messages return a persisted assistant response with citations/status. Provider failure shows a typed unavailable/retry state and never fabricates a local assistant reply.

## Shared POI detail component

One `PoiDetail` component replaces divergent detail views. It is composed of sections, and each entry point chooses which to show:

| Entry point | Sections |
| --- | --- |
| `GuideDetail` (Cẩm nang) | Hero/gallery, quick facts, narration panel, sources |
| Itinerary slot (`PoiDetailSheet`) | Hero, quick facts, slot time/transit, verification warnings, edit actions, `Mở cẩm nang` |
| `AreaPoiCatalogModal` | Compact header and quick facts, select action |

Quick facts (hours, prices, category, tags) always come from the same `DestinationPoiSummary` data so the same place cannot show different facts on different screens. Migrate `PoiDetailSheet` and `AreaPoiCatalogModal` to the shared sections incrementally; keep their existing tests green.

## Cẩm nang

### Data source

- The Guide API reads enabled destinations from `DestinationRegistry`, POI facts/images from the destination catalog, and only approved corpus documents validated by the existing RAG corpus loader.
- `GET /api/destinations/{destination_id}/guide` lists POI and reviewed topic entries with language/filter parameters; `GET /api/destinations/{destination_id}/guide/{doc_id}` returns structured sections, source/license metadata, related POI facts, and verified image metadata.
- The mobile catalog is cached in memory per destination for the app session and refreshed by pull-to-refresh; the default view loads both destinations.
- Long-form narration still comes from `POST /api/narration` on demand and is not prefetched for the list.

### List screen (`GuideList`)

- Destination segmented control (`Tất cả | Đà Lạt | Nha Trang`), search field (matches `name_vi`, `name_en`, tags; diacritic-insensitive), and category chips from the categories present in the data (`sightseeing`, `restaurant`, `accommodation` shown as `Tham quan | Ăn uống | Lưu trú`).
- **Text-first card is the primary layout:** category icon, name, destination and category. When a verified image exists, the card adds a fixed-ratio thumbnail on the leading side; absence of an image must not leave empty space.
- Thumbnails request a reduced width from Wikimedia (`Special:FilePath/...?width=` sized for the card at device pixel ratio); full-size images load only on detail.
- States: loading skeleton with fixed card height; empty search result with `Xoá bộ lọc`; one destination failing shows the other destination's results plus an inline retry for the failed one; unauthorized and unavailable follow the shared state components.

### Detail screen (`GuideDetail`)

- Hero image when available (fixed aspect ratio, loading and error placeholder); otherwise a compact header with category icon. Gallery appears only when more than one verified image exists.
- Image attribution, license and source link are shown under the hero; captions only when the API supplies `caption_vi`/`caption_en`.
- Quick facts only when supplied by the API; null or unverified hours/prices use the status levels above.
- **Narration panel:** controls `VI | EN` and `Ngắn | Chi tiết`, a primary action `Xem thuyết minh` that sends a fixed introductory question for the POI (for example `Giới thiệu về <name_vi>` / `Tell me about <name_en>`), and a free-text field for follow-up questions (max 500 characters). Results show the answer with numbered citations that open their source URLs.
  - `insufficient_evidence` → informational `Chưa có nội dung đã xác minh cho ngôn ngữ này`, with a one-tap switch to the other language.
  - `provider_unavailable` or `retryable` → retry action; previous answer stays visible.
  - While waiting, show the `progress.stage` returned by the API as plain-language steps (item 27), not only a spinner.
- Sources at the bottom from `source_urls`: URL, license (or `Chưa xác nhận giấy phép` when null) and `verified_at`.

### Language behavior

The narration language selection is in-memory for the app session, starts at Vietnamese, persists while moving between guide screens, is not written to storage, and resets on a fresh app session. POI names follow the selected language when both names exist. UI chrome stays Vietnamese.

## Missing-function coverage (all 27 items)

Source column: **API** = endpoint already in `openapi.json`; **Demo** = labeled fixture under the demo policy; **Ẩn** = entry hidden until its API exists.

| # | Item | UI surface | Source |
| --: | --- | --- | --- |
| 1 | Trip companion chat | `TripAssistant` screen in Plan stack | API (trip-scoped sessions and assistant messages) |
| 2–3 | Narration, sources, no-answer | Narration panel and Guide sources in shared POI detail | API (Guide detail + `/api/narration`) |
| 4 | Session location permission | Explanation sheet before OS prompt; nearby sort of guide POIs computed on device; manual selection when declined | Device only; coordinates held in memory, never sent or stored |
| 5–9 | Incident report, impact, 1–3 options, confirm/decline, resume | `INC-01..03` screens | Demo |
| 10 | Stale data / tool failure | Conflict banner `Lịch trình đã thay đổi — tải lại` on itinerary; keep current plan on tool errors | API (existing 409/`unavailable` handling) |
| 11 | Mock booking | Search/hold/review/cancel | Ẩn by default; Demo when demo surfaces are enabled |
| 12–15 | Three reviewers, findings per slot, unresolved high severity, missing/disagreeing reviewer | `REV-01/02` with separate cards; tap finding → day/slot | API (`/api/trips/{trip_id}/reviews`) |
| 16 | Trace summary | Read-only `Tiến trình xử lý` screen from itinerary overflow menu | Demo with redacted fixture |
| 17–20 | Memory list/detail/edit/delete, sensitive consent | `ACC-02..04` | Demo |
| 21 | Memories applied to new trip | Chip row on `TripProfileSummary` | Demo |
| 22 | Privacy & data management | `ACC-04`; trip deletion uses existing `DELETE /api/trips/{trip_id}` with confirmation | API for trip deletion; Demo for memory/location toggles |
| 23 | Mark slot completed | Slot action `Đã tham quan` | API (`/completed-slots`) |
| 24 | Trip alerts | Alert row on itinerary + `NOTI-01` list, resolve, link to incident (demo) | API (`/alerts`, `/resolve`) |
| 25 | Post-trip summary | Summary screen with `is_stale` banner | API (`/summary`) |
| 26 | Confirm saving a preference from chat | Inline suggestion card in chat | Demo |
| 27 | Step-by-step assistant progress | Narration uses API `progress`; review and incident reuse the `PlanGeneratingScreen` step pattern | API for narration; Demo for incident |

Every surface handles loading, empty, validation_error, unauthorized, conflict and unavailable per `apps/mobile/AGENTS.md`. When an existing endpoint returns an error or empty data (for example no review has been run), the surface shows that state truthfully; it never falls back to demo data. A row is functionally complete only when its API, integration test and evidence exist; Demo and Ẩn rows stay open in the plan.

### Demo policy

- Fixtures live in the consuming feature folder, named `*.demo.ts`, typed separately from generated API types so they cannot be passed where real responses are expected.
- A single module `src/features/demo/demoSurfaces.ts` exports the enabled flag and the list of demo surfaces; hidden-by-default surfaces check it.
- Every demo screen shows a persistent `Demo` badge in its header and the line `Dữ liệu minh hoạ, chưa kết nối máy chủ`. Demo parts inside a screen with real data carry the badge on the demo part.
- The booking demo never shows a confirmation without a simulated approval step bound to the displayed price, mirroring the real contract.
- Fixtures contain no exact coordinates, personal data, approval tokens, real prices or copied corpus text; POI references use IDs and names from the live catalog.

## Existing defects to fix

Found in review; fix during step 1 with focused tests.

- `src/features/profile/ProfileScreen.tsx`
  - The `locale` field is labeled `Địa chỉ` while its placeholder asks for `vi` or `en`; rename to `Ngôn ngữ` and use a two-option picker (same `locale` field and values).
  - `Quyền riêng tư & Quản lý dữ liệu` has an empty `onPress`; route it to the privacy screen (item 22).
  - Remove the disabled `Đổi ảnh (chưa khả dụng)` button and its hint; show nothing until avatar upload exists.
  - `Tài khoản` appears as both navigation title and page title; keep one.
  - The preference editor exposes raw keys and `JSON.stringify` output; show human labels and string chips only.
- `src/features/conversation/AgentSessionsScreen.tsx`
  - `create` and `archive` have no error handling; show inline errors and keep list state.
  - Archive needs an undo snackbar (preferred) or confirmation.
  - The archive `Pressable` is nested inside the card `Pressable`; separate the touch targets.
  - All errors collapse into `unavailable`; map the full state set.
  - `Hội thoại` navigation title duplicates `Hành trình cùng AI`; keep one heading.
- `src/features/conversation/AgentSessionDetailScreen.tsx`
  - The composer scrolls away with messages; pin it at the bottom with keyboard avoidance.
  - Add message timestamps and the local no-reply system line.
  - The back button needs `hitSlop` and a token color.
- Small text: raise the 33 `fontSize` 9–11 entries to the typography minimum (tab labels excepted).

## Image and performance behavior

- Use verified image URLs from the API only; preserve attribution and license on detail.
- Fixed aspect-ratio containers with loading and error placeholders; no layout shift.
- List thumbnails use reduced-width URLs; galleries and full-size images load on detail only.
- Use React Native `Image` (or an already-installed Expo image API); no new image package.

## Verification and documentation

Code and contract:

- Component tests: token guard (no hex outside `src/theme/`), Home trip-state mapping, guide list states (including one destination failing), client-side search/filter, text-first card without image, gallery only with more than one image, narration panel states (`completed`, `insufficient_evidence`, `provider_unavailable`, progress), shared POI detail sections per entry point, trip assistant Back behavior and in-memory session reuse, demo badge on every demo surface, truthful empty/error states on API-backed surfaces, and each defect fix above.
- Wrapper tests for the new `tourGuideApi.ts` methods (reviews, alerts, resolve, summary, completed slots) using existing generated types.
- Run backend format/lint/type/unit/integration checks, then `bun run lint`, `bun run typecheck`, `bun run api:check-generated` (expected: no drift), `bun run test`, and `bun run test:integration` for the newly wired endpoints.

Visual and accessibility acceptance:

- Before/after screenshots of each refined screen at 360, 390 and 430 px widths, stored as evidence in the plan.
- All text/background pairs meet WCAG AA, verified against the token table.
- 130 % font scale on Home, itinerary, guide detail and chat without clipping or overlap.
- Every icon-only control has an accessibility label and a 48 px target.

Documentation:

- Update `docs/design/interface.md` (five-tab order, `Cẩm nang` screens in `GuideTab`, `TripAssistant` in the Plan stack, demo surfaces).
- Update `docs/plans/chuc_nang_con_thieu_14-11-2026.md` with mapped surfaces, source (API/Demo/Ẩn) and evidence paths; do not tick items until verified.
- Keep the pre-existing unrelated change in `docs/product/ownership.md` untouched.

## Deferred capabilities

Not part of this spec. Each item needs its own backend-first spec before the matching Demo/Ẩn surface becomes real:

- Incident/resume API (items 5–9), memory and consent API (17–21, 26), privacy toggles (22), trace viewer API (16).

Mock booking APIs (item 11) already exist under PS2.3.5. Connecting the Demo/Ẩn mobile booking surface to those APIs belongs to PS2.3.6–PS2.3.7.

## Open decisions left to implementation

- Thumbnail width per breakpoint after measuring at 360–430 px.
- Whether `Cẩm nang` on Home is a horizontal section or a single entry row, chosen after rendering with the trip resume card.
- Exact wording of the fixed introductory narration question, after checking narration answers for both languages.
- Elevation values for the assistant button, chosen from existing theme primitives.
