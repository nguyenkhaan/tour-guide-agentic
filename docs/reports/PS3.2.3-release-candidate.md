# PS3.2.3 / Issue #70 — Release evidence, 2026-12-01

**Current decision: PENDING REVERIFICATION — Issue #70 remains open.** The user has authorized committing and pushing after the follow-up checks. Accepted code commit is still unassigned. The prior passing gate below ran against a 904-file working-tree snapshot based on `ef7d1958b7a05afb6cbfeb7ed479ef36bc4c18a4`; its fingerprint and counts are historical and do not attest to the new tests.

## PR #143 review follow-up — code snapshot `cd47238`

The review fixes and merge with `dev` (`2f4e2e6`) are pushed. The reviewer repair now passes the reviewed itinerary to the planner so `previous_slots` resolves the actual `slot_ref`; the MinIO URL expiry test allows ten seconds for its first read and polls until a bounded deadline. Both merge conflicts were resolved without dropping either test's assertions/imports. GitHub reported `MERGEABLE` / `CLEAN` after the push, with no configured PR checks.

Focused planner/reviewer tests: **27 passed** on this code snapshot. The local environment lacks the `langchain` package, so this run replaced only its unused provider-factory import with a test-process stub; the planner used its existing fake model and the real graph code. Ruff lint/format, Python syntax, Bun test-file bundling and `git diff --check` passed. This is focused regression evidence, not a substitute for unchanged `./scripts/run-ci.sh --all`, live MinIO/PostgreSQL or generated contract regeneration. Criterion 7 remains pending until those gates pass against an accepted commit. Current normalized source hashes are recorded under `pr143_review_reverification` in the machine-readable evidence; historical counts and hashes below remain unchanged.

## Follow-up verification — 2026-12-01

| Check | Result |
| --- | --- |
| CI unit module inventory | 93/93 module files listed; five missing modules added |
| Targeted offline regression | 88 tests passed before the additional Memory Proposal unit assertions |
| Memory Proposal owner GET | 26 unit tests passed after adding HTTP 200, response equality, no durable write and HTTP 401 assertions; PostgreSQL integration assertions added, execution blocked |
| Destinations and POIs | Integration assertions added for both destinations, manifest/corpus parity and HTTP 404/422; PostgreSQL execution blocked |
| Weather and route-paths | 2 ASGI integration tests passed with controlled provider responses; weather success/timeout/out-of-window and route geometry/timeout/cross-destination rejection |
| Backend Ruff | Format check 401 files and lint passed |
| Offline CI replay | PASS, exit 0, using the existing workspace UV cache and Bun 1.3.14; 1,068 backend unit tests, mypy 263 source files, mobile typecheck/lint/generated parity, 511 Jest tests in 63 suites |
| Full CI | Exit 2: secret scan passed; UV cache lock failed with Windows access denied (os error 5) |
| PostgreSQL integration attempt | Setup failed with `PermissionError: [WinError 5] Access is denied`; escalated retry was not executed because automatic approval review hit its usage limit |
| Release commit, push, PR and issue closure | Pending fresh passing full CI and accepted commit identity |

## Prior passing snapshot (historical)

| Check | Executed result |
| --- | --- |
| Unchanged `./scripts/run-ci.sh --all` | PASS, exit 0; Bun 1.3.14, existing live planner opt-in enabled |
| Secrets, Ruff, mypy | PASS; 400 Python files formatted, 263 source files typechecked |
| Backend offline | 1039 PASS |
| Backend integration | 132 PASS, 931.01s, zero skips/expected failures |
| Mobile typecheck/lint/generated parity | PASS; generated artifact content matches HEAD |
| Jest | 511 PASS / 63 suites |
| Bun client/contract integration | 7 PASS, including LF/CRLF, actual drift and missing-file regression |
| Controlled Playwright | 38 PASS; mobile 390×844 and tablet 768×1024, strict reporter, no skips/failed attempts |
| Separate live narration Playwright | 2 PASS; actual embeddings/Qdrant/generation/checker/PostgreSQL, both VI/EN |
| Live media | All 8 MinIO/PostgreSQL cases PASS inside the integration gate |

Machine-readable versions, hashes and counts: [release evidence](PS3.2.3-release-evidence.json). Source fingerprint: `7a4808bb504558c9e3c655f6eb9ba285b063452eb849443c6d81917bacb35a2b`. API/build versions are `0.1.0` / `0.1.0`; per-destination manifests and lockfiles are hashed in that artifact. Private model/provider values are represented only by the unchanged configuration fingerprint; no provider/model, threshold, retry limit, public API/schema or retention policy was changed.

## Fixed defects and approved missing evidence

