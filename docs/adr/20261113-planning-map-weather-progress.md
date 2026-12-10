# Planning Map, Routing, Weather & Real-Time AI Progress Architecture

- **Status:** `Accepted`
- **Date:** `2026-11-13`
- **Amendment (2026-11-13):** User approved restoring Leaflet + OSM because the team cannot obtain a Google Maps key. The map provider choice below supersedes the initial Google-only UI decision; weather, routing, database and polling contracts stay unchanged.
- **Related Spec:** `.pipeline/planning-refactor-p1-backend/spec.md` (PR / Feature: `planning-ux-map-refactor`)
- **Supersedes:** `NONE` (Updates `docs/product/decisions.md` D-06 & D-21)

---

## 1. Context and Problem Statement

The handed-over `feat-ps2-1-5-frontend-timeline-map` implementation exhibits three architectural gaps that degrade user experience and data reliability in the planning flow:
1. **Map & Routing Reliability:** Leaflet-in-WebView combined with an incomplete `openrouteservice` pre-cached matrix (`32/870` pairs in `da-lat`, `24/870` in `nha-trang`) leaves routes unrendered whenever legs are unverified or throttled, omits distance for non-walking modes (`SlotDTO` only had `walking_distance_m_from_prev`), and lacks a real live traffic layer.
2. **Weather Forecast Visibility:** Backend `WeatherForecastTool` retrieves `Open-Meteo` hourly data, yet `ItineraryResponse` dropped all forecast values and sent only `weather_status: "available" | "unavailable"`.
3. **Synchronous Planning Wait UX:** `POST /api/trips/{trip_id}/itinerary` blocked synchronously while `PlanGeneratingScreen` simulated step transitions with a client-side `setInterval`.

## 2. Decision Drivers

- **Route & Distance Completeness:** Every consecutive POI leg on a day itinerary must reliably display road-following polylines, travel time, and distance across walking, motorbike, car, and bus modes (or explicit `unavailable` only on genuine provider outage).
- **Cross-Platform Mobile + Web Verification:** Must run cleanly on Expo Go / iOS / Android AND Web Preview / Playwright Mobile (`390x844`) & Tablet (`768x1024`) viewports without requiring native binary rebuilds.
- **Real-Time AI Transparency:** Mobile waiting screen must reflect actual backend LangGraph node execution (`gather_facts` → `draft_itinerary` → `enrich_slots` → `validate_draft`, rounds `1..4`, then the UC-06 reviewer step `review_draft` with `review_round` `1..2`; a reviewer-requested revision resets the planner steps to `pending` and re-runs them with live progress) without exposing internal code identifiers.
- **Security & Secret Hygiene:** Server API keys (`GOOGLE_MAPS_API_KEY`, `ORS_API_KEY`) must remain on FastAPI; `EXPO_PUBLIC_GOOGLE_MAPS_API_KEY` is used strictly for the client Maps JS embed and never committed.

## 3. Considered Options

### Decision Area A — Map Library & Routing Engine

1. **Option A1 (Optional when configured): Google Maps JS API (WebView/iframe) + Backend Google Routes API (with `travel_matrix.json` & `ORS_API_KEY` fallback)**
   - *Good:* Works immediately in Expo Go, iOS/Android, and Web/Playwright without native binary rebuild (`expo prebuild`); provides genuine Google Standard, Satellite, and Live Traffic (`TrafficLayer`); Google Routes API (`routes.googleapis.com/directions/v2:computeRoutes`) computes complete road polylines, duration, and distance across all POI pairs.
   - *Bad:* Requires `GOOGLE_MAPS_API_KEY` (backend) and `EXPO_PUBLIC_GOOGLE_MAPS_API_KEY` (mobile); slight WebView memory overhead compared to native map views.
2. **Option A2 (Rejected): `react-native-maps` (`PROVIDER_GOOGLE` native) + Web Google Maps JS**
   - *Rejected because:* Requires Expo Development Build (`expo prebuild` / EAS build), cannot run custom Google Maps native config in stock Expo Go, and still requires a separate Web implementation.
