-- Expand the four-table persistence baseline to the approved 18-table
-- application schema. FastAPI owns authentication and authorization;
-- Supabase is used only as managed PostgreSQL.

DROP POLICY IF EXISTS "trip_states_owner_isolation" ON trip_states;
DROP POLICY IF EXISTS "memory_items_owner_isolation" ON memory_items;
DROP POLICY IF EXISTS "approval_records_owner_isolation" ON approval_records;
DROP POLICY IF EXISTS "trace_events_owner_isolation" ON trace_events;

ALTER TABLE trip_states DISABLE ROW LEVEL SECURITY;
ALTER TABLE memory_items DISABLE ROW LEVEL SECURITY;
ALTER TABLE approval_records DISABLE ROW LEVEL SECURITY;
ALTER TABLE trace_events DISABLE ROW LEVEL SECURITY;

CREATE TABLE users (
    user_id VARCHAR(128) PRIMARY KEY,
    email VARCHAR(320) NOT NULL,
    password_hash TEXT NOT NULL,
    role VARCHAR(32) NOT NULL DEFAULT 'user',
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT uq_users_email UNIQUE (email),
    CONSTRAINT ck_users_role CHECK (role IN ('user', 'operator', 'admin')),
    CONSTRAINT ck_users_status CHECK (status IN ('active', 'disabled', 'banned'))
);

CREATE INDEX idx_users_email ON users (email);

CREATE TABLE user_sessions (
    session_id UUID PRIMARY KEY,
    user_id VARCHAR(128) NOT NULL,
    refresh_token_hash TEXT NOT NULL,
    device_label VARCHAR(128) NULL,
    created_at TIMESTAMPTZ NOT NULL,
    last_used_at TIMESTAMPTZ NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ NULL,
    CONSTRAINT fk_user_sessions_user
        FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT uq_user_sessions_refresh_token_hash UNIQUE (refresh_token_hash)
);

CREATE INDEX idx_user_sessions_user_expiry ON user_sessions (user_id, expires_at);
CREATE INDEX idx_user_sessions_expiry ON user_sessions (expires_at);

CREATE TABLE user_profiles (
    user_id VARCHAR(128) PRIMARY KEY,
    display_name VARCHAR(255) NULL,
    preferences_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    default_budget_vnd BIGINT NULL,
    locale VARCHAR(16) NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT fk_user_profiles_user
        FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT ck_user_profiles_budget
        CHECK (default_budget_vnd IS NULL OR default_budget_vnd >= 0)
);

CREATE TABLE agent_sessions (
    agent_session_id UUID PRIMARY KEY,
    user_id VARCHAR(128) NOT NULL,
    destination_id VARCHAR(64) NULL,
    title VARCHAR(255) NULL,
    summary TEXT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    archived_at TIMESTAMPTZ NULL,
    CONSTRAINT fk_agent_sessions_user
        FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT ck_agent_sessions_status CHECK (status IN ('active', 'archived'))
);

CREATE INDEX idx_agent_sessions_user_updated
    ON agent_sessions (user_id, updated_at DESC);
CREATE INDEX idx_agent_sessions_user_destination_updated
    ON agent_sessions (user_id, destination_id, updated_at DESC);

CREATE TABLE messages (
    message_id UUID PRIMARY KEY,
    agent_session_id UUID NOT NULL,
    user_id VARCHAR(128) NOT NULL,
    role VARCHAR(32) NOT NULL,
    content TEXT NOT NULL,
    citations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    run_id VARCHAR(128) NULL,
    created_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT fk_messages_agent_session
        FOREIGN KEY (agent_session_id)
        REFERENCES agent_sessions(agent_session_id) ON DELETE CASCADE,
    CONSTRAINT fk_messages_user
        FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT ck_messages_role CHECK (role IN ('user', 'assistant', 'system', 'tool'))
);

CREATE INDEX idx_messages_session_created ON messages (agent_session_id, created_at);
CREATE INDEX idx_messages_user_created ON messages (user_id, created_at DESC);

