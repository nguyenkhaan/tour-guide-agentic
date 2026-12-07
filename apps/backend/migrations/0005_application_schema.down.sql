-- Remove only the 14 application tables introduced by migration 0005.
-- Obsolete auth.uid() policies are intentionally not restored.

DROP TABLE system_configs;
DROP TABLE audit_access_logs;
DROP TABLE operator_proposals;
DROP TABLE review_moderation_logs;
DROP TABLE review_reports;
DROP TABLE place_reviews;
DROP TABLE trip_summaries;
DROP TABLE trip_alerts;
DROP TABLE media_files;
DROP TABLE messages;
DROP TABLE agent_sessions;
DROP TABLE user_profiles;
DROP TABLE user_sessions;
DROP TABLE users;
