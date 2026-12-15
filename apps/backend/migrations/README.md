# Backend Migrations

Versioned SQL migrations supporting forward application (`upgrade`) and rollback (`downgrade`)
against the Supabase Postgres instance in `DATABASE_URL`. The 20-table inventory is in
`docs/DATABASE.txt`; ownership, destination, retention and phase rules are in
`docs/design/database.md` §1.1–1.2. Keep these and D-18/D-19 in sync.

Migration tracking is recorded automatically in the `schema_migrations` table (`version`, `applied_at`).
All 18 baseline/application tables from `0001`/`0005` plus `poi_images` from `0008` have migration DDL and SQLAlchemy models **in the repository**: four from `0001`,
fourteen from `0005`; `0006`/`0007` harden existing tables; `0008` adds `poi_images`. This does not establish
that shared Supabase has been upgraded or that feature APIs and E2E are complete.
The read-only shared Supabase check on 2026-11-12 found all seven migrations applied
and 18/18 application tables in both `public` and `integration_test`; see
`docs/reports/PS1.3.1-supabase-verification-2026-11-12.md`.
The read-only check on 2026-12-01 confirms all 20 ORM tables and all versions through
`0011_password_reset` in shared `public`; present column types/nullability match.
See `docs/reports/PS3.2.3-schema-detail-2026-12-01.json` and
`docs/reports/PS3.2.3-shared-0011-2026-12-01.json`. This observes deployment state;
it does not perform a migration or replace the D-28 team-review requirement.
Future schema changes use a new up/down pair; never edit an applied migration.
Verify fresh-schema upgrade, repeated upgrade, downgrade and re-upgrade in an isolated
schema with FK/owner/destination/role/retention integration tests before shared deployment.

| Version | Upgrade Script | Rollback Script (`.down.sql`) | Scope | Where to apply |
| --- | --- | --- | --- | --- |
| `0001_init` | `0001_init.sql` | `0001_init.down.sql` | Baseline schema: 4 core tables, indexes, `purge_expired_records()` | Supabase Postgres (PostgreSQL 15+) |
| `0002_supabase_rls_cron` | `0002_supabase_rls_cron.sql` | `0002_supabase_rls_cron.down.sql` | RLS policies (`auth.uid()`) and the daily `pg_cron` purge job | Supabase Postgres |
| `0003_supabase_test_isolation` | `0003_supabase_test_isolation.sql` | `0003_supabase_test_isolation.down.sql` | Schema `integration_test` and role `app_test_role` for isolated tests | Supabase Postgres |
| `0004_empty_migration` | `0004_empty_migration.sql` | `0004_empty_migration.down.sql` | Empty migration verifying upgrade/downgrade capability (PS1.1.4) | Supabase Postgres |
| `0005_application_schema` | `0005_application_schema.sql` | `0005_application_schema.down.sql` | 14 application tables (`users` … `system_configs`); drops the 0002 `auth.uid()` policies and disables RLS on the four P1 tables (D-18); revokes table privileges from `anon`/`authenticated`. Rollback drops only the 14 new tables and does not restore the policies | Any PostgreSQL 15+ (role revoke needs Supabase roles) |
| `0006_auth_conversation_hardening` | `0006_auth_conversation_hardening.sql` | `0006_auth_conversation_hardening.down.sql` | PS1.3.2: normalized email check, hash-length checks, session lifetime checks, same-owner `messages` FK, stable message order index, owner FK `user_id → users` on the four P1 tables, `purge_expired_records()` also deletes expired `user_sessions`, revokes Data API roles (`anon`, `authenticated`, `service_role`) on tables, function and default privileges. Rollback removes only these constraints/indexes, restores the 0001 purge function and does not re-grant privileges | Any PostgreSQL 15+ (role revoke skipped when roles do not exist) |
| `0007_trip_state_checkpoint` | `0007_trip_state_checkpoint.sql` | `0007_trip_state_checkpoint.down.sql` | PS2.3.1: unique `(trip_id, user_id, destination_id)` on `trip_states`; `approval_records`, `trip_alerts`, `trip_summaries` reference it with a same-owner/same-destination composite FK (`ON DELETE CASCADE`), replacing their single-column trip FK; `approval_records` `used_at`/lifetime checks; `trip_alerts` `resolved_at` check; trigger `trg_trip_summaries_version` rejects a snapshot whose `generated_from_version` differs from the current trip version; `trace_events` trip rows require `user_id`. No column or retention change. Rollback restores the single-column FKs | Any PostgreSQL 15+ |
| `0008_poi_images` | `0008_poi_images.sql` | `0008_poi_images.down.sql` | Creates `poi_images` table for verified, licensed POI images per `destination_id` and `poi_id`, with truthfulness checks (`ck_poi_images_status`, `ck_poi_images_verified_requires_source`, `ck_poi_images_display_order`), lookup/primary indexes (`idx_poi_images_dest_poi`, `uq_poi_images_primary_per_poi`), and `anon`/`authenticated`/`service_role` privilege revocations (D-18). Inserts zero rows. Rollback drops those indexes and `poi_images` | Any PostgreSQL 15+ |
| `0009_trip_scoped_agent_sessions` | `0009_trip_scoped_agent_sessions.sql` | `0009_trip_scoped_agent_sessions.down.sql` | Optional trip link with composite owner/destination FK and lookup index on agent sessions | Any PostgreSQL 15+ |
| `0010_agent_session_kind` | `0010_agent_session_kind.sql` | `0010_agent_session_kind.down.sql` | D-27 session kind, companion requires a trip, one active companion per owner/trip | Any PostgreSQL 15+ |
| `0011_password_reset` | `0011_password_reset.sql` | `0011_password_reset.down.sql` | D-28 reset challenge and user revocation marker; RLS and Data API revocations. Down refuses when a used reset marker would be lost | Any PostgreSQL 15+; shared deployment requires team review |
| `0012_eval_history` | `0012_eval_history.sql` | `0012_eval_history.down.sql` | Operational eval history and redacted case results | Any PostgreSQL 15+ |
| `0013_assistant_chat_session_kind` | `0013_assistant_chat_session_kind.sql` | `0013_assistant_chat_session_kind.down.sql` | Adds `assistant_chat` without a trip or destination; downgrade refuses while any assistant chat remains, preserving its kind and messages | Any PostgreSQL 15+ |
| `0014_trace_feature` | `0014_trace_feature.sql` | `0014_trace_feature.down.sql` | Adds server-owned primary feature on trace events and owner/feature time index; historical rows default to `unknown` until the separate manual backfill is run | Any PostgreSQL 15+; run `--schema public` for shared data |

