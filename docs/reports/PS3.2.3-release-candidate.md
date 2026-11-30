# PS3.2.3 / Issue #70 — Working-tree verification, 2026-11-29

**Decision: NO-GO.** This report verifies changes on top of `6db8f7f7f24278e4f8afa4d6ca96336ec2a3140d`. Existing uncommitted work was preserved. It is not evidence for a clean release commit. Machine-readable versions, hashes, results and blockers are in [release-evidence.json](PS3.2.3-release-evidence.json).

## Initial execution — 2026-11-28

- Added a six-UC API journey using one real registration/JWT across both destinations: intake, planning with three reviewers, VI/EN corpus citations, incident report/resume/choose, explicit memory confirmation and another trip that applies the memory. Switching destination leaves the earlier itinerary intact. Controlled model/retrieval responses exercise real workflows, validation, HTTP routes and PostgreSQL; they do not measure live model quality or prove the complete mobile journey.
- Added foundation HTTP coverage for registration/login/profile/conversation/messages/trips/refresh/logout. D-18 logout remains stateless: issued tokens remain valid. D-28 password reset rejects old refresh tokens, consumes the challenge, rejects the old password and permits a new login/refresh.
- Reproduced password-reset insertion failure under the isolated DB role. Migration 0011 enables RLS, while test setup granted table privileges without a policy. Added an idempotent policy only for `app_test_role` on `integration_test.password_reset_challenges`. No production RLS, role permissions or public migration was changed.
- Added migration lifecycle coverage in a disposable schema within a transaction that is rolled back. Replays application migrations, exercises 0011 down/re-up, preserves a synthetic user/trip, rejects downgrade after a password-reset marker and verifies the disposable schema is gone.
- Added mandatory unittest and Playwright result checks. Skips, expected failures, empty selections and failed attempts cannot certify the respective gate. `run-ci.sh --all` now requires the pinned Bun and generated artifacts at HEAD, runs strict DB integration and runs the controlled Playwright suite. Live narration remains a separate gate.
- Reproduced an eval runner bug where `status=fail` returned exit code 0. The runner now returns 1, with a regression test.
- Corrected obsolete phase-plan wording that described implemented media endpoints as unavailable stubs. Live storage safety verification passed in the follow-up below; media has no approved TTL and must not be automatically purged.

## Initial verification — 2026-11-28

| Check | Result | Limits |
| --- | --- | --- |
| Backend format/lint/mypy | PASS: 396 Python files formatted; 263 source files typechecked | Working tree |
| Mobile full Jest | PASS: 56 suites, 454 tests | Executed before correcting the reporter's async type signature; corrected reporter then passed all 7 focused tests |
| Incident, Memory/Privacy, auth, trace focused Jest | PASS: 12 tests | Component coverage, not linked real-HTTP UI |
| Setup, strict runner and eval regression | PASS: 28 tests | Offline |
| Mobile TypeScript/lint | PASS | Working tree |
| OpenAPI generation/drift | PASS | Generated files still differ from HEAD; no commit was made |
| Bun generated-client HTTP integration | PASS: 6 tests | Local real FastAPI, authentication rejection/catalog/error mapping |
| Web UI specs | PASS: 14 tests | UI response fixtures; not live backend evidence |
| Controlled narration HTTP/PostgreSQL Playwright | PASS: 6 tests, mobile and tablet | VI/EN, citations/no-answer, Qdrant/Gemini/checker faults and ownership; provider boundaries controlled |
| Linked six-UC API journey | PASS: 1 test, 259.565s | Both destinations on one registered user; complete UI linkage remains pending |
| Foundation HTTP journey | PASS | D-18 logout semantics explicit |
| Password-reset HTTP | PASS after isolated policy fix: 1 test, 8.604s | Shared schema has not received 0011 |
| Disposable migration lifecycle | PASS: 1 test, 10.223s | Transactional lifecycle of application migrations and newest rollback; not a production deployment rehearsal or rollback of Supabase platform setup |
| Targeted backend regression | PASS: 23 tests, 492.272s | Auth JWT/foundation/reset, incident, booking, community/operations and A/B trip/memory/trace; sequential isolated DB run |
| Secret scan | PASS: 1,055 files plus Git index | Same filename/content patterns as `check-secrets.sh`, executed in batches; original per-file shell invocation interrupted, not reported as completed |
| MinIO live storage (follow-up 2026-11-29) | PASS: 7 tests, 11.534s | Existing configured `tour-guide-minio` restarted; health, synthetic round-trip, owner boundary, compensation and deleted URL verified |
| Full release CI | BLOCKED by candidate prerequisite | Local Bun 1.3.14 now verified; generated artifacts still differ from HEAD |

