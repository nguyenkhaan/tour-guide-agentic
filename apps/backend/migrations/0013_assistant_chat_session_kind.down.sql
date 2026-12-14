ALTER TABLE agent_sessions
    DROP CONSTRAINT ck_agent_sessions_assistant_no_trip,
    DROP CONSTRAINT ck_agent_sessions_kind,
    ADD CONSTRAINT ck_agent_sessions_kind CHECK (kind IN ('place_qa', 'trip_companion'));