`0002_supabase_rls_cron` policies use `auth.uid()` and are superseded by `0005` (D-18): FastAPI is the only database client and owner filters are enforced in service code. The `pg_cron` schedule from `0002` stays valid and calls the `purge_expired_records()` defined by `0006`.

`0007` aborts with a readable error when an `approval_records`, `trip_alerts` or `trip_summaries` row does not match the `user_id`/`destination_id` of its trip. After `0007`, a draft trip with `destination_id IS NULL` cannot own approvals, alerts or summaries, and a trip's `user_id`/`destination_id` cannot change while child rows exist.

`0006` aborts with a readable error when `trip_states`, `memory_items`, `approval_records` or `trace_events` contain a `user_id` that does not exist in `users` (for example, rows written with a development JWT before the auth tables existed). Remove or reassign those rows first; the migration never deletes them itself.

## Migration CLI Runner (`scripts/migrate.py`)

Run migrations from `apps/backend/` using the dedicated CLI tool:

### 1. Check Migration Status
```sh
uv run python scripts/migrate.py status
```

### 2. Upgrade (Apply Pending Migrations)
```sh
# Apply all pending migrations
uv run python scripts/migrate.py upgrade

# Apply up to a specific target migration
uv run python scripts/migrate.py upgrade --target 0001_init
```

### 3. Downgrade (Rollback Applied Migrations)
```sh
# Rollback the last applied migration (1 step)
uv run python scripts/migrate.py downgrade --steps 1

# Rollback down to a specific target version
uv run python scripts/migrate.py downgrade --target 0001_init
```

### 4. Target a Specific Schema (e.g. Test Schema)
```sh
uv run python scripts/migrate.py status --schema integration_test
uv run python scripts/migrate.py upgrade --schema integration_test
```

For the shared application schema, select it explicitly:

```sh
uv run python scripts/migrate.py status --schema public
uv run python scripts/migrate.py upgrade --target 0014_trace_feature --schema public
```

After `0014`, run `apps/backend/scripts/backfill_trace_feature.sql` manually in the Supabase SQL Editor with `public` selected. Existing `unknown` rows with recognizable workflow nodes are updated by run; unrecognizable rows stay `unknown`. The SQL is safe to rerun. The CLI's former implicit `integration_test` default was removed; if `0014` was applied there, it can remain as the test-schema version.

Alternatively, raw SQL statements can be inspected or executed directly via `psql` or the **SQL Editor** on the Supabase Dashboard.
