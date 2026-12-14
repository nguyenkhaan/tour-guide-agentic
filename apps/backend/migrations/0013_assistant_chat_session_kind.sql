ALTER TABLE agent_sessions
    DROP CONSTRAINT ck_agent_sessions_kind,
    ADD CONSTRAINT ck_agent_sessions_kind
        CHECK (kind IN ('place_qa', 'trip_companion', 'assistant_chat')),
    ADD CONSTRAINT ck_agent_sessions_assistant_no_trip
        CHECK (kind <> 'assistant_chat' OR (trip_id IS NULL AND destination_id IS NULL));
