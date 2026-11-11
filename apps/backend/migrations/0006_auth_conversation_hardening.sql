-- Migration 0006: PS1.3.2 hardening for auth, profile and conversation tables.
-- Source of truth: docs/DATABASE.txt, docs/design/database.md, D-08, D-18.
-- Requires 0001_init and 0005_application_schema. Does not edit either file.
-- FastAPI owns identity; no auth.uid() or Supabase Auth policy is used here.

-- ============================================================================
-- 1. PRE-CHECK: owner rows of the four P1 tables must exist in users.
--    Fails with a readable message instead of a bare FK violation.
-- ============================================================================
DO $$
DECLARE
    v_orphans BIGINT;
BEGIN
    SELECT
        (SELECT COUNT(*) FROM trip_states t
          WHERE NOT EXISTS (SELECT 1 FROM users u WHERE u.user_id = t.user_id))
      + (SELECT COUNT(*) FROM memory_items m
          WHERE NOT EXISTS (SELECT 1 FROM users u WHERE u.user_id = m.user_id))
      + (SELECT COUNT(*) FROM approval_records a
          WHERE NOT EXISTS (SELECT 1 FROM users u WHERE u.user_id = a.user_id))
      + (SELECT COUNT(*) FROM trace_events e
          WHERE e.user_id IS NOT NULL
            AND NOT EXISTS (SELECT 1 FROM users u WHERE u.user_id = e.user_id))
    INTO v_orphans;

    IF v_orphans > 0 THEN
        RAISE EXCEPTION
            'Migration 0006 aborted: % row(s) in trip_states/memory_items/approval_records/trace_events reference a user_id missing from users. Remove or reassign them before upgrading.',
            v_orphans;
    END IF;
END
$$;

-- ============================================================================
-- 2. USERS: normalized unique email, password stored only as a hash
--    (uq_users_email from 0005 + this check = case-insensitive uniqueness).
-- ============================================================================
ALTER TABLE users
    ADD CONSTRAINT ck_users_email_normalized
    CHECK (email = lower(btrim(email)) AND char_length(email) >= 3 AND position('@' IN email) > 1);

ALTER TABLE users
    ADD CONSTRAINT ck_users_password_hash_length
    CHECK (char_length(password_hash) >= 32);

ALTER TABLE users
    ADD CONSTRAINT ck_users_timestamps
    CHECK (updated_at >= created_at);

-- ============================================================================
-- 3. USER_SESSIONS: refresh token stored only as a hash, coherent lifetimes
-- ============================================================================
ALTER TABLE user_sessions
    ADD CONSTRAINT ck_user_sessions_refresh_token_hash_length
    CHECK (char_length(refresh_token_hash) >= 32);

ALTER TABLE user_sessions
    ADD CONSTRAINT ck_user_sessions_expiry
    CHECK (expires_at > created_at);

ALTER TABLE user_sessions
    ADD CONSTRAINT ck_user_sessions_revoked
    CHECK (revoked_at IS NULL OR revoked_at >= created_at);

ALTER TABLE user_sessions
    ADD CONSTRAINT ck_user_sessions_last_used
    CHECK (last_used_at IS NULL OR last_used_at >= created_at);

-- ============================================================================
-- 4. AGENT_SESSIONS / MESSAGES: archive coherence, same-owner messages,
--    stable ordering (created_at, message_id).
-- ============================================================================
ALTER TABLE agent_sessions
    ADD CONSTRAINT ck_agent_sessions_archived
    CHECK ((status = 'archived') = (archived_at IS NOT NULL));

ALTER TABLE agent_sessions
    ADD CONSTRAINT uq_agent_sessions_id_owner
    UNIQUE (agent_session_id, user_id);

ALTER TABLE messages
    DROP CONSTRAINT fk_messages_agent_session;

ALTER TABLE messages
    ADD CONSTRAINT fk_messages_agent_session_owner
    FOREIGN KEY (agent_session_id, user_id)
    REFERENCES agent_sessions (agent_session_id, user_id) ON DELETE CASCADE;

