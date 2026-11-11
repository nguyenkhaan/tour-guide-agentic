-- Migration 0007: PS2.3.1 state/checkpoint hardening.
-- Source of truth: docs/DATABASE.txt, docs/design/database.md, D-08, D-18.
-- Requires 0001_init, 0005_application_schema and 0006_auth_conversation_hardening.
-- Does not edit any applied migration. No column is added, dropped or retyped.
--
-- Scope:
--   * approval_records, trip_alerts, trip_summaries must carry the same owner
--     (user_id) and destination_id as their parent trip (composite FK).
--   * approval_records: used_at is set exactly when the token is consumed,
--     and only inside its lifetime.
--   * trip_alerts: resolved_at is coherent with status.
--   * trip_summaries: a snapshot is accepted only when generated_from_version
--     equals the current trip_states.version (state_json stays the authority).
--   * trace_events: a trace attached to a trip always has an owner.
-- Retention is unchanged: trip_alerts/trip_summaries/approval_records leave
-- with their trip through ON DELETE CASCADE inside purge_expired_records()
-- (0006), which already deletes trips after 30 days and traces after 14 days.

-- ============================================================================
-- 1. PRE-CHECK: child rows must match the owner and destination of their trip.
--    Fails with a readable message instead of a bare FK violation.
-- ============================================================================
DO $$
DECLARE
    v_mismatched BIGINT;
BEGIN
    SELECT
        (SELECT COUNT(*) FROM approval_records a
          WHERE NOT EXISTS (
              SELECT 1 FROM trip_states t
               WHERE t.trip_id = a.trip_id
                 AND t.user_id = a.user_id
                 AND t.destination_id = a.destination_id))
      + (SELECT COUNT(*) FROM trip_alerts al
          WHERE NOT EXISTS (
              SELECT 1 FROM trip_states t
               WHERE t.trip_id = al.trip_id
                 AND t.user_id = al.user_id
                 AND t.destination_id = al.destination_id))
      + (SELECT COUNT(*) FROM trip_summaries s
          WHERE NOT EXISTS (
              SELECT 1 FROM trip_states t
               WHERE t.trip_id = s.trip_id
                 AND t.user_id = s.user_id
                 AND t.destination_id = s.destination_id))
    INTO v_mismatched;

    IF v_mismatched > 0 THEN
        RAISE EXCEPTION
            'Migration 0007 aborted: % row(s) in approval_records/trip_alerts/trip_summaries do not match the user_id and destination_id of their trip_states row. Remove or fix them before upgrading.',
            v_mismatched;
    END IF;
END
$$;

-- ============================================================================
-- 2. TRIP_STATES: key referenced by child tables. A trip whose destination_id
--    is still NULL (draft) cannot own approvals, alerts or summaries. Once a
--    child row exists, changing the trip's user_id or destination_id fails
--    (ON UPDATE NO ACTION), which keeps destination_id fixed within a trip.
-- ============================================================================
ALTER TABLE trip_states
    ADD CONSTRAINT uq_trip_states_id_owner_destination
    UNIQUE (trip_id, user_id, destination_id);

-- ============================================================================
-- 3. APPROVAL_RECORDS: same-owner/same-destination trip, coherent consumption.
-- ============================================================================
ALTER TABLE approval_records
    DROP CONSTRAINT fk_approval_trip;

ALTER TABLE approval_records
    ADD CONSTRAINT fk_approval_records_trip_owner
    FOREIGN KEY (trip_id, user_id, destination_id)
    REFERENCES trip_states (trip_id, user_id, destination_id) ON DELETE CASCADE;

ALTER TABLE approval_records
    ADD CONSTRAINT ck_approval_records_used_at
    CHECK ((status = 'consumed') = (used_at IS NOT NULL));

ALTER TABLE approval_records
    ADD CONSTRAINT ck_approval_records_lifetime
    CHECK (
        expires_at > created_at
        AND (used_at IS NULL OR (used_at >= created_at AND used_at <= expires_at))
    );

-- ============================================================================
-- 4. TRIP_ALERTS: same-owner/same-destination trip, coherent resolution.
-- ============================================================================
ALTER TABLE trip_alerts
    DROP CONSTRAINT fk_trip_alerts_trip;

ALTER TABLE trip_alerts
    ADD CONSTRAINT fk_trip_alerts_trip_owner
    FOREIGN KEY (trip_id, user_id, destination_id)
    REFERENCES trip_states (trip_id, user_id, destination_id) ON DELETE CASCADE;

ALTER TABLE trip_alerts
    ADD CONSTRAINT ck_trip_alerts_resolved
    CHECK (
        (status = 'open' AND resolved_at IS NULL)
        OR (status IN ('resolved', 'dismissed')
            AND resolved_at IS NOT NULL
            AND resolved_at >= created_at)
    );

-- ============================================================================
-- 5. TRIP_SUMMARIES: same-owner/same-destination trip, and a snapshot is
--    written only from the current trip version (never from a stale one).
--    The trip row is locked FOR SHARE so a concurrent version bump waits
--    until the summary transaction finishes.
-- ============================================================================
ALTER TABLE trip_summaries
    DROP CONSTRAINT fk_trip_summaries_trip;

ALTER TABLE trip_summaries
    ADD CONSTRAINT fk_trip_summaries_trip_owner
    FOREIGN KEY (trip_id, user_id, destination_id)
    REFERENCES trip_states (trip_id, user_id, destination_id) ON DELETE CASCADE;

CREATE FUNCTION check_trip_summary_version()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE
    v_version INTEGER;
BEGIN
    SELECT t.version INTO v_version
      FROM trip_states t
     WHERE t.trip_id = NEW.trip_id
       AND t.user_id = NEW.user_id
       AND t.deleted_at IS NULL
       FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'trip_summaries: parent trip is missing, deleted or owned by another user'
            USING ERRCODE = 'foreign_key_violation';
    END IF;

    IF NEW.generated_from_version <> v_version THEN
        RAISE EXCEPTION 'trip_summaries: generated_from_version % does not match current trip version %',
            NEW.generated_from_version, v_version
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION check_trip_summary_version() FROM PUBLIC;

CREATE TRIGGER trg_trip_summaries_version
    BEFORE INSERT OR UPDATE ON trip_summaries
    FOR EACH ROW EXECUTE FUNCTION check_trip_summary_version();

-- ============================================================================
-- 6. TRACE_EVENTS: a trace attached to a trip always belongs to an owner, so
--    owner-filtered reads (user_id from JWT) can never miss or leak it.
--    user_id stays NULL only for system traces without a trip.
-- ============================================================================
ALTER TABLE trace_events
    ADD CONSTRAINT ck_trace_events_trip_owner
    CHECK (trip_id IS NULL OR user_id IS NOT NULL);
