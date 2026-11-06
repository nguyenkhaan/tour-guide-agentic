-- Migration 0003: Setup isolated test schema and dedicated test role on Supabase.
-- Executed with postgres privileges.
-- Source of truth: docs/superpowers/specs/2026-11-07-supabase-test-isolation-design.md

-- 1. Create dedicated schema for integration tests
CREATE SCHEMA IF NOT EXISTS integration_test;

-- 2. Create role app_test_role if it does not already exist
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_test_role') THEN
        CREATE ROLE app_test_role WITH LOGIN;
    END IF;
END
$$;

-- 3. Configure default search_path for app_test_role
ALTER ROLE app_test_role SET search_path = integration_test, extensions, public;

-- 4. Grant connect privilege and schema access to app_test_role
GRANT CONNECT ON DATABASE postgres TO app_test_role;
GRANT USAGE, CREATE ON SCHEMA integration_test TO app_test_role;
GRANT USAGE ON SCHEMA extensions TO app_test_role;

-- 5. Revoke write and modify privileges on public tables to prevent accidental cross-schema pollution
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM app_test_role;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM app_test_role;
REVOKE ALL ON ALL ROUTINES IN SCHEMA public FROM app_test_role;
