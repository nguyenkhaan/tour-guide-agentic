# Backend

FastAPI service for the Tour Guide Agent MVP (Python 3.12, SQLAlchemy async + asyncpg).

## Setup

```sh
uv sync
cp .env.example .env   # then fill DATABASE_URL and JWT_SECRET; .env is never committed
```

## Database (Supabase Postgres)

The project uses a managed **Supabase Postgres** instance (PostgreSQL 15+) for state, memory, approvals, and traces (per D-04):

1. Retrieve the connection string from your Supabase Dashboard: **Project Settings** → **Database** → **Connection string** (URI).
   - Use the **Connection Pooler** (IPv4 supported).
   - Port `5432` for session mode:
     ```
     DATABASE_URL=postgresql://postgres.<project-ref>:<db-password>@aws-0-<region>.pooler.supabase.com:5432/postgres
     ```
   - Port `6543` for transaction mode (add `?pgbouncer=true` to disable prepared-statement caching):
     ```
     DATABASE_URL=postgresql://postgres.<project-ref>:<db-password>@aws-0-<region>.pooler.supabase.com:6543/postgres?pgbouncer=true
     ```

2. Apply the schema migrations (see `migrations/README.md`):
   ```sh
   export $(grep -v '^#' .env | xargs)
   psql "$DATABASE_URL" -f migrations/0001_init.sql
   psql "$DATABASE_URL" -f migrations/0002_supabase_rls_cron.sql
   ```
   *(Alternatively, execute the SQL statements in the Supabase Dashboard **SQL Editor**).*

## Database Architecture

- Connection is a single `DATABASE_URL` connection string (see `docs/design/database.md`).
  `src/db.py` rewrites `postgresql://` / `postgres://` to `postgresql+asyncpg://`,
  maps `sslmode=` to an asyncpg SSL context, and disables prepared-statement caching
  for `pgbouncer=true` (Supabase pooler) URLs.
- `get_db()` yields one request-scoped `AsyncSession`; services own the transaction.
- Persistence models in `src/models/` mirror the four MVP tables: `trip_states`,
  `memory_items`, `approval_records`, `trace_events`.
- Schema migrations live in `migrations/` — see `migrations/README.md` for apply order.
- The retention purge job (D-08) is scheduled on Supabase via `pg_cron` (see `migrations/0002_supabase_rls_cron.sql`),
  and can also be executed manually via `uv run python scripts/run_retention.py` calling `purge_expired_records()`.

## Vector Store (Qdrant Cloud)

The project uses **Qdrant Cloud Free** for cross-lingual knowledge retrieval and narration with citations (UC-03, per D-05).
FastAPI is the sole layer connecting to Qdrant Cloud via HTTPS and API key.

### Configuration
1. Retrieve cluster credentials from Qdrant Cloud Console:
   - **Cluster URL:** `https://<cluster-id>.<region>.cloud.qdrant.io:6333`
   - **API Key:** Under Data Access Control / API Keys.
2. Put them in your local `.env` (never commit keys to git):
   ```env
   QDRANT_URL=https://<cluster-id>.<region>.cloud.qdrant.io:6333
   QDRANT_API_KEY=<your-api-key>
   ```
3. Test connection safely:
   ```sh
   uv run python scripts/check_qdrant.py
   ```

### Cluster Recreate Runbook
Because free tier clusters can be suspended after 1 week of inactivity or deleted after 4 weeks, Qdrant is treated as a **reproducible index**, while authoritative corpus and manifests live in repo (`data/`):

1. **Create new cluster:** In Qdrant Cloud Console, create a new 1-node Free Tier cluster.
2. **Issue API key:** Generate a cluster API key with read/write access.
3. **Update secrets:** Update `QDRANT_URL` and `QDRANT_API_KEY` in `apps/backend/.env` and CI/Cloud secret stores.
4. **Verify connectivity:** Run `uv run python scripts/check_qdrant.py` (ensure exit code 0).
5. **Collection schema:** When initializing collections (Phase 2.2):
   - Vector configuration: `size=768`, `distance=Distance.COSINE` (aligned with Gemini Embedding 2).
   - Mandatory payload indexes: `destination_id` (keyword), `poi_id` (keyword), `lang` (keyword), `doc_id` (keyword).
6. **Re-ingest corpus:** Run the idempotent ingestion script from `data/destinations/<destination_id>/...` and verify UC-03 eval before serving traffic.

## Commands

```sh
uv run python main.py                                   # start the API on :4000
uv run python scripts/check_qdrant.py                   # test Qdrant Cloud connection
uv run python scripts/check_db.py                       # test Supabase connection

# Run offline unit test suite (fast, <1s, 0 database calls)
uv run python -m unittest tests.test_app tests.test_db tests.test_models tests.test_retention tests.test_qdrant tests.test_mock_services_and_eval tests.test_setup_test_db

# Run isolated database integration tests on Supabase shared dev (schema: integration_test)
uv run python -m unittest discover -s tests/integration -t . -p "test_*.py" -v

# Setup / migrate isolated test schema and role on Supabase shared dev
uv run python scripts/setup_test_db.py
```