DROP INDEX idx_messages_session_created;

CREATE INDEX idx_messages_session_order
    ON messages (agent_session_id, created_at, message_id);

-- ============================================================================
-- 5. MEDIA_FILES: soft-delete cannot precede creation
-- ============================================================================
ALTER TABLE media_files
    ADD CONSTRAINT ck_media_files_deleted
    CHECK (deleted_at IS NULL OR deleted_at >= created_at);

-- ============================================================================
-- 6. OWNER FOREIGN KEYS FOR THE FOUR P1 TABLES (user_id stays VARCHAR(128)).
--    Existing indexes already lead with user_id, so no new index is needed.
-- ============================================================================
ALTER TABLE trip_states
    ADD CONSTRAINT fk_trip_states_user
    FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;

ALTER TABLE memory_items
    ADD CONSTRAINT fk_memory_items_user
    FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;

ALTER TABLE approval_records
    ADD CONSTRAINT fk_approval_records_user
    FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;

ALTER TABLE trace_events
    ADD CONSTRAINT fk_trace_events_user
    FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE;

-- ============================================================================
-- 7. RETENTION (D-08): also delete user_sessions past expires_at.
--    No TTL is introduced for messages, agent_sessions, media_files or other
--    tables without a retention decision. Return type changes, so drop first.
-- ============================================================================
DROP FUNCTION purge_expired_records(TIMESTAMPTZ);

CREATE FUNCTION purge_expired_records(p_now TIMESTAMPTZ DEFAULT NOW())
RETURNS TABLE(
    purged_trips INT,
    purged_memories INT,
    purged_approvals INT,
    purged_traces INT,
    purged_sessions INT
) LANGUAGE plpgsql AS $$
DECLARE
    v_trips INT;
    v_memories INT;
    v_approvals INT;
    v_traces INT;
    v_sessions INT;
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

    DELETE FROM user_sessions
    WHERE expires_at < p_now;
    GET DIAGNOSTICS v_sessions = ROW_COUNT;

    RETURN QUERY SELECT v_trips, v_memories, v_approvals, v_traces, v_sessions;
END;
$$;

-- ============================================================================
-- 8. D-18: revoke Data API / public access; only the FastAPI database role
--    (table owner from DATABASE_URL) keeps access. Roles that do not exist
--    (plain PostgreSQL, test schema) are skipped.
-- ============================================================================
REVOKE ALL ON FUNCTION purge_expired_records(TIMESTAMPTZ) FROM PUBLIC;

DO $$
DECLARE
    v_role TEXT;
    v_schema TEXT := current_schema();
BEGIN
    FOREACH v_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = v_role) THEN
            EXECUTE format(
                'REVOKE ALL PRIVILEGES ON TABLE users, user_sessions, user_profiles, '
                'agent_sessions, messages, media_files, trip_states, memory_items, '
                'approval_records, trace_events, trip_alerts, trip_summaries, '
                'place_reviews, review_reports, review_moderation_logs, '
                'operator_proposals, audit_access_logs, system_configs, '
                'schema_migrations FROM %I',
                v_role
            );
            EXECUTE format(
                'REVOKE ALL ON FUNCTION purge_expired_records(TIMESTAMPTZ) FROM %I',
                v_role
            );
            EXECUTE format(
                'ALTER DEFAULT PRIVILEGES IN SCHEMA %I REVOKE ALL ON TABLES FROM %I',
                v_schema, v_role
            );
            EXECUTE format(
                'ALTER DEFAULT PRIVILEGES IN SCHEMA %I REVOKE ALL ON SEQUENCES FROM %I',
                v_schema, v_role
            );
            EXECUTE format(
                'ALTER DEFAULT PRIVILEGES IN SCHEMA %I REVOKE ALL ON FUNCTIONS FROM %I',
                v_schema, v_role
            );
        END IF;
    END LOOP;
END
$$;
