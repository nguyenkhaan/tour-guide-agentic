DROP INDEX IF EXISTS idx_agent_sessions_user_trip_updated;
ALTER TABLE agent_sessions DROP CONSTRAINT IF EXISTS fk_agent_sessions_trip_owner;
ALTER TABLE agent_sessions DROP CONSTRAINT IF EXISTS ck_agent_sessions_trip_destination;
ALTER TABLE agent_sessions DROP COLUMN IF EXISTS trip_id;
