# Backend Migrations

Plain SQL migrations applied in filename order against the Supabase Postgres instance in
`DATABASE_URL`. The schema is owned by `docs/design/database.md`; keep the two
in sync when the design changes.

| File | Scope | Where to apply |
| --- | --- | --- |
| `0001_init.sql` | Baseline schema: 4 core tables, indexes, `purge_expired_records()` | Supabase Postgres (PostgreSQL 15+) |
| `0002_supabase_rls_cron.sql` | RLS policies (`auth.uid()`) and the daily `pg_cron` purge job | Supabase Postgres |

Applying with `psql`:

```sh
export $(grep -v '^#' .env | xargs)
psql "$DATABASE_URL" -f migrations/0001_init.sql
psql "$DATABASE_URL" -f migrations/0002_supabase_rls_cron.sql
```

Alternatively, copy and execute the SQL statements in the **SQL Editor** on the Supabase Dashboard.

Retention is the skeleton `purge_expired_records(p_now)`; the data-ownership
phase completes scheduling and verification (fixed-clock integration tests call
it via `scripts/run_retention.py` or direct SQL).
