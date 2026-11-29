-- Dropping the reset marker could make revoked legacy refresh tokens valid again.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM users WHERE password_reset_at IS NOT NULL) THEN
        RAISE EXCEPTION 'Rollback of 0011 aborted: password reset revocation history must be preserved.';
    END IF;
END
$$;

DROP TABLE password_reset_challenges;
ALTER TABLE users DROP COLUMN password_reset_at;
