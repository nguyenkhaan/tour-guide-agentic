# PS3.2.3 — Fault, permission and audit evidence

This ledger identifies the assertions required for acceptance. The final execution counts, source fingerprint and accepted commit belong to [release evidence](PS3.2.3-release-evidence.json). Until that artifact records the final successful gate, the mappings below are not a release certification.

## Seven dependency faults

All browser cases use real loopback HTTP, FastAPI and isolated PostgreSQL. External dependency responses are controlled at their provider boundary; these cases measure safe failure handling rather than live provider availability or model quality.

| Dependency | Executed assertion to retain in the final run | Test source |
| --- | --- | --- |
| Model provider | Planning timeout leaves the created trip without a phantom itinerary; retry reuses it. Narration 429 returns unavailable; retry succeeds. Companion timeout persists a failed user turn without an assistant answer. | [RC browser faults](../../apps/mobile/e2e/rc-journey.spec.ts), [narration faults](../../apps/mobile/e2e/narration-http.spec.ts), [companion SQL/trace checks](../../apps/backend/tests/integration/test_release_application_api.py) |
| Gemini Embedding | Injected 429 produces the unavailable UI, followed by a successful retry. | `HTTP faults: Qdrant timeout, Gemini 429, checker failure and user retry` in [narration HTTP](../../apps/mobile/e2e/narration-http.spec.ts) |
| Qdrant | Retrieval timeout produces the unavailable UI, followed by a successful retry. | Same narration HTTP fault case |
| Supabase/PostgreSQL | Database outage produces a load error instead of a fake empty memory list; retry restores the list. | `database outage reaches memory UI without fake success, then recovers on retry` in [RC browser](../../apps/mobile/e2e/rc-journey.spec.ts) |
| Weather | Cold-cache provider failure renders weather unavailable/unverified, without invented values. The integration rain fixture additionally asserts the injected provider is called. | [RC browser](../../apps/mobile/e2e/rc-journey.spec.ts), [itinerary integration](../../apps/backend/tests/integration/test_itinerary_api.py) |
| Routing | Provider failure with no fresh cache renders unverified travel for a two-stop itinerary. | `routing outage without a fresh cache shows unverified travel instead of invented duration` in [RC browser](../../apps/mobile/e2e/rc-journey.spec.ts) |
| Mock booking | Failed hold leaves booking count unchanged. Lost confirm response is replayed with one booking and one approval; a price increase requires new explicit approval, and cancellation requires separate consent. | Last two booking cases in [RC browser](../../apps/mobile/e2e/rc-journey.spec.ts), [booking PostgreSQL integration](../../apps/backend/tests/integration/test_booking_api.py) |

Narration checker failure is an additional case: generation fails visibly and the user can retry. No case books or pays through a real OTA.

## Community and operations roles

The HTTP/PostgreSQL test [test_rc13_role_matrix_and_exact_audit_evidence](../../apps/backend/tests/integration/test_community_ops_api.py) checks each operation group below, including the standard error envelope. These are API-level E2E checks; they are not screenshots of an admin application.

| Operation group | Allowed behavior | Denied/isolation behavior |
| --- | --- | --- |
| Public review list | Anonymous and authenticated readers see only moderated public rows | Pending reviews remain absent; destination/POI filters apply |
| Create review, own review list, own edit | User, operator and admin create/edit their own review | Anonymous 401; editing another owner's review 403 even for operator/admin; own list remains destination scoped |
| Report review | Authenticated users report another user's review | Anonymous 401; duplicate report is rejected in the companion persisted-review test |
| Create/list operator proposals | Authenticated users create and list their own proposals | Anonymous 401; ordinary users cannot see other users' proposals |
| Moderate review, moderation logs, list/update reports, review proposals | Operator and admin, with destination/status filters verified | Anonymous 401; ordinary user 403 |
| List/upsert system config; read audit | Admin | Anonymous 401; ordinary user/operator 403 |

The test reads persisted `AuditAccessLogModel` rows and compares the complete multiset of `(actor_user_id, subject_user_id, action, resource_type, resource_id, metadata_json)`, plus nonempty timestamp and `outcome=allowed`. It checks these action families for operator/admin: `list_operator_proposals`, `moderate_review:approve`, `list_review_moderation_logs`, `list_review_reports`, `update_review_report_status`, `review_operator_proposal:approved`, and admin `upsert_system_config`. The admin audit endpoint is also checked for filtering, total and pagination. Permission rejection checks do not claim that a denied audit row is written.

## Owner, destination, version and rollback

| Surface | Direct evidence |
| --- | --- |
| Trip, memory, redacted trace | [Linked HTTP/PostgreSQL tests](../../apps/backend/tests/integration/test_rc_linked_api.py); account A/B browser switch in [RC journey](../../apps/mobile/e2e/rc-journey.spec.ts) |
| Companion five endpoints | Both destinations, anonymous/foreign-owner denial, foreign-trip job denial, rejected owner spoof, run replay, persisted history, read-only trip/memory/approval state, cancellation and provider fault in [release application API](../../apps/backend/tests/integration/test_release_application_api.py) |
| Guide list/detail | Actual VI/EN corpus sections and source references in both destinations; anonymous denial and foreign-destination document denial in the same test module; real browser list/detail in RC journey |
| Trip suggestions | Real SuggestionsAgent, vetted source inventory and PostgreSQL for both destinations; anonymous/foreign-owner/stale-version denial, rejected destination spoof, persisted model trace and unchanged trip/memory/approval state in the same release application module |
| Trip title/completed slots and planner sync/async replan/cancel | Real graph/validator/review and PostgreSQL; owner/version rejection, cross-destination run rejection and cancellation preserving the trip state in [itinerary integration](../../apps/backend/tests/integration/test_itinerary_api.py) |
| Booking refresh-hold | HTTP 401/404, refreshed price, confirmation replay and exactly one persisted booking in [booking integration](../../apps/backend/tests/integration/test_booking_api.py) |
| Media | Real PostgreSQL/MinIO upload/download/DELETE, owner denial, deleted object, URL expiry while object remains, and upload compensation after database failure in [live storage integration](../../apps/backend/tests/integration/test_minio_storage.py) |
| Foundation identity lifecycle | Register/login/profile/conversation/trips; stateless logout semantics; password reset single-use and refresh revocation in [auth integration](../../apps/backend/tests/integration/test_auth_jwt_api.py) |
| Shared database | Read-only [0011 metadata](PS3.2.3-shared-0011-2026-12-01.json), [20-table catalog](PS3.2.3-schema-detail-2026-12-01.json), [effective permissions/approved retention](PS3.2.3-shared-permissions-retention-2026-12-01.json); separate disposable-schema [up/down/re-up test](../../apps/backend/tests/integration/test_release_schema_lifecycle.py) |

Logs and reports retain operation templates, result statuses and synthetic-test assertions. They do not retain tokens, approval capabilities, signed media URLs, connection strings, raw prompts or private configuration values.
