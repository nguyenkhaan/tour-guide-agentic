-- Rollback for 0002_supabase_rls_cron.sql
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_extension WHERE extname = 'pg_cron'
    ) THEN
        PERFORM cron.unschedule('purge-expired-records-daily');
    END IF;
EXCEPTION WHEN OTHERS THEN
    -- Ignore if cron job does not exist or pg_cron is not configured
    NULL;
END $$;

DROP POLICY IF EXISTS "trip_states_owner_isolation" ON trip_states;
DROP POLICY IF EXISTS "memory_items_owner_isolation" ON memory_items;
DROP POLICY IF EXISTS "approval_records_owner_isolation" ON approval_records;
DROP POLICY IF EXISTS "trace_events_owner_isolation" ON trace_events;

ALTER TABLE IF EXISTS trip_states DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS memory_items DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS approval_records DISABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS trace_events DISABLE ROW LEVEL SECURITY;
