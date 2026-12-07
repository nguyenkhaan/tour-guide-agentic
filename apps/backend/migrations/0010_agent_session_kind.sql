-- D-27: separate place Q&A sessions from the trip companion conversation.
ALTER TABLE agent_sessions
    ADD COLUMN kind VARCHAR(32) NOT NULL DEFAULT 'place_qa';

ALTER TABLE agent_sessions
    ADD CONSTRAINT ck_agent_sessions_kind
    CHECK (kind IN ('place_qa', 'trip_companion'));

ALTER TABLE agent_sessions
    ADD CONSTRAINT ck_agent_sessions_companion_trip
    CHECK (kind <> 'trip_companion' OR trip_id IS NOT NULL);

-- One active companion conversation per trip.
CREATE UNIQUE INDEX uq_agent_sessions_trip_companion_active
    ON agent_sessions (user_id, trip_id)
    WHERE kind = 'trip_companion' AND status = 'active';
