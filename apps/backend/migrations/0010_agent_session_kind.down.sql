DROP INDEX IF EXISTS uq_agent_sessions_trip_companion_active;
ALTER TABLE agent_sessions DROP CONSTRAINT IF EXISTS ck_agent_sessions_companion_trip;
ALTER TABLE agent_sessions DROP CONSTRAINT IF EXISTS ck_agent_sessions_kind;
ALTER TABLE agent_sessions DROP COLUMN IF EXISTS kind;
