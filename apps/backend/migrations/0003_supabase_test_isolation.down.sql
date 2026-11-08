-- Rollback for 0003_supabase_test_isolation.sql
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'integration_test') THEN
        DROP SCHEMA IF EXISTS integration_test CASCADE;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_test_role') THEN
        DROP ROLE IF EXISTS app_test_role;
    END IF;
EXCEPTION WHEN OTHERS THEN
    NULL;
END $$;
