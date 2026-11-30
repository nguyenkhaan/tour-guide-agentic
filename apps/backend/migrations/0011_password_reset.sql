ALTER TABLE users ADD COLUMN password_reset_at TIMESTAMPTZ;

CREATE TABLE password_reset_challenges (
    user_id VARCHAR(128) PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    digest VARCHAR(64),
    expires_at TIMESTAMPTZ NOT NULL,
    requested_at TIMESTAMPTZ NOT NULL,
    window_started_at TIMESTAMPTZ NOT NULL,
    request_count INTEGER NOT NULL,
    attempts INTEGER NOT NULL,
    verified BOOLEAN NOT NULL
);

ALTER TABLE password_reset_challenges ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE
    api_role text;
BEGIN
    FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = api_role) THEN
            EXECUTE format('REVOKE ALL PRIVILEGES ON TABLE password_reset_challenges FROM %I', api_role);
        END IF;
    END LOOP;
END
$$;
