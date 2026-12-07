# PS3.2.3 — Schema coverage

Inventory of all 18 baseline tables in `docs/DATABASE.txt` plus the two later additions. Model files below are relative to `apps/backend/src/models/`; test files are relative to `apps/backend/tests/`. The test column identifies coverage; executed results belong to the release evidence.

Read-only verification on 2026-12-01 finds **20/20 tables**, no missing/extra columns and no type/nullability mismatch: [current catalog](PS3.2.3-schema-detail-2026-12-01.json). All 15 default text pairs match the individually reviewed equivalent pairs from 2026-11-29. [Migration 0011 evidence](PS3.2.3-shared-0011-2026-12-01.json) confirms the public ledger, reset table, revocation column and RLS. [Permission/retention evidence](PS3.2.3-shared-permissions-retention-2026-12-01.json) confirms no effective Data API table/column privileges on any of the 20 tables, no PUBLIC table grants, the exact 0006 purge body and the active approved daily cron. Media is not purged automatically. These checks changed no shared schema or user rows.

| Table | Phase owner | Migration (creation) | Model file | API or internal purpose | Permission / isolation evidence to run |
| --- | --- | --- | --- | --- | --- |
| users | P1.3 | 0005 | users.py | `/api/auth/register`, `/login`, `/session` under auth | integration/test_auth_jwt_api.py; integration/test_auth_conversation_schema.py |
| user_sessions | P1.3 | 0005 | user_sessions.py | Internal legacy session schema; stateless JWT per D-18 | integration/test_auth_jwt_api.py; integration/test_auth_conversation_schema.py |
| user_profiles | P1.3 | 0005 | user_profiles.py | `/api/profile` | integration/test_profile_conversation_isolation.py |
| agent_sessions | P1.3 | 0005 | agent_sessions.py | `/api/agent-sessions`, trip assistant/companion | integration/test_profile_conversation_isolation.py; integration/test_trip_assistant_isolation.py |
| messages | P1.3 | 0005 | messages.py | `/api/agent-sessions/{agent_session_id}/messages` | integration/test_profile_conversation_isolation.py |
| media_files | P1.3 | 0005 | media_files.py | `/api/media`, `/api/media/{media_file_id}` | integration/test_minio_storage.py (live run required) |
| trip_states | P1/P2.3 | 0001 | trip_states.py | `/api/trips`, trip profile, itinerary, checkpoint | integration/test_trip_service.py; integration/test_supabase_isolation.py; integration/test_trip_checkpoint_store.py |
| memory_items | P1/P2 (UC-07) | 0001 | memory_items.py | `/api/memory`, memory proposals | integration/test_memory_api.py; integration/test_supabase_isolation.py |
| approval_records | P1/P2.3 | 0001 | approval_records.py | Trip booking approval/confirm/cancel; tokens internal | integration/test_booking_api.py; integration/test_safety_gate.py |
| trace_events | P1/P2/P3 | 0001 | trace_events.py | `/api/trips/{trip_id}/traces` (redacted projection) | integration/test_trip_service.py; integration/test_supabase_isolation.py |
| trip_alerts | P2.3 | 0005 | trip_alerts.py | `/api/trips/{trip_id}/alerts`, resolve | integration/test_trip_service.py |
| trip_summaries | P2.3 | 0005 | trip_summaries.py | `/api/trips/{trip_id}/summary` | integration/test_trip_service.py |
| place_reviews | P3.1 | 0005 | place_reviews.py | `/api/reviews`, `/api/moderation/reviews/{place_review_id}` | integration/test_community_ops_api.py |
| review_reports | P3.1 | 0005 | review_reports.py | Review reports, `/api/moderation/reports` | integration/test_community_ops_api.py |
| review_moderation_logs | P3.1 | 0005 | review_moderation_logs.py | `/api/moderation/reviews/{place_review_id}/logs` | integration/test_community_ops_api.py |
| operator_proposals | P3.1 | 0005 | operator_proposals.py | `/api/operator/proposals` and review | integration/test_community_ops_api.py |
| audit_access_logs | P3.1 | 0005 | audit_access_logs.py | `/api/admin/audit-logs`; internal audit writes | integration/test_community_ops_api.py; integration/test_auth_jwt_api.py |
| system_configs | P3.1 | 0005 | system_configs.py | `/api/admin/configs` | integration/test_community_ops_api.py |
| poi_images | D-20 extension | 0008 | poi_images.py | `/api/destinations/{destination_id}/pois` (verified public metadata) | test_destination_pois_api.py; test_poi_images_migration.py |
| password_reset_challenges | D-28 extension | 0011 | password_reset_challenges.py | Internal single-use challenge; `/api/auth/password-reset/*` | test_auth_jwt_flow.py; integration/test_auth_jwt_api.py |

Hardening migrations 0006/0007 and session migrations 0009/0010 extend the baseline tables. Migration 0011 is now observed in shared public; D-28 still requires team review for deployment actions. Isolated integration tests exercise owner/destination filters and disposable migration lifecycle separately. A table inventory alone cannot satisfy the release gate.

Historical snapshot 2026-11-29: [public metadata](PS3.2.3-schema-detail.json) recorded 19/20 ORM tables before 0011 appeared. The dated 2026-12-01 snapshots supersede that deployment status; the earlier artifact remains historical evidence.
