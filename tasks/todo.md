# Issue #70 checklist

## Follow-up release gate — 2026-12-01

- [x] Add five omitted unit modules; CI inventory now covers 93/93 modules.
- [x] Add Memory Proposal owner GET happy-path and no-write assertions in unit and PostgreSQL integration tests; 26 unit tests pass.
- [x] Add destinations, POIs, weather and route-paths integration tests; two controlled-provider tests pass.
- [ ] Verify Memory Proposal and POI catalog against isolated PostgreSQL; connection setup denied and escalated retry unavailable due to automatic review usage limit.
- [x] Replay offline CI with the workspace UV cache and Bun 1.3.14; exit 0, 1,068 backend unit tests and 511 Jest tests in 63 suites pass; Ruff, mypy, mobile types/lint/contract pass.
- [ ] Rerun full CI successfully; initial attempt exited 2 at the UV cache lock after secret scan passed. Database integration remains blocked.
- [ ] Commit and push the accepted release candidate, update final evidence, create PR and close Issue #70 after acceptance.

The earlier passing snapshot below is historical. The current decision is `PENDING_REVERIFICATION` in `docs/reports/PS3.2.3-release-evidence.json`.

## Prior execution — 2026-12-01

- [x] DEC-01 duplicate import, LF/CRLF-aware checker and Bun 1.3.14; Ruff format/lint PASS (400 files), mypy PASS (263 source files), generated contract matches HEAD.
- [x] DEC-02 shared 0011 present; 20/20 tables, columns/types/nullability/default review, owner/destination keys, Data API privileges and exact approved retention/cron verified read-only.
- [x] DEC-03 strict backend integration 132/132 PASS, including live planner, live storage and disposable migration lifecycle; offline 1,039 PASS.
- [x] DEC-04 all 97 API operations have executed passing HTTP evidence; 93 occur in backend integration. Real companion/Guide/suggestions/replan/cancel/refresh-hold/media evidence, role matrix and exact persisted audit mapped.
- [x] DEC-05 full controlled Playwright 38/38 and separate live narration 2/2 PASS; Jest 511/63 suites and Bun integration 7/7 PASS; seven dependency faults covered.
- [x] Checkpoint: read-only diff/caller review complete; no actionable introduced regression found. Privacy, source hash and evidence consistency checks passed.
- [ ] DEC-06 accepted candidate commit and final evidence/checklist identity ? deferred by the user. The unchanged --all command passed; PS3.2.3 remains 12/13 checked because the user explicitly chose to retain the working tree without committing.

Final evidence: `docs/reports/PS3.2.3-release-candidate.md`, `PS3.2.3-release-evidence.json`, API runtime/inventory, fault/permission/audit ledger and dated shared metadata/live traces. Full gate log: `tasks/issue70-ci-accepted-candidate-2026-12-01.log` (exit 0, 132 integration in 931.010s); live narration 55.5s. The frozen 904-file source fingerprint is recorded in evidence. Failed/superseded attempts remain documented and are not counted as final passes. No provider/model/threshold/public schema/retention change was made. Unrelated workspace edits remain excluded from the candidate.

## Historical execution