CREATE TABLE media_files (
    media_file_id UUID PRIMARY KEY,
    user_id VARCHAR(128) NOT NULL,
    message_id UUID NULL,
    object_key VARCHAR(500) NOT NULL,
    original_filename VARCHAR(255) NULL,
    mime_type VARCHAR(127) NOT NULL,
    byte_size BIGINT NOT NULL,
    purpose VARCHAR(32) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    deleted_at TIMESTAMPTZ NULL,
    CONSTRAINT fk_media_files_user
        FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_media_files_message
        FOREIGN KEY (message_id) REFERENCES messages(message_id) ON DELETE SET NULL,
    CONSTRAINT uq_media_files_object_key UNIQUE (object_key),
    CONSTRAINT ck_media_files_byte_size CHECK (byte_size >= 0)
);

CREATE INDEX idx_media_files_user_created ON media_files (user_id, created_at DESC);

CREATE TABLE trip_alerts (
    trip_alert_id UUID PRIMARY KEY,
    trip_id UUID NOT NULL,
    user_id VARCHAR(128) NOT NULL,
    destination_id VARCHAR(64) NOT NULL,
    alert_type VARCHAR(64) NOT NULL,
    severity VARCHAR(32) NOT NULL,
    message TEXT NOT NULL,
    source_ref VARCHAR(500) NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'open',
    created_at TIMESTAMPTZ NOT NULL,
    resolved_at TIMESTAMPTZ NULL,
    CONSTRAINT fk_trip_alerts_trip
        FOREIGN KEY (trip_id) REFERENCES trip_states(trip_id) ON DELETE CASCADE,
    CONSTRAINT ck_trip_alerts_severity CHECK (severity IN ('info', 'warning', 'critical')),
    CONSTRAINT ck_trip_alerts_status CHECK (status IN ('open', 'resolved', 'dismissed'))
);

CREATE INDEX idx_trip_alerts_trip_created ON trip_alerts (trip_id, created_at DESC);
CREATE INDEX idx_trip_alerts_owner_status
    ON trip_alerts (user_id, destination_id, status);

CREATE TABLE trip_summaries (
    trip_id UUID PRIMARY KEY,
    user_id VARCHAR(128) NOT NULL,
    destination_id VARCHAR(64) NOT NULL,
    summary TEXT NOT NULL,
    generated_from_version INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT fk_trip_summaries_trip
        FOREIGN KEY (trip_id) REFERENCES trip_states(trip_id) ON DELETE CASCADE,
    CONSTRAINT ck_trip_summaries_version CHECK (generated_from_version >= 1)
);

CREATE INDEX idx_trip_summaries_owner_created
    ON trip_summaries (user_id, destination_id, created_at DESC);

CREATE TABLE place_reviews (
    place_review_id UUID PRIMARY KEY,
    user_id VARCHAR(128) NOT NULL,
    destination_id VARCHAR(64) NOT NULL,
    poi_id VARCHAR(128) NOT NULL,
    rating SMALLINT NULL,
    body TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT fk_place_reviews_user
        FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT ck_place_reviews_rating CHECK (rating IS NULL OR rating BETWEEN 1 AND 5),
    CONSTRAINT ck_place_reviews_status
        CHECK (status IN ('private', 'pending', 'public', 'rejected', 'hidden'))
);

CREATE INDEX idx_place_reviews_public_lookup
    ON place_reviews (destination_id, poi_id, status, created_at DESC);
CREATE INDEX idx_place_reviews_user_created ON place_reviews (user_id, created_at DESC);

