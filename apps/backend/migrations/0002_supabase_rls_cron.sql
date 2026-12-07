-- Supabase-only hardening and scheduling. Apply AFTER 0001_init.sql, and only
-- when DATABASE_URL points at a Supabase Postgres instance: auth.uid() and the
-- pg_cron extension do not exist on a plain PostgreSQL server.

-- ============================================================================
-- 1. ROW LEVEL SECURITY (defense-in-depth against the public PostgREST/Data API)
--    FastAPI connects with a role that owns the tables, so RLS never blocks it.
-- ============================================================================
ALTER TABLE trip_states ENABLE ROW LEVEL SECURITY;
ALTER TABLE memory_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE approval_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE trace_events ENABLE ROW LEVEL SECURITY;

CREATE POLICY "trip_states_owner_isolation"
ON trip_states FOR ALL
USING (auth.uid()::text = user_id)
WITH CHECK (auth.uid()::text = user_id);

CREATE POLICY "memory_items_owner_isolation"
ON memory_items FOR ALL
USING (auth.uid()::text = user_id)
WITH CHECK (auth.uid()::text = user_id);

CREATE POLICY "approval_records_owner_isolation"
ON approval_records FOR ALL
USING (auth.uid()::text = user_id)
WITH CHECK (auth.uid()::text = user_id);

CREATE POLICY "trace_events_owner_isolation"
ON trace_events FOR ALL
USING (auth.uid()::text = user_id)
WITH CHECK (auth.uid()::text = user_id);

-- ============================================================================
-- 2. DAILY RETENTION PURGE AT 03:00 UTC VIA pg_cron (D-08)
-- ============================================================================
CREATE EXTENSION IF NOT EXISTS pg_cron;

SELECT cron.schedule(
    'purge-expired-records-daily',
    '0 3 * * *',
    $$SELECT purge_expired_records();$$
);
