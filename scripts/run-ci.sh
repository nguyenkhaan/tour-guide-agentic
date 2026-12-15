#!/usr/bin/env bash
set -euo pipefail

RUN_INTEGRATION=false
if [[ "${1:-}" == "--all" || "${1:-}" == "--integration" ]]; then
    RUN_INTEGRATION=true
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [ "$RUN_INTEGRATION" = true ]; then
    if [[ "$(bun --version)" != "1.3.14" ]]; then
        echo "Release integration requires Bun 1.3.14 (D-16)." >&2
        exit 1
    fi
    if ! git diff --quiet HEAD -- apps/mobile/openapi.json apps/mobile/src/api/generated/schema.ts; then
        echo "Release integration requires generated API artifacts committed at HEAD." >&2
        exit 1
    fi
fi

echo "=== [1/3] Quét rò rỉ Secret ==="
./scripts/check-secrets.sh "$REPO_ROOT"

echo "=== [2/3] Kiểm tra Backend ==="
cd "$REPO_ROOT/apps/backend"
echo "-> Ruff Format Check..."
uv run --locked ruff format --check .
echo "-> Ruff Lint Check..."
uv run --locked ruff check .
echo "-> Mypy Type Check..."
uv run --locked mypy --explicit-package-bases src
echo "-> Backend Unit Tests (offline)..."
uv run --locked python -m unittest tests.test_trace_summary tests.test_agentic_pricing tests.test_trace_workflow_evidence
uv run --locked python -m unittest tests.test_review_workflow
uv run --locked python -m unittest tests.test_review_fact_guards
uv run --locked python -m unittest tests.test_uc06_evidence
uv run --locked python -m unittest tests.test_memory_dtos
uv run --locked python -m unittest tests.test_memory_api
uv run --locked python -m unittest tests.test_memory_proposals
uv run --locked python -m unittest tests.test_plan_chat_contract tests.test_plan_chat_questions tests.test_plan_chat_merge tests.test_plan_chat_graph tests.test_chat_plan_intake_service tests.test_chat_plan_creation tests.test_chat_plan_approval_guard tests.test_chat_plan_localization_155 tests.test_chat_plan_review_outcome_151 tests.test_chat_plan_boundaries.ChatPlanTimingTests
uv run --locked python -m unittest tests.test_planner_memory_context
uv run --locked python -m unittest tests.test_memory_trip_only
uv run --locked python -m unittest tests.test_memory_tools
uv run --locked python -m unittest tests.test_memory_flow tests.test_chat_memory_suggestion tests.test_chatbot_cutover
uv run --locked python -m unittest tests.test_incident_service
uv run --locked python -m unittest tests.test_required_tests
uv run --locked python -m unittest tests.test_review_workflow_compat tests.test_trip_review_api tests.test_agentic_review_state tests.test_ps1_3_7_qa_gate
uv run --locked python -m unittest tests.test_auth_jwt_flow tests.test_app tests.test_db tests.test_models tests.test_retention tests.test_qdrant tests.test_mock_services_and_eval tests.test_setup_test_db tests.test_health_endpoint tests.test_migrations tests.test_application_schema_migration tests.test_auth_conversation_hardening_migration tests.test_poi_images_migration tests.test_destination_registry tests.test_catalog_read_cache tests.test_destination_pois_api tests.test_destination_route_paths tests.test_trip_profile tests.test_trip_profile_dtos tests.test_trip_profile_api_contract tests.test_trip_suggestions_api tests.test_intake_agent tests.test_agentic_model tests.test_agentic_trace tests.test_agentic_tools tests.test_agentic_tool_registry tests.test_agentic_skills tests.test_agentic_harness_graph tests.test_itinerary_validator tests.test_profile_api tests.test_conversation_api tests.test_media_api tests.test_community_ops_api tests.test_community_ops_contract tests.test_trip_state_dto tests.test_trip_workflow_limits tests.test_trip_workflow_graph tests.test_trip_workflow_service tests.test_trip_profile_workflow tests.test_trip_profile_structured_input tests.test_rag_preparation tests.test_context_compaction tests.test_agentic_travel_time tests.test_planner_graph tests.test_planner_lodging tests.test_itinerary_api tests.test_itinerary_candidate tests.test_itinerary_proposal tests.test_itinerary_edit_api tests.test_strict_json_schema tests.test_cancel_on_disconnect tests.test_tool_gateway_p2 tests.test_ps1_3_7_foundation_gate tests.test_narration tests.test_narration_context tests.test_place_qa_scope tests.test_place_qa_sources tests.test_itinerary_run_polling tests.test_planning_runtime_budget tests.test_google_routes_travel_tool tests.test_weather_day_dto tests.test_planning_review_orchestration tests.test_planner_agent_refactor tests.test_planner_agent_refactor_phase2 tests.test_trip_list_cursor tests.test_trip_title_api tests.test_agent_session_kind tests.test_assistant_chat_session tests.test_assistant_chat_create_preview tests.test_chat_itinerary_update tests.test_assistant_chat_graph tests.test_chatbot_answer_helpers tests.test_assistant_chat_api tests.test_assistant_chat_trip_selection tests.test_trip_companion_context tests.test_trip_companion_compaction tests.test_trip_companion_knowledge tests.test_trip_companion_graph tests.test_trip_companion_service tests.test_trip_companion_api tests.test_trip_companion_dependency tests.test_guide_service tests.test_guide_router tests.test_booking_tools tests.test_booking_state

uv run --locked python -m unittest tests.test_operational_scripts tests.test_planning_p1_phase2_verification tests.test_poi_pricing tests.test_qdrant_upload tests.test_trip_assistant tests.test_eval_harness tests.test_eval_history tests.test_uc01_intake_eval tests.test_uc02_itinerary_eval tests.test_uc03_narration_eval tests.test_uc03_hybrid_retrieval tests.test_uc03_reranking tests.test_uc04_incident_eval tests.test_uc06_review_eval tests.test_uc07_memory_eval tests.test_safety_attacks_eval

if [ "$RUN_INTEGRATION" = true ]; then
    echo "-> Backend Database Integration Tests..."
    uv run --locked python -m scripts.run_required_tests discover -s tests/integration -t . -p "test_*.py" -v
    uv run --locked python -m unittest tests.test_chat_plan_boundaries.ChatPlanPartialFailureTests -v
    uv run --locked python -m unittest tests.test_chat_plan_background_jobs -v
fi

echo "=== [3/3] Kiểm tra Mobile ==="
cd "$REPO_ROOT/apps/mobile"
echo "-> TypeScript Check..."
bun run typecheck
echo "-> ESLint Check..."
bun run lint
echo "-> OpenAPI Contract Drift Check..."
bun run api:check-generated
echo "-> Mobile Unit Tests..."
bun run test

if [ "$RUN_INTEGRATION" = true ]; then
    echo "-> Mobile Integration Tests..."
    bun run test:integration
    echo "-> Mandatory Playwright E2E (controlled provider boundaries, no skips)..."
    # Live provider quality is a separate release gate; this run exercises controlled faults.
    NARRATION_E2E_HTTP=1 NARRATION_E2E_LIVE=0 bun run test:e2e -- --grep-invert 'LIVE Gemini' --reporter=list,./scripts/release-reporter.ts
fi

echo "✅ TOÀN BỘ CÁC BƯỚC CI ĐÃ THÀNH CÔNG!"
