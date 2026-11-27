-- Dropping `kind` would silently turn trip companion conversations into place Q&A sessions
-- after a later re-upgrade (D-27). Refuse while any exist; archive-and-delete them first.
DO $$
DECLARE
    v_companions INTEGER;
BEGIN
    SELECT COUNT(*) INTO v_companions FROM agent_sessions WHERE kind = 'trip_companion';
    IF v_companions > 0 THEN
        RAISE EXCEPTION
            'Rollback of 0010 aborted: % trip_companion session(s) would lose their kind. Delete them (and their messages) before downgrading.',
            v_companions;
    END IF;
END
$$;

DROP INDEX IF EXISTS uq_agent_sessions_trip_companion_active;
ALTER TABLE agent_sessions DROP CONSTRAINT IF EXISTS ck_agent_sessions_companion_trip;
ALTER TABLE agent_sessions DROP CONSTRAINT IF EXISTS ck_agent_sessions_kind;
ALTER TABLE agent_sessions DROP COLUMN IF EXISTS kind;