CREATE TABLE review_reports (
    review_report_id UUID PRIMARY KEY,
    place_review_id UUID NOT NULL,
    reporter_user_id VARCHAR(128) NOT NULL,
    reason VARCHAR(32) NOT NULL,
    detail TEXT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'open',
    created_at TIMESTAMPTZ NOT NULL,
    resolved_at TIMESTAMPTZ NULL,
    CONSTRAINT fk_review_reports_review
        FOREIGN KEY (place_review_id)
        REFERENCES place_reviews(place_review_id) ON DELETE CASCADE,
    CONSTRAINT fk_review_reports_reporter
        FOREIGN KEY (reporter_user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT uq_review_reports_review_reporter
        UNIQUE (place_review_id, reporter_user_id),
    CONSTRAINT ck_review_reports_reason
        CHECK (reason IN ('spam', 'abuse', 'irrelevant', 'false_information', 'other')),
    CONSTRAINT ck_review_reports_status
        CHECK (status IN ('open', 'reviewing', 'resolved', 'rejected'))
);

CREATE INDEX idx_review_reports_status_created ON review_reports (status, created_at);

CREATE TABLE review_moderation_logs (
    review_moderation_log_id UUID PRIMARY KEY,
    place_review_id UUID NOT NULL,
    moderator_user_id VARCHAR(128) NOT NULL,
    action VARCHAR(32) NOT NULL,
    reason TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT fk_review_moderation_logs_review
        FOREIGN KEY (place_review_id)
        REFERENCES place_reviews(place_review_id) ON DELETE CASCADE,
    CONSTRAINT fk_review_moderation_logs_moderator
        FOREIGN KEY (moderator_user_id) REFERENCES users(user_id),
    CONSTRAINT ck_review_moderation_logs_action
        CHECK (action IN ('approve', 'reject', 'hide', 'restore'))
);

CREATE INDEX idx_review_moderation_logs_review_created
    ON review_moderation_logs (place_review_id, created_at);
CREATE INDEX idx_review_moderation_logs_moderator_created
    ON review_moderation_logs (moderator_user_id, created_at DESC);

CREATE TABLE operator_proposals (
    operator_proposal_id UUID PRIMARY KEY,
    submitted_by_user_id VARCHAR(128) NOT NULL,
    destination_id VARCHAR(64) NULL,
    proposal_type VARCHAR(64) NOT NULL,
    payload JSONB NOT NULL,
    rationale TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    reviewed_by_user_id VARCHAR(128) NULL,
    created_at TIMESTAMPTZ NOT NULL,
    reviewed_at TIMESTAMPTZ NULL,
    CONSTRAINT fk_operator_proposals_submitter
        FOREIGN KEY (submitted_by_user_id) REFERENCES users(user_id),
    CONSTRAINT fk_operator_proposals_reviewer
        FOREIGN KEY (reviewed_by_user_id) REFERENCES users(user_id),
    CONSTRAINT ck_operator_proposals_status
        CHECK (status IN ('pending', 'approved', 'rejected', 'withdrawn'))
);

CREATE INDEX idx_operator_proposals_status_created
    ON operator_proposals (status, created_at);
CREATE INDEX idx_operator_proposals_destination_created
    ON operator_proposals (destination_id, created_at DESC);

CREATE TABLE audit_access_logs (
    audit_access_log_id UUID PRIMARY KEY,
    actor_user_id VARCHAR(128) NULL,
    subject_user_id VARCHAR(128) NULL,
    action VARCHAR(64) NOT NULL,
    resource_type VARCHAR(64) NOT NULL,
    resource_id VARCHAR(128) NULL,
    outcome VARCHAR(32) NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT ck_audit_access_logs_outcome CHECK (outcome IN ('allowed', 'denied', 'error'))
);

CREATE INDEX idx_audit_access_logs_actor_created
    ON audit_access_logs (actor_user_id, created_at DESC);
CREATE INDEX idx_audit_access_logs_subject_created
    ON audit_access_logs (subject_user_id, created_at DESC);
CREATE INDEX idx_audit_access_logs_resource_created
    ON audit_access_logs (resource_type, resource_id, created_at DESC);

CREATE TABLE system_configs (
    config_key VARCHAR(128) PRIMARY KEY,
    value_json JSONB NOT NULL,
    description TEXT NOT NULL,
    updated_by_user_id VARCHAR(128) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT fk_system_configs_updater
        FOREIGN KEY (updated_by_user_id) REFERENCES users(user_id)
);

REVOKE ALL PRIVILEGES ON TABLE
    users,
    user_sessions,
    user_profiles,
    agent_sessions,
    messages,
    media_files,
    trip_states,
    memory_items,
    approval_records,
    trace_events,
    trip_alerts,
    trip_summaries,
    place_reviews,
    review_reports,
    review_moderation_logs,
    operator_proposals,
    audit_access_logs,
    system_configs
FROM anon, authenticated;
