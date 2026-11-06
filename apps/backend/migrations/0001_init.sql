-- Baseline schema migration for the Tour Guide Agent MVP.
-- Source of truth: docs/design/database.md (sections 6 and 7).
-- Apply order: 0001_init.sql first (works on any PostgreSQL 15+),
-- then 0002_supabase_rls_cron.sql only on a Supabase Postgres instance.

-- Extension providing gen_random_uuid() on PostgreSQL 15+.
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ============================================================================
-- 1. TRIP_STATES (UC-01, UC-02, UC-04, UC-06)
-- ============================================================================
CREATE TABLE IF NOT EXISTS trip_states (
    trip_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(128) NOT NULL,
    destination_id VARCHAR(64) NULL,
    requested_destination VARCHAR(255) NULL,
    title VARCHAR(255) NULL,
    start_date DATE NULL,
    end_date DATE NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'draft',
    version INTEGER NOT NULL DEFAULT 1,
    state_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ NULL,
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '30 days'),

    CONSTRAINT ck_trip_dates CHECK (
        end_date IS NULL OR start_date IS NULL OR (
            end_date >= start_date AND (end_date - start_date) <= 4
        )
    ),
    CONSTRAINT ck_trip_status CHECK (
        status IN ('draft', 'planned', 'in_progress', 'completed', 'cancelled')
    ),
    CONSTRAINT ck_trip_destination_by_status CHECK (
        (status IN ('draft', 'cancelled')) OR
        (status IN ('planned', 'in_progress', 'completed') AND destination_id IS NOT NULL)
    ),
    CONSTRAINT ck_trip_version_positive CHECK (version >= 1)
);

CREATE INDEX IF NOT EXISTS idx_trip_states_user_active
    ON trip_states (user_id, updated_at DESC)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_trip_states_user_dest
    ON trip_states (user_id, destination_id)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_trip_states_expiry
    ON trip_states (expires_at, deleted_at);

-- ============================================================================
-- 2. MEMORY_ITEMS (UC-07)
-- ============================================================================
CREATE TABLE IF NOT EXISTS memory_items (
    memory_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(128) NOT NULL,
    scope VARCHAR(32) NOT NULL,
    destination_id VARCHAR(64) NULL,
    kind VARCHAR(64) NOT NULL,
    sensitivity VARCHAR(32) NOT NULL DEFAULT 'normal',
    value JSONB NOT NULL,
    source TEXT NOT NULL,
    consent_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,

    CONSTRAINT ck_memory_scope CHECK (
        (scope = 'global' AND destination_id IS NULL) OR
        (scope = 'destination' AND destination_id IS NOT NULL)
    ),
    CONSTRAINT ck_memory_sensitivity CHECK (
        (sensitivity = 'normal') OR
        (sensitivity = 'sensitive' AND consent_at IS NOT NULL)
    ),
    CONSTRAINT ck_memory_kind CHECK (
        kind IN ('dietary_allergy', 'food_preference', 'pace', 'mobility', 'visited_poi', 'general_note')
    )
);

CREATE INDEX IF NOT EXISTS idx_memory_items_active_lookup
    ON memory_items (user_id, scope, destination_id, expires_at);

CREATE INDEX IF NOT EXISTS idx_memory_items_user_kind
    ON memory_items (user_id, kind);

CREATE INDEX IF NOT EXISTS idx_memory_items_expiry
    ON memory_items (expires_at);

