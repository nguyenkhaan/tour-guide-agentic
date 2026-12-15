DROP INDEX IF EXISTS idx_trace_events_owner_feature_created;
ALTER TABLE trace_events DROP CONSTRAINT IF EXISTS ck_trace_events_feature;
ALTER TABLE trace_events DROP COLUMN IF EXISTS feature;
