-- Run manually after 0014_trace_feature. Idempotent: only unknown rows change.
-- Nested planner/reviewer/memory events keep the primary feature of their run.
WITH run_signals AS (
    SELECT user_id, run_id,
        bool_or(node IN ('assistant_chat_respond', 'assistant_chat_tools')) AS chatbot,
        bool_or(node LIKE 'trip_assistant_%') AS trip_assistant,
        bool_or(node LIKE 'trip_companion_%') AS trip_companion,
        bool_or(node LIKE 'incident_%' OR node IN ('incident', 'resume')) AS incident,
        bool_or(node LIKE 'narration_%' OR node = 'narrate') AS narration,
        bool_or(node = 'approval' AND event_type = 'approval_decision') AS booking,
        bool_or(node = 'trip_suggestions') AS trip_suggestions,
        bool_or(node IN ('intake', 'intake_input', 'extract_profile',
            'schema_validation', 'route_profile', 'intake_error')) AS trip_profile,
        bool_or(node IN ('planner', 'plan', 'gather_facts', 'draft_itinerary',
            'enrich_slots', 'validate_draft', 'persist_itinerary',
            'edit_itinerary', 'load_skill', 'planning_review', 'validate',
            'review', 'revise', 'finish', 'local_expert', 'budget_checker',
            'safety_reviewer')) AS itinerary,
        bool_or(node IN ('memory_read', 'memory_write', 'confirmed_save',
            'get_user_preferences')) AS memory
    FROM public.trace_events
    WHERE feature = 'unknown'
    GROUP BY user_id, run_id
), classified AS (
    SELECT user_id, run_id,
        CASE
            WHEN chatbot THEN 'chatbot'
            WHEN trip_assistant THEN 'trip_assistant'
            WHEN trip_companion THEN 'trip_companion'
            WHEN incident THEN 'incident'
            WHEN narration THEN 'narration'
            WHEN booking THEN 'booking'
            WHEN trip_suggestions THEN 'trip_suggestions'
            WHEN trip_profile THEN 'trip_profile'
            WHEN itinerary THEN 'itinerary'
            WHEN memory THEN 'memory'
            ELSE 'unknown'
        END AS feature
    FROM run_signals
)
UPDATE public.trace_events AS event
SET feature = classified.feature
FROM classified
WHERE event.user_id IS NOT DISTINCT FROM classified.user_id
  AND event.run_id = classified.run_id
  AND event.feature = 'unknown'
  AND classified.feature <> 'unknown';