-- ============================================================================
-- 3. APPROVAL_RECORDS (Mock Booking Human Approval Gate)
-- ============================================================================
CREATE TABLE IF NOT EXISTS approval_records (
    approval_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(128) NOT NULL,
    trip_id UUID NOT NULL,
    destination_id VARCHAR(64) NOT NULL,
    action VARCHAR(32) NOT NULL,
    hold_id VARCHAR(128) NULL,
    booking_id VARCHAR(128) NULL,
    displayed_price_vnd BIGINT NOT NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '10 minutes'),
    used_at TIMESTAMPTZ NULL,

    CONSTRAINT fk_approval_trip
        FOREIGN KEY (trip_id) REFERENCES trip_states(trip_id) ON DELETE CASCADE,
    CONSTRAINT uq_approval_idempotency
        UNIQUE (user_id, idempotency_key),
    CONSTRAINT ck_approval_action
        CHECK (action IN ('confirm', 'cancel')),
    CONSTRAINT ck_approval_target
        CHECK (
            (action = 'confirm' AND hold_id IS NOT NULL) OR
            (action = 'cancel' AND (booking_id IS NOT NULL OR hold_id IS NOT NULL))
        ),
    CONSTRAINT ck_approval_price_non_negative
        CHECK (displayed_price_vnd >= 0),
    CONSTRAINT ck_approval_status
        CHECK (status IN ('pending', 'consumed', 'expired', 'revoked'))
);

CREATE INDEX IF NOT EXISTS idx_approval_records_verify
    ON approval_records (approval_id, user_id, destination_id, status);

CREATE INDEX IF NOT EXISTS idx_approval_records_trip
    ON approval_records (trip_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_approval_records_expiry
    ON approval_records (expires_at, status);

-- ============================================================================
-- 4. TRACE_EVENTS (Observability, UC-06 Coordination & Eval Runner)
-- ============================================================================
CREATE TABLE IF NOT EXISTS trace_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id VARCHAR(128) NOT NULL,
    trip_id UUID NULL,
    user_id VARCHAR(128) NULL,
    destination_id VARCHAR(64) NULL,
    node VARCHAR(64) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '14 days'),

    CONSTRAINT ck_trace_event_type CHECK (
        event_type IN (
            'workflow_step', 'model_call', 'tool_call', 'skill_call',
            'validator_run', 'review_finding', 'approval_decision',
            'checkpoint', 'compaction', 'guardrail', 'error'
        )
    )
);

CREATE INDEX IF NOT EXISTS idx_trace_events_run
    ON trace_events (run_id, created_at ASC);

CREATE INDEX IF NOT EXISTS idx_trace_events_trip
    ON trace_events (trip_id, created_at ASC)
    WHERE trip_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_trace_events_user_dest
    ON trace_events (user_id, destination_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_trace_events_expiry
    ON trace_events (expires_at);

-- ============================================================================
-- 5. RETENTION PURGE FUNCTION (D-08) — skeleton completed in the data
--    ownership phase; callable via pg_cron or scripts/run_retention.py.
-- ============================================================================
CREATE OR REPLACE FUNCTION purge_expired_records(p_now TIMESTAMPTZ DEFAULT NOW())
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
    -- 1. Delete trace_events past the 14-day TTL or attached to a
    --    soft-deleted / expired trip.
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

    -- 2. Hard-delete trips soft-deleted more than 1 day ago or past their
    --    30-day TTL; ON DELETE CASCADE removes their approval_records.
    DELETE FROM trip_states
    WHERE (deleted_at IS NOT NULL AND deleted_at < p_now - INTERVAL '1 day')
       OR expires_at < p_now;
    GET DIAGNOSTICS v_trips = ROW_COUNT;

    -- 3. Delete expired memory items (90 days normal / 30 days sensitive).
    DELETE FROM memory_items
    WHERE expires_at < p_now;
    GET DIAGNOSTICS v_memories = ROW_COUNT;

    -- 4. Delete expired pending approvals and consumed/revoked records
    --    older than 30 days.
    DELETE FROM approval_records
    WHERE (expires_at < p_now AND status IN ('pending', 'expired'))
       OR (status IN ('consumed', 'revoked') AND created_at < p_now - INTERVAL '30 days');
    GET DIAGNOSTICS v_approvals = ROW_COUNT;

    RETURN QUERY SELECT v_trips, v_memories, v_approvals, v_traces;
END;
$$;