- Remove the duplicate model import; normalize generated-checker comparisons and declare LF attributes. The checker still rejects real content drift and missing artifacts.
- Repair obsolete integration fixtures: planning-purpose argument, explicit fixture lodging choice, reviewer schema, current response fields, draft-to-confirm transition and cursor shape. Cold-cache weather tests assert the injected provider is called.
- Fix fixed-calendar test time and hidden/retained navigation-stack selectors. The six-UC journey includes both destinations, memory applied to the next trip, incident resume and account A/B trip/memory/trace UI isolation.
- Clarify lodging opt-out and both opening/closing bounds in planner repair instructions. A regression reproduced lost slot identity after an invalid stop is dropped: `previous_slots` now supplies only actual POI/day/time/role, without notes, coordinates or owner identity. The regression failed before the fix; 85 related planner/lodging/review/edit/memory tests then passed. The live gate returned HTTP 200, validation `warning`, 1 planner round(s), zero error violations.
- User-approved evidence additions cover companion real graph/persistence/replay/cancel/provider failure, actual Guide corpus, suggestions real graph/PostgreSQL, refresh-hold HTTP, trip title/completed slots, sync/async replan/cancel, and media HTTP DELETE/URL expiry/rollback. No new product endpoint or schema was added.
- Restore existing Docker/MinIO test storage after it stopped. Storage tests protect signed URLs from INFO logging; completed task logs are URL-redacted and HTTP observations retain only operation templates/statuses/test identities.

## Shared Supabase and persisted audit

Read-only [0011 verification](PS3.2.3-shared-0011-2026-12-01.json) confirms the migration ledger, reset table, revocation marker and RLS. [Catalog evidence](PS3.2.3-schema-detail-2026-12-01.json) finds 20/20 tables and matching columns/types/nullability, reviewed equivalent defaults, 20 primary keys, 24 foreign keys and 7 unique keys. All named model checks/indexes are present; name matching alone is not claimed as semantic equality.

[Permissions/retention evidence](PS3.2.3-shared-permissions-retention-2026-12-01.json) finds no effective Data API table/column privileges, no PUBLIC table grants, the exact approved 0006 purge body and active daily cron. The integration suite separately compares the 18-table shared baseline against disposable migration replay and tests 0011 down/re-up, preserving rows and refusing unsafe reset rollback. No shared public migration or media purge was performed.

[Fault/permission/audit ledger](PS3.2.3-fault-permission-audit-2026-12-01.md) maps all seven dependency faults and approved role operations to assertions. The community/operations integration compares persisted audit actor, subject, action, resource, metadata, outcome and timestamp; it also checks audit filtering/pagination. This does not claim denied requests create audit rows.

## PS3.2.3 — all 13 criteria

| # | Criterion | Evidence / result |
| --- | --- | --- |
| 1 | Generated contract committed, no drift | PASS: regeneration/parity and generated content at HEAD |
| 2 | Six linked UCs on one identity | PASS: real HTTP/PostgreSQL two-city journey and controlled browser journey |
| 3 | Both destinations, new trip on switch | PASS: separate trip IDs, destination-bound data and next-trip memory |
| 4 | A/B trip, memory and trace | PASS: direct owner/destination denial and actual account-switch UI |
| 5 | Seven dependency faults with safe UI | PASS: model, embeddings, Qdrant, database, weather, routing and mock booking; see fault ledger |
| 6 | Changed-price consent, retry/resume, one effect | PASS: renewed price approval, separate cancel consent, rollback and lost-response replay |
| 7 | API/data/build version and accepted commit | PENDING: historical versions/hashes recorded; fresh gate and accepted commit required |
| 8 | Foundation identity lifecycle | PASS: register/login/profile/conversations/trips; stateless logout and reset refresh-revocation semantics |
| 9 | Community/operations roles and audit | PASS: HTTP/PostgreSQL role matrix and exact persisted audit comparison |
| 10 | All approved tables mapped | PASS: [20-table inventory](PS3.2.3-schema-coverage.md), 18 baseline plus two approved extensions |
| 11 | Every approved operation linked | PASS: [97-operation inventory](PS3.2.3-api-coverage.md), [executed HTTP ledger](PS3.2.3-api-runtime-2026-12-01.json); unit/integration layers distinguished |
| 12 | Shared schema/retention and isolated lifecycle | PASS: read-only shared metadata/permissions/retention plus disposable up/down/re-up |
| 13 | Actual media binary safety | PASS: live round-trip, HTTP delete, owner isolation, URL expiry while object remains, compensation after database failure |

## Failed and superseded attempts

Earlier runs exposed obsolete fixtures, warm-cache interference, unavailable Docker storage and calendar/navigation selectors; none of their failures or skips were accepted. The first successful full gate (1,038 offline / 131 integration / 38 controlled browser) predates suggestions and slot-reference context. A later run stopped after a live planner FAIL before its suite finished; its final response body was not retained. Subsequent diagnostics and the failing slot-reference regression informed the repair-context fix. [Machine evidence](PS3.2.3-release-evidence.json) identifies the relevant historical logs and the final accepted run separately.

## Limits and replay

Run the unchanged full command with Bun 1.3.14 first on PATH, `RUN_LIVE_LLM_TESTS=1`, existing `AGENT_*`, isolated test database and MinIO available. No skip/expected failure/empty suite is accepted. Live narration runs separately by selecting the existing `LIVE Gemini` tests; [redacted live traces](PS3.2.3-live-narration-traces-2026-12-01.json) retain both language results and retrieval/generation/checker nodes.

Controlled faults prove failure handling. A passing live smoke does not establish aggregate model quality or eliminate every stochastic model failure. The planner smoke covers explicit no-lodging planning. Full quality metrics and native-device/build acceptance remain PS3.2.4 and PS3.2.5 respectively. Source-changing work requires fresh evidence.