- [x] RC-01 fetch and compare dev (0 ahead/0 behind, 6db8f7f)
- [x] RC-01 working-tree baseline: backend 1,060/1,060 with no skips, Jest 463/463, generated parity/types/lint/secret scan pass. Clean candidate/full integration gate remains RC-16.
- [x] RC-02a auth session isolation (54 mobile tests, typecheck/lint pass; backend auth integration 3/3)
- [x] RC-02b login throttling (backend unit + isolated integration pass)
- [x] RC-03a incident report and pending decision (8/8 controlled scenarios across both destinations; completed slots and confirmed bookings preserved)
- [x] RC-03b incident resume API/OCC (2/2 isolated HTTP integration, 4/4 checkpoint/CAS tests; rollback and concurrent selection verified)
- [ ] RC-04 incident mobile
- [x] RC-05a trace API (isolated PostgreSQL test covers owner, destination, expiry, redaction and paging; Ruff/mypy passed)
- [x] RC-05b trace mobile (51 targeted Jest tests passed, including real API screen states; contract generation/check passed on working tree)
- [ ] RC-06 memory integration
- [x] RC-07 HTTP E2E harness (isolated PostgreSQL and FastAPI with controlled provider boundaries)
- [x] RC-08 controlled linked two-city journeys (API + real HTTP UI on mobile/tablet; live model quality remains RC-16)
- [x] RC-08 API slice: all six UCs, one registered user, both cities, VI/EN corpus citations, incident resume/choose, consent and next-trip memory (1 integration test, 259.565s)
- [x] RC-08 UI slice: six UCs, both cities, one user, VI/EN citations, pending resume/choose, confirmed memory applied to next trip; combined controlled Playwright 34/34
- [x] RC-09 A/B isolation (fresh isolated HTTP regression passes for trip, memory and trace; mobile auth generation component tests pass; linked account-switch UI remains in RC-08 UI slice)
- [ ] RC-10 provider faults
- [x] RC-10 UI cases for all seven dependencies; model failure/retry, embedding 429, Qdrant timeout, DB outage, cold-cache weather/routing unavailability, mock-booking rollback/lost-response replay. Per-operation fault/trace ledger remains pending.
- [x] RC-11 initial booking API idempotency (13/13 isolated integration tests including changed price, restart and spend); superseded by follow-up below
- [x] RC-11 booking follow-up: 14/14 integration tests, 7 UI unit tests, mobile/tablet E2E for changed-price reapproval, restored booking, separate cancel consent and one effect after a lost response
- [x] RC-12 foundation HTTP journey and D-18/D-28 semantics (register/login/profile/session/messages/trip/refresh/logout; reset revokes old refresh and consumes challenge). Shared deployment still blocked on 0011 review.
- [x] RC-13 community and operations API regression (2/2 isolated integration tests for moderation, operations and persisted audit logs; fresh run passed). Complete approved role/operation evidence ledger remains pending.
- [ ] RC-14a schema and migrations
- [x] RC-14a read-only shared/test metadata snapshot; shared lacks 0011 table/column
- [x] RC-14a detailed public snapshot: 19/20 ORM tables, only 0011 table/column missing; no present-column type/nullability mismatch; constraints/indexes/RLS captured for semantic review
- [x] RC-14a disposable transactional upgrade → 0011 down/re-up; baseline rows preserved, used reset rollback rejected, schema removed
- [ ] RC-14b media storage
- [x] RC-14b live MinIO safety suite: 7/7 pass (11.534s), health/round-trip/owner/compensation/deleted URL; media TTL approval remains separate
- [ ] RC-15 API matrix and contract
- [x] RC-15 working-tree contract: 80 paths / 97 operations, generated parity pass; 79 static HTTP-test links and 12 explicit runtime ledger rows. Remaining operation/permission evidence and clean HEAD are still required.
- [ ] RC-16 full release gate and closure
- [x] RC-16 gate implementation: strict unittest and Playwright results; pinned Bun/generated-at-HEAD prerequisites; failed eval returns nonzero
- [x] RC-16 controlled narration real HTTP UI: 6/6 pass, mobile and tablet; other web UI specs 14/14 pass in the preceding run
- [x] RC-16 combined controlled Playwright: 34/34 pass with strict reporter; full Jest 463/463; backend focused 82/82; generated parity/types/lint pass; local Bun 1.3.14 verified
- [x] RC-16 live narration UI smoke: 2/2 mobile/tablet in 56.7s; configured Gemini/Qdrant/generation/checker, read-only corpus; full quality/eval matrix remains pending
- [x] RC-16 strict offline backend baseline: 1,060/1,060 across 91 modules in 515.929s, zero failure/error/skip/expected failure; first failed broad run and its fixture fixes documented
- [ ] RC-16 clean candidate full run, complete per-operation fault/role ledger, mandatory quality/eval matrix and device build

Historical execution notes only: the current release report above supersedes earlier blockers and counts. Aggregate quality metrics and native-device/build evidence belong to PS3.2.4/PS3.2.5.


- [ ] RC-14a.1 compare baseline constraints/indexes/RLS/effective Data API privileges against disposable migration replay.
- [ ] RC-12.1 fresh isolated foundation/reset verification and separate commit of existing 0011 pair; shared rollout gated by D-28.
- [ ] RC-13.1 complete role/operation matrix and verify exact persisted audit fields.
