# TourGuide UI/UX + Dictionary — verification evidence

Date: 2026-11-18  
Branch: `fix/enhance-ui-ux`  
Plan: `docs/superpowers/plans/2026-11-18-tourguide-ui-ux-dictionary-backend-plan.md`

## Delivered scope

- Five-tab native navigation: Khám phá, Hội thoại, Cẩm nang, Kế hoạch, Hồ sơ.
- Read-only Guide backend for Đà Lạt and Nha Trang, backed by destination manifests and corpus markdown.
- Guide list/detail flow with VI/EN toggle, search, filters, gallery, verified-image fallback and compact unavailable states.
- Trip-scoped assistant sessions/messages with session reuse, new-session action and trip context preserved.
- Itinerary assistant entry points, compact status/warning surfaces and the 27-item missing-function coverage catalog.
- Booking remains hidden because no approved booking API exists; demo-only capabilities are explicitly labeled.

## Automated verification

| Check | Result |
|---|---|
| Backend format (`ruff format --check`) | Pass — 318 files |
| Backend lint (`ruff check`) | Pass |
| Backend types (`mypy --explicit-package-bases src`) | Pass — 222 files |
| Focused backend suite | Pass — 60 tests |
| Trip Assistant isolation integration | Test collected — 1 skipped by the repository provider-path guard |
| Mobile lint | Pass |
| Mobile typecheck | Pass |
| Generated API drift | Pass — `bun run api:check-generated` |
| Mobile Jest suite | Pass — 43 suites, 321 tests |
| Mobile integration suite | Pass — 5 tests, 18 expectations |
| Secret scan | Pass |

The full `./scripts/run-ci.sh` legacy unit list was not reported as green: after the secret, format, lint and mypy gates passed, the long legacy list emitted an observed `F` and was manually interrupted after the user requested a faster completion. The dedicated Trip Assistant isolation test is currently skipped by its own provider-path guard. These are kept as follow-up caveats rather than hidden behind a success claim.

## Visual smoke evidence

Captured on the native Expo app with emulator `127.0.0.1:6555` at `570x1230`:

- `/tmp/tourguide-current.png` — modern blue Home hero, priority trip and five-tab bar.
- `/tmp/tourguide-guide-final.png` — Guide loaded for both cities, category chips, image fallback and compact verification copy.
- `/tmp/tourguide-plan.png` — trip list with Đà Lạt plan card.
- `/tmp/tourguide-itinerary.png` — itinerary with compact warning and `Hỏi AI` entry.
- `/tmp/tourguide-assistant.png` — trip-context assistant, session action and truthful provider-unavailable state.
- `/tmp/tourguide-home-360-fixed.png`, `/tmp/tourguide-home-390-fixed.png`, `/tmp/tourguide-home-430-fixed.png` — narrow-width Home smoke checks after the responsive header fix.
- `/tmp/tourguide-itinerary-360-fixed.png` — narrow-width itinerary smoke check after compact date-range formatting.
- `/tmp/tourguide-fontscale-130-home.png` — native font-scale 130% readability smoke check on the authenticated shell/login surface.

These screenshots are local verification artifacts and are intentionally not committed as product assets.

Responsive smoke checks found and fixed two real presentation issues: Home section links could run outside the viewport below 390px, and itinerary dates could wrap into multiple lines in the header. A later Expo Go resize/reload attempt emitted the development-only `GO_BACK` warning while resetting navigation; it was dismissed and is not a production API or data failure. The required feature screens were therefore verified at the stable 570px emulator viewport, with narrow-width checks focused on Home and itinerary layout.

## UX and safety checks

- Unverified/unavailable states use small inline orange text rather than large warning borders.
- Duplicate status labels were removed where the surrounding copy already communicates the state.
- Primary interactive controls retain native touch targets of at least 48dp where applicable.
- The app does not fabricate provider answers, opening hours, prices or booking availability.
- Guide list requests respect the backend `limit <= 50` contract.
- The unrelated user change in `docs/product/ownership.md` was preserved and not staged.