The first Playwright run had 14 passing UI cases and six HTTP host startup failures. A separate lifespan probe reproduced `PermissionError` in the sandbox. A network-enabled rerun of those six cases passed; the original 20-test invocation must still be recorded as failed. Database suites must execute serially because their shared `integration_test` setup truncates tables.

The full offline backend baseline run was interrupted; subsequent code edits had invalidated its snapshot. No full backend pass is claimed. Earlier broad runs interrupted while diagnosing sandbox access are also not passes. Historical checklist ticks do not replace a fresh result.

## Shared schema findings

[Read-only snapshot](PS3.2.3-schema-snapshot.json) contains table presence, missing/extra column names, FK/index counts and migration ledger; no credentials or user rows. Shared `public` contains all 18 baseline tables and `poi_images`. It lacks `password_reset_challenges` and `users.password_reset_at`. Isolated schema contains the additional 0011 objects. Shared deployment therefore remains incompatible with the current password-reset model until team-reviewed 0011 is applied.

This snapshot does not compare every column type/default, index definition, check expression or permission. Counts are inventory evidence, not parity certification. The isolated test role policy was applied only in `integration_test` and is unrelated to public migration approval.

## Acceptance status and next deliverable

| # | Acceptance | Status / remaining evidence |
| --- | --- | --- |
| 1 | OpenAPI/generated client | Working-tree parity passes; freeze/integrate artifacts into candidate and verify no HEAD diff |
| 2 | Six linked UCs | API journey and controlled real-HTTP mobile/tablet journey pass |
| 3 | Two destinations/switch | Same user completes both cities with distinct trips, pending incident resume and confirmed memory applied to the next trip |
| 4 | A/B trip/memory/trace | Fresh direct HTTP isolation regression passes; connected account-switch UI evidence remains part of the complete journey gate |
| 5 | Seven provider failures | Controlled UI/HTTP cases pass for model, embedding, Qdrant, DB, weather, routing and mock booking; exhaustive per-operation fault/trace ledger remains pending |
| 6 | Changed-price/idempotency | 14 booking integration tests and mobile/tablet UI price reapproval, restoration, cancellation and lost-response replay pass |
| 7 | Versions/release gate | Hash manifest and strict gates implemented; clean candidate full run, live eval and device build pending |
| 8 | Foundation/revocation | HTTP slice passes with D-18/D-28 semantics; deployment blocked on shared 0011 |
| 9 | Community/operations/audit | Fresh HTTP regression passes; full approved role/operation evidence ledger still required |
| 10 | 18-table inventory | All baseline tables plus POI images present; detailed actual/ORM column types and nullability match for present columns. Fifteen SQL-default notation differences reviewed as equivalent; constraint/index/RLS permission semantics still require review |
| 11 | API matrix | Every approved operation still needs evidence linkage; route existence is not E2E proof |
| 12 | Shared/migration lifecycle | Read-only snapshot and disposable lifecycle pass; shared 0011 approval/deployment and complete parity pending |
| 13 | Media/retention | Live storage safety suite passes 7/7. No approved media TTL; keep automatic purge disabled pending team decision |

## Closure prerequisites

1. Integrate the existing working-tree work into a reviewed candidate and use Bun 1.3.14. Do not force-stage or commit other contributors' changes.
2. Obtain team review of the existing 0011 migration pair, deploy using the approved migration process and repeat read-only parity checks. Never downgrade shared public schema for testing.
3. Keep the approved test storage available. Its live safety suite passed after restarting the existing configured local container; no new credentials, image or storage lifecycle policy were introduced. Media TTL still needs a team decision.
4. Complete the UI/provider/API-ledger slices in `tasks/plan.md`, then run the strict full integration/Playwright gate, required live model eval and demo-device build on the same candidate.
5. Update the version/hash evidence after the final source change. Close issue #70 only when all 13 criteria have supporting results.

## Follow-up implementation — 2026-11-29

No new SQL migration was created or applied. The existing 0011 pair is unchanged and remains a separate shared-deployment review item.

