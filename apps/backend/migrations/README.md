# Backend Migrations

Versioned SQL migrations supporting forward application (`upgrade`) and rollback (`downgrade`)
against the Supabase Postgres instance in `DATABASE_URL`. The schema is owned by `docs/design/database.md`;
keep the two in sync when the design changes.

Migration tracking is recorded automatically in the `schema_migrations` table (`version`, `applied_at`).

| Version | Upgrade Script | Rollback Script (`.down.sql`) | Scope | Where to apply |
| --- | --- | --- | --- | --- |
| `0001_init` | `0001_init.sql` | `0001_init.down.sql` | Baseline schema: 4 core tables, indexes, `purge_expired_records()` | Supabase Postgres (PostgreSQL 15+) |
| `0002_supabase_rls_cron` | `0002_supabase_rls_cron.sql` | `0002_supabase_rls_cron.down.sql` | RLS policies (`auth.uid()`) and the daily `pg_cron` purge job | Supabase Postgres |
| `0003_supabase_test_isolation` | `0003_supabase_test_isolation.sql` | `0003_supabase_test_isolation.down.sql` | Schema `integration_test` and role `app_test_role` for isolated tests | Supabase Postgres |
| `0004_empty_migration` | `0004_empty_migration.sql` | `0004_empty_migration.down.sql` | Empty migration verifying upgrade/downgrade capability (PS1.1.4) | Supabase Postgres |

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

Alternatively, raw SQL statements can be inspected or executed directly via `psql` or the **SQL Editor** on the Supabase Dashboard.
