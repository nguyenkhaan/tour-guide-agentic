-- Evaluation runs contain only operational metadata and redacted results.
CREATE TABLE eval_runs (
    job_id UUID PRIMARY KEY,
    status VARCHAR(16) NOT NULL CHECK (status IN ('queued', 'running', 'completed', 'failed')),
    mode VARCHAR(16) NOT NULL CHECK (mode IN ('offline', 'live')),
    suite_id VARCHAR(64),
    requested_case_ids JSONB NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(requested_case_ids) = 'array'),
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    report_file TEXT,
    error TEXT,
    current_suite_id VARCHAR(64),
    current_case_id TEXT
);

CREATE INDEX idx_eval_runs_started_at ON eval_runs (started_at DESC, job_id DESC);

CREATE TABLE eval_run_cases (
    job_id UUID NOT NULL REFERENCES eval_runs (job_id) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
    suite_id VARCHAR(64) NOT NULL,
    uc VARCHAR(32) NOT NULL,
    case_id TEXT NOT NULL,
    destination_id VARCHAR(64),
    status VARCHAR(16) NOT NULL CHECK (status IN ('pending', 'running', 'pass', 'fail', 'error', 'skipped')),
    tokens INTEGER CHECK (tokens >= 0),
    cost_usd DOUBLE PRECISION CHECK (cost_usd >= 0),
    latency_ms DOUBLE PRECISION CHECK (latency_ms >= 0),
    run_id TEXT,
    failures JSONB NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(failures) = 'array'),
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    PRIMARY KEY (job_id, ordinal)
);

CREATE INDEX idx_eval_run_cases_destination ON eval_run_cases (destination_id, job_id);

DO $$
DECLARE role_name TEXT;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format('REVOKE ALL PRIVILEGES ON TABLE eval_runs, eval_run_cases FROM %I', role_name);
        END IF;
    END LOOP;
END
$$;