3. **Option A3 (Chosen without a Google client key): Leaflet 1.9.4 + OSM tiles**
   - Uses the existing bundled Leaflet assets in WebView/iframe; no new dependency or Google key is needed. The map retains POI selection, zoom, fit, fullscreen and backend road geometry. Existing satellite imagery uses Esri World Imagery with attribution. Live traffic is disabled with an explicit unavailable description; it is not approximated by a different tile style.
   - OSM copyright attribution is visible and linked. Native WebView identifies the app and keeps HTTP caching enabled; web iframe inherits the host origin and allows the normal Referer. No tile prefetch/bulk downloads. Public tiles are best-effort; tile failures show a message and a user-triggered retry while keeping markers and routes. Follow the [OSM tile policy](https://operations.osmfoundation.org/policies/tiles/) before broader deployment.

### Decision Area B — Weather Forecast Source & UI

1. **Option B1 (Chosen): Extend Backend `Open-Meteo` DTO (`DayWeatherDTO`) + Mobile Weather Forecast Card**
   - *Good:* Zero new API key, preserves `docs/product/decisions.md` D-06 and `/mock/weather/forecast` fault-injection tests, exposes min/max temperature, precipitation, and WMO weather condition codes up to 15 days.
   - *Bad:* Limited to 15-day forecast horizon (`out_of_window` beyond 15 days).
2. **Option B2 (Rejected): Third-party Weather API (WeatherAPI.com / OpenWeatherMap)**
   - *Rejected because:* Unnecessary extra key management when Open-Meteo already fulfills all required daily metrics.

### Decision Area C — Real-Time AI Progress Transport

1. **Option C1 (Chosen): Async Run Endpoint + Fast Polling (`POST .../itinerary/runs` + `GET .../itinerary/runs/{run_id}` + `POST .../cancel`)**
   - *Good:* 100% compatible with React Native Hermes `fetch`, iOS/Android, Web, and unit/integration tests; immune to mobile HTTP chunk buffering issues; clean idempotent cancellation.
   - *Bad:* ~800ms polling cadence between step updates (negligible for multi-second LLM/tool execution).
2. **Option C2 (Rejected): Server-Sent Events (`POST .../itinerary/stream`)**
   - *Rejected because:* Standard React Native `fetch` lacks reliable incremental `ReadableStream` chunking across Android/iOS without XHR workarounds.

## 4. Decision Outcome

Chosen options after the user-approved amendment: **Leaflet + OSM when `EXPO_PUBLIC_GOOGLE_MAPS_API_KEY` is absent; optional Google Maps JS when configured**, **unchanged server routing (Google Routes, then ORS, then valid matrix cache)**, **Open-Meteo `DayWeatherDTO`**, and **Async Run + Fast Polling**. No database migration or backend API change is needed for restoring the renderer.

### Consequences
- **Good:** A real street map works without Google credentials; existing weather, progress and review features are preserved.
- **Limitations:** OSM tiles and Esri imagery need network access. For fresh verified road polylines, duration and distance without Google, configure `ORS_API_KEY` only in the backend. Without a working provider or unexpired matrix, keep travel data unverified; do not invent metrics or road geometry. Google live traffic remains available only with a configured Google client key.

## 5. Architectural Invariants (Verifiable Constraints)

- All routing calculations (polylines, duration, distance) MUST pass through FastAPI (`GOOGLE_MAPS_API_KEY` / `ORS_API_KEY` / `travel_matrix.json`); server keys MUST NEVER be exposed to mobile.
- Every `SlotDTO` MUST support `travel_distance_m_from_prev: int | None` across all transport modes (`foot-walking`, `driving-car`), never coercing unverified distances or costs to `0`.
- `PlanGeneratingScreen` MUST NOT display internal LangGraph node identifiers (`gather_facts`, `draft_itinerary`, `enrich_slots`, `validate_draft`, `review_draft`) in user-facing text and MUST update steps from backend run polling, including the reviewer and revision phases after the planner finishes.
- Itinerary runs (`POST .../itinerary/runs` and `.../itinerary/replan/runs`) allow one running run per trip: a second start returns `409` `An itinerary run is already in progress for this trip` before any memory read or trip write; more than 2 running runs per user or 32 per process returns `503`. Cancelled or finished runs never block a new start. Leaving `PlanGeneratingScreen` by any route cancels its server run and releases the client planning lock.
- Tapping any map pin MUST open `PoiDetailSheet`; its external Google Maps link remains a normal URL and does not require an API key. `ViolationBanner` stays at the bottom of `ItineraryResultScreen` and defaults to collapsed. OSM and imagery attribution MUST be visible on their maps; route source and verification time come from backend metadata rather than a hard-coded Google label.
