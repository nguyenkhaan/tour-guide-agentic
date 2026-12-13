# Mobile Agent Guide

Applies to `apps/mobile/`. Extends the root `AGENTS.md`; every rule there still applies.

## 1. Layout

```text
apps/mobile/
├── App.tsx                      # app root: navigation, theme, error boundary
├── app.json                     # Expo configuration
├── package.json, bun.lock       # Bun 1.3.14 dependencies (locked); scripts in Commands
├── openapi.json                 # exported FastAPI contract (generated, never edit)
├── .env.example                 # EXPO_PUBLIC_API_BASE_URL only
├── SECURITY.md                  # dependency audit record and allowed exceptions
├── e2e/                         # Playwright web E2E specs (mobile 390x844 & tablet 768x1024)
├── scripts/                     # API contract check and self-cleaning E2E runner
├── src/
│   ├── api/
│   │   ├── generated/           # schema.ts generated from openapi.json — never edit by hand
│   │   └── client/              # handwritten HTTP layer: http.ts (base URL, auth header, timeout),
│   │                            #   errors.ts (ApiErrorKind), tourGuideApi.ts (typed endpoint wrappers)
│   ├── config/environment.ts    # API URL and optional public Google Maps JS key (OSM without it)
│   ├── features/<feature>/      # one folder per screen/flow (e.g. status/StatusScreen.tsx)
│   ├── components/              # shared UI (ErrorBoundary)
│   └── theme/                   # design tokens and theme
└── tests/                       # Jest component tests (*.test.tsx) and Bun integration tests (*.integration.bun.test.ts)
```

## 2. Rules

**Backend contract**
- Every screen talks to FastAPI only through `src/api/client/` wrappers built on the generated types in `src/api/generated/schema.ts`. Do not hand-write request/response types that the OpenAPI contract already defines, and do not keep a parallel adapter response shape.
- Backend first: if an endpoint or field is missing, add it in `apps/backend` (DTO, route, tests), then run `bun run api:generate`. Never call a model, LangGraph workflow, provider, Supabase or Qdrant from the app.

**Secrets and identity**
- The app holds no secrets. `.env` contains `EXPO_PUBLIC_API_BASE_URL` and optionally `EXPO_PUBLIC_GOOGLE_MAPS_API_KEY` for Maps JS and `EXPO_PUBLIC_CARTO_MAPS_API_KEY` for Voyager; anything prefixed `EXPO_PUBLIC_` is bundled into the app and is public. Without a Google client key, maps use bundled Leaflet with CARTO Voyager when its public key is configured, otherwise OSM; attribution remains visible. Server `GOOGLE_MAPS_API_KEY` and `ORS_API_KEY` never enter mobile.
- Keep access/refresh tokens in memory only: no AsyncStorage, files, logs or `.env`. Never send `user_id` or ownership fields; the backend derives identity from the JWT.

**UI states and data**
- Every screen that loads data handles `loading`, `success`, `empty`, `validation_error`, `unauthorized`, `conflict` and `unavailable`. Map errors through `src/api/client/` only: `errorKindForStatus` gives 401 → `unauthorized`, 409 → `conflict`, 422 → `validation_error`, 503 → `unavailable`, other 5xx → `server`; timeouts (10 s default) and network failures → `unavailable`. Never show a raw response body to the user.
- Render `null` prices, hours, routes or warnings as explicitly unverified/unavailable; never fill in a default value. Show validator violations and reviewer findings the backend returns instead of hiding them.
- Location needs explicit consent; send only what the API contract asks for and never persist exact coordinates.
- Booking confirm/cancel always shows the held price and policy and sends the backend-issued approval; the app never confirms on its own.

**Dependencies**
- Use `bun` only (no npm/yarn/Node.js scripts). Keep Expo SDK-compatible versions; do not add overrides that break Expo's dependency graph (see `SECURITY.md`).

## 3. Commands

Run from `apps/mobile/`. The backend must be running for integration tests and for the app to reach real data (`cd ../backend && uv run python main.py`, port 4000).

| Purpose | Command |
| --- | --- |
| Install | `bun install --frozen-lockfile` |
| Lint (check / fix) | `bun run lint` · `bun run lint:fix` |
| Type check | `bun run typecheck` |
| Regenerate OpenAPI + types | `bun run api:generate` |
| Fail on contract drift (CI) | `bun run api:check-generated` |
| Component tests (Jest) | `bun run test` |
| Integration tests (starts FastAPI locally) | `bun run test:integration` |
| Web E2E tests (Playwright, starts Expo web) | `bun run test:e2e` |
| Narration HTTP/PostgreSQL E2E (requires isolated test database) | `bun run test:e2e:narration` |
| Start Expo / Android / iOS / web | `bun run start` · `bun run android` · `bun run ios` · `bun run web` |

Before claiming completion run lint, typecheck, `api:check-generated` and `test`; run `test:integration` when an API call changes.

**Web E2E & Worktree Notes**
- On Windows the Bun E2E launcher selects Git Bash directly; it must not use the WSL `bash.exe` launcher. Shell scripts use LF through `.gitattributes`. Playwright detects the Windows headless cache or installed Chrome; `PW_CHROMIUM_EXECUTABLE` overrides detection.
- Do not symlink `apps/mobile/node_modules` from another worktree: Metro resolves `expo/AppEntry.js` via symlink realpath and will bundle the wrong branch's code. Run `bun install --frozen-lockfile` inside the worktree instead.
- Run Playwright E2E via `bun run test:e2e` (or `bun run test:e2e -- e2e/<spec>.spec.ts`), using `EXPO_WEB_PORT` (default `8092`) and `PIPELINE_SCREENSHOT_DIR` as needed; `e2e/playwright.config.ts` targets Mobile (`390x844`) and Tablet (`768x1024`) only and auto-detects cached Chromium (`PW_CHROMIUM_EXECUTABLE` overrides).
- Check `src/api/client/errors.ts` for exact `ApiErrorKind` mappings when authoring negative UI tests, and match current screen `testID`s when mocking login/navigation in `e2e/*.spec.ts`.
