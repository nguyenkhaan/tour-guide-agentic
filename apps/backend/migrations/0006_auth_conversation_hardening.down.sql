-- Rollback for 0006_auth_conversation_hardening.sql
-- Removes only the constraints, indexes and function changes added by 0006.
-- Never drops or alters columns or rows of trip_states, memory_items,
-- approval_records or trace_events. Revoked Data API / public privileges are
-- intentionally NOT re-granted (D-18).

-- 1. Retention function back to the 0001_init version (four counters).
DROP FUNCTION purge_expired_records(TIMESTAMPTZ);

CREATE FUNCTION purge_expired_records(p_now TIMESTAMPTZ DEFAULT NOW())
RETURNS TABLE(
    purged_trips INT,
    purged_memories INT,
    purged_approvals INT,
    purged_traces INT
) LANGUAGE plpgsql AS $$
DECLARE
    v_trips INT;
    v_memories INT;
    v_approvals INT;
    v_traces INT;
BEGIN
    DELETE FROM trace_events te
    WHERE te.expires_at < p_now
       OR (
           te.trip_id IS NOT NULL AND EXISTS (
               SELECT 1 FROM trip_states ts
               WHERE ts.trip_id = te.trip_id
                 AND (ts.deleted_at IS NOT NULL OR ts.expires_at < p_now)
           )
       );
    GET DIAGNOSTICS v_traces = ROW_COUNT;

    DELETE FROM trip_states
    WHERE (deleted_at IS NOT NULL AND deleted_at < p_now - INTERVAL '1 day')
       OR expires_at < p_now;
    GET DIAGNOSTICS v_trips = ROW_COUNT;

    DELETE FROM memory_items
    WHERE expires_at < p_now;
    GET DIAGNOSTICS v_memories = ROW_COUNT;

    DELETE FROM approval_records
    WHERE (expires_at < p_now AND status IN ('pending', 'expired'))
       OR (status IN ('consumed', 'revoked') AND created_at < p_now - INTERVAL '30 days');
    GET DIAGNOSTICS v_approvals = ROW_COUNT;

    RETURN QUERY SELECT v_trips, v_memories, v_approvals, v_traces;
END;
$$;

REVOKE ALL ON FUNCTION purge_expired_records(TIMESTAMPTZ) FROM PUBLIC;

-- 2. Owner foreign keys on the four P1 tables.
ALTER TABLE trace_events DROP CONSTRAINT IF EXISTS fk_trace_events_user;
ALTER TABLE approval_records DROP CONSTRAINT IF EXISTS fk_approval_records_user;
ALTER TABLE memory_items DROP CONSTRAINT IF EXISTS fk_memory_items_user;
ALTER TABLE trip_states DROP CONSTRAINT IF EXISTS fk_trip_states_user;

-- 3. media_files
ALTER TABLE media_files DROP CONSTRAINT IF EXISTS ck_media_files_deleted;

-- 4. messages / agent_sessions back to the 0005 shape.
DROP INDEX IF EXISTS idx_messages_session_order;

CREATE INDEX idx_messages_session_created ON messages (agent_session_id, created_at);

ALTER TABLE messages DROP CONSTRAINT IF EXISTS fk_messages_agent_session_owner;

ALTER TABLE messages
    ADD CONSTRAINT fk_messages_agent_session
    FOREIGN KEY (agent_session_id)
    REFERENCES agent_sessions (agent_session_id) ON DELETE CASCADE;

ALTER TABLE agent_sessions DROP CONSTRAINT IF EXISTS uq_agent_sessions_id_owner;
ALTER TABLE agent_sessions DROP CONSTRAINT IF EXISTS ck_agent_sessions_archived;

-- 5. user_sessions
ALTER TABLE user_sessions DROP CONSTRAINT IF EXISTS ck_user_sessions_last_used;
ALTER TABLE user_sessions DROP CONSTRAINT IF EXISTS ck_user_sessions_revoked;
ALTER TABLE user_sessions DROP CONSTRAINT IF EXISTS ck_user_sessions_expiry;
ALTER TABLE user_sessions DROP CONSTRAINT IF EXISTS ck_user_sessions_refresh_token_hash_length;

-- 6. users
ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_timestamps;
ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_password_hash_length;
ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_email_normalized;
