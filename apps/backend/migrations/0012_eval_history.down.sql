-- Refuse to discard persisted evaluation history.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM eval_runs) THEN
        RAISE EXCEPTION 'Rollback aborted: eval history must be preserved.';
    END IF;
END
$$;

DROP TABLE eval_run_cases;
DROP TABLE eval_runs;