- Initial asynchronous itinerary generation now runs the same planner/three-reviewer workflow as synchronous generation and persists its reports. Cancellation while review is waiting leaves no itinerary write.
- Public POI catalogs are cached per registry/destination/data version, with file metadata invalidation and defensive copies. Regression tests cover changed source approval, changed dataset, nested mutation and destination isolation.
- Review/alert API failures no longer turn into demo reports or invented warnings. A slow profile-default response no longer overwrites travel fields the user has edited.
- CORS permits the contract's `Idempotency-Key` header for memory writes.
- Booking UI uses generated types/client, explicit price/action dialogs, refreshed quotes after conflicts, exact approval/idempotency reuse after uncertain responses, separate cancellation approval and owner-scoped restoration. The additive GET booking-history contract exposes no approval, operation keys or raw state; existing trip JSON stores all data, so no migration is needed.
- The real HTTP/PostgreSQL release UI harness joins all six UCs across both cities and injects model, DB, weather, routing and mock-booking faults. Licensed corpus/model/provider boundaries remain controlled; these tests do not certify live model quality. Faults with no fresh cache explicitly clear/disable test caches; ordinary valid cached data is not incorrectly reported as fabricated.

Fresh follow-up results: 82 focused backend tests passed in 69.870s; booking integration 14/14 passed in 90.801s; full mobile Jest 463/463 passed across 57 suites in 54.317s. Backend format/lint/mypy passed (397 files/263 source files); generated contract parity and mobile lint/types passed. MinIO live safety passed 7/7. The standalone new mobile routing/booking E2E slice passed 3/3 in 1.2m. The final combined controlled Playwright suite passed **34/34 in 6.8m**, mobile and tablet, with the mandatory no-skip/no-failed-attempt reporter. The local generated-client HTTP suite passed 6/6 with clean process exit under Windows process permissions. Secret scan passed.

[Detailed shared-schema snapshot](PS3.2.3-schema-detail.json) was captured read-only on 2026-11-29. Of 20 ORM tables, 19 are present; the only missing table is `password_reset_challenges` and the only missing column is `users.password_reset_at`. Present columns have no type/nullability mismatches. The artifact includes actual FK, PK, unique/check/index definitions and RLS flags (19 tables; no policies). All 15 SQL-default differences were reviewed as equivalent varchar casts or the same 10-minute/14-day/30-day intervals, with reasons recorded. This does not certify every constraint/index/role permission. No user rows/configuration values were queried.

An earlier eight-case UI run had 7 passes and a tablet timeout during active source edits. Another had 6 passes with warm weather cache expectations that were wrong. Both runs remain failures; neither is used as a passing gate. Earlier interrupted broad backend runs are not passes either.

The pinned local Bun 1.3.14 passes the runtime prerequisite. `scripts/run-ci.sh --all` still exits 1 with `Release integration requires generated API artifacts committed at HEAD.` No other contributors' changes were staged or committed to bypass this gate.

The existing live narration Playwright suite also passed **2/2 in 56.7s**, mobile/tablet, using configured Gemini embeddings, Qdrant retrieval, live generation/checker and isolated PostgreSQL. This was a read-only public-place smoke test, with no corpus upload or provider change. It does not replace the full live quality/eval matrix for all graded use cases. After the combined run, a static label mapping was corrected to distinguish `held` from `cancelled`; all seven booking unit tests passed again.

The final strict backend baseline passed **1,060/1,060 tests across 91 root modules in 515.929s**, with zero failures, errors, skips or expected failures. Integration modules were excluded from that offline selection. The first broad run failed with 8 failures/3 errors; fixes isolated HTTP-validation tests from DB configuration, stubbed weather in offline slot-edit tests, aligned hotel fixtures with reviewed data, made the unverified lodging fixture explicitly unverified and kept the TestClient event loop alive while background planner/reviewer jobs ran. The 20 affected tests passed before the complete successful rerun. Production validators/approval rules were not relaxed. Two existing test-library warnings (an unawaited AsyncMock and local Qdrant index support) remain non-fatal.

The API inventory now covers **80 paths / 97 operations**, with 79 rows linking static HTTP test call sites, 12 rows recording explicit runtime evidence and six operations still without a direct ledger entry. Static references do not certify that every branch or permission scenario executed; RC-15 remains open. The working-tree fingerprint in the evidence manifest binds tracked/untracked non-ignored files, excluding the manifest itself; it is not a clean release commit.
