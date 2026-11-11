-- Rollback for 0007_trip_state_checkpoint.sql
-- Removes only the constraints, trigger and function added by 0007 and
-- restores the single-column trip foreign keys from 0001/0005.
-- Never drops or alters columns or rows.

-- 1. trace_events
ALTER TABLE trace_events DROP CONSTRAINT IF EXISTS ck_trace_events_trip_owner;

-- 2. trip_summaries
DROP TRIGGER IF EXISTS trg_trip_summaries_version ON trip_summaries;
DROP FUNCTION IF EXISTS check_trip_summary_version();

ALTER TABLE trip_summaries DROP CONSTRAINT IF EXISTS fk_trip_summaries_trip_owner;

ALTER TABLE trip_summaries
    ADD CONSTRAINT fk_trip_summaries_trip
    FOREIGN KEY (trip_id) REFERENCES trip_states (trip_id) ON DELETE CASCADE;

-- 3. trip_alerts
ALTER TABLE trip_alerts DROP CONSTRAINT IF EXISTS ck_trip_alerts_resolved;
ALTER TABLE trip_alerts DROP CONSTRAINT IF EXISTS fk_trip_alerts_trip_owner;

ALTER TABLE trip_alerts
    ADD CONSTRAINT fk_trip_alerts_trip
    FOREIGN KEY (trip_id) REFERENCES trip_states (trip_id) ON DELETE CASCADE;

-- 4. approval_records
ALTER TABLE approval_records DROP CONSTRAINT IF EXISTS ck_approval_records_lifetime;
ALTER TABLE approval_records DROP CONSTRAINT IF EXISTS ck_approval_records_used_at;
ALTER TABLE approval_records DROP CONSTRAINT IF EXISTS fk_approval_records_trip_owner;

ALTER TABLE approval_records
    ADD CONSTRAINT fk_approval_trip
    FOREIGN KEY (trip_id) REFERENCES trip_states (trip_id) ON DELETE CASCADE;

-- 5. trip_states (after every referencing FK is gone)
ALTER TABLE trip_states DROP CONSTRAINT IF EXISTS uq_trip_states_id_owner_destination;
