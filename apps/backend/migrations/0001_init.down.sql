-- Rollback for 0001_init.sql
DROP PROCEDURE IF EXISTS purge_expired_records(TIMESTAMPTZ);
DROP TABLE IF EXISTS trace_events CASCADE;
DROP TABLE IF EXISTS approval_records CASCADE;
DROP TABLE IF EXISTS memory_items CASCADE;
DROP TABLE IF EXISTS trip_states CASCADE;
