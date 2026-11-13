# Planning Map, Routing, Weather & Real-Time AI Progress Architecture

- **Status:** `Accepted`
- **Date:** `2026-11-13`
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
- **Real-Time AI Transparency:** Mobile waiting screen must reflect actual backend LangGraph node execution (`gather_facts` → `draft_itinerary` → `enrich_slots` → `validate_draft`, rounds `1..4`) without exposing internal code identifiers.
- **Security & Secret Hygiene:** Server API keys (`GOOGLE_MAPS_API_KEY`, `ORS_API_KEY`) must remain on FastAPI; `EXPO_PUBLIC_GOOGLE_MAPS_API_KEY` is used strictly for the client Maps JS embed and never committed.

## 3. Considered Options

### Decision Area A — Map Library & Routing Engine

1. **Option A1 (Chosen): Google Maps JS API (WebView/iframe) + Backend Google Routes API (with `travel_matrix.json` & `ORS_API_KEY` fallback)**
   - *Good:* Works immediately in Expo Go, iOS/Android, and Web/Playwright without native binary rebuild (`expo prebuild`); provides genuine Google Standard, Satellite, and Live Traffic (`TrafficLayer`); Google Routes API (`routes.googleapis.com/directions/v2:computeRoutes`) computes complete road polylines, duration, and distance across all POI pairs.
   - *Bad:* Requires `GOOGLE_MAPS_API_KEY` (backend) and `EXPO_PUBLIC_GOOGLE_MAPS_API_KEY` (mobile); slight WebView memory overhead compared to native map views.
2. **Option A2 (Rejected): `react-native-maps` (`PROVIDER_GOOGLE` native) + Web Google Maps JS**
   - *Rejected because:* Requires Expo Development Build (`expo prebuild` / EAS build), cannot run custom Google Maps native config in stock Expo Go, and still requires a separate Web implementation.
3. **Option A3 (Rejected): Keep Leaflet 1.9.4 + OSM tiles**
   - *Rejected because:* OSM tiles lack real-time live traffic data and public OSM tile servers throttle WebView requests.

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

Chosen options: **Google Maps JS API + Backend Google Routes API (with ORS/cache fallback)**, **Open-Meteo `DayWeatherDTO`**, and **Async Run + Fast Polling**, approved by Human Partner at Gate 1 (2026-11-13) because they satisfy complete route/distance reliability, real-time live traffic, zero-rebuild Expo Go + Web E2E parity, and reliable mobile progress tracking.

### Consequences
- **Good:** Guarantees road polylines & distances across all transport modes, enables real daily weather display, and provides live AI step status.
- **Bad:** Requires configuring `GOOGLE_MAPS_API_KEY` (backend) and `EXPO_PUBLIC_GOOGLE_MAPS_API_KEY` (mobile) in local `.env` for live Google Maps/Routes calls (tests and unconfigured environments fall back cleanly without crashing).

## 5. Architectural Invariants (Verifiable Constraints)

- All routing calculations (polylines, duration, distance) MUST pass through FastAPI (`GOOGLE_MAPS_API_KEY` / `ORS_API_KEY` / `travel_matrix.json`); server keys MUST NEVER be exposed to mobile.
- Every `SlotDTO` MUST support `travel_distance_m_from_prev: int | None` across all transport modes (`foot-walking`, `driving-car`), never coercing unverified distances or costs to `0`.
- `PlanGeneratingScreen` MUST NOT display internal LangGraph node identifiers (`gather_facts`, `draft_itinerary`, `enrich_slots`, `validate_draft`) in user-facing text and MUST update steps from backend run polling.
- Tapping any map pin MUST open `PoiDetailSheet`; `PoiDetailSheet` MUST provide a Google Maps external link; `ViolationBanner` MUST be placed at the bottom of `ItineraryResultScreen` and default to collapsed; OSM/ORS attribution line is removed from UI.
