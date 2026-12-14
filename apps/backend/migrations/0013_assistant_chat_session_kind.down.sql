-- Removing 'assistant_chat' would invalidate existing general travel chat sessions (D-29).
-- Refuse rollback while any exist; archive/export and manually delete them (and their messages) first.
DO $$
DECLARE
    v_assistant_sessions INTEGER;
BEGIN
    SELECT COUNT(*) INTO v_assistant_sessions
    FROM agent_sessions
    WHERE kind = 'assistant_chat';
    IF v_assistant_sessions > 0 THEN
        RAISE EXCEPTION
            'Rollback of 0013 aborted: % assistant_chat session(s) would lose their kind. Manually remove them (and their messages) before downgrading.',
            v_assistant_sessions;
    END IF;
END
$$;

ALTER TABLE agent_sessions DROP CONSTRAINT IF EXISTS ck_agent_sessions_assistant_no_trip;
ALTER TABLE agent_sessions DROP CONSTRAINT IF EXISTS ck_agent_sessions_kind;
ALTER TABLE agent_sessions
    ADD CONSTRAINT ck_agent_sessions_kind
    CHECK (kind IN ('place_qa', 'trip_companion'));
