ALTER TABLE trace_events
    ADD COLUMN feature VARCHAR(32) NOT NULL DEFAULT 'unknown',
    ADD CONSTRAINT ck_trace_events_feature CHECK (feature IN (
        'chatbot', 'trip_assistant', 'trip_companion', 'trip_profile',
        'trip_suggestions', 'itinerary', 'narration', 'incident',
        'booking', 'memory', 'unknown'
    ));

CREATE INDEX idx_trace_events_owner_feature_created
    ON trace_events (user_id, feature, created_at DESC, event_id DESC);
