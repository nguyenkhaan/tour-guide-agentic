ALTER TABLE agent_sessions
    ADD COLUMN trip_id UUID NULL;

ALTER TABLE agent_sessions
    ADD CONSTRAINT ck_agent_sessions_trip_destination
    CHECK (trip_id IS NULL OR destination_id IS NOT NULL);

ALTER TABLE agent_sessions
    ADD CONSTRAINT fk_agent_sessions_trip_owner
    FOREIGN KEY (trip_id, user_id, destination_id)
    REFERENCES trip_states (trip_id, user_id, destination_id)
    ON DELETE CASCADE;

CREATE INDEX idx_agent_sessions_user_trip_updated
    ON agent_sessions (user_id, trip_id, updated_at DESC);
