-- D-29: add unpinned assistant_chat session kind (trip_id and destination_id must be NULL).
ALTER TABLE agent_sessions
    DROP CONSTRAINT IF EXISTS ck_agent_sessions_kind;

ALTER TABLE agent_sessions
    ADD CONSTRAINT ck_agent_sessions_kind
    CHECK (kind IN ('place_qa', 'trip_companion', 'assistant_chat'));

ALTER TABLE agent_sessions
    ADD CONSTRAINT ck_agent_sessions_assistant_no_trip
    CHECK (
        kind <> 'assistant_chat'
        OR (trip_id IS NULL AND destination_id IS NULL)
    );
