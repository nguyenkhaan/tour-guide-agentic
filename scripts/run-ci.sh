#!/usr/bin/env bash
set -euo pipefail

RUN_INTEGRATION=false
if [[ "${1:-}" == "--all" || "${1:-}" == "--integration" ]]; then
    RUN_INTEGRATION=true
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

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
<<<<<<< HEAD
uv run --locked python -m unittest tests.test_auth_jwt_flow tests.test_app tests.test_db tests.test_models tests.test_retention tests.test_qdrant tests.test_mock_services_and_eval tests.test_setup_test_db tests.test_health_endpoint tests.test_migrations tests.test_application_schema_migration tests.test_auth_conversation_hardening_migration tests.test_destination_registry tests.test_trip_profile tests.test_trip_profile_dtos tests.test_trip_profile_api_contract tests.test_trip_suggestions_api tests.test_intake_agent tests.test_agentic_model tests.test_agentic_trace tests.test_agentic_tools tests.test_agentic_tool_registry tests.test_agentic_skills tests.test_agentic_harness_graph tests.test_itinerary_validator tests.test_profile_api tests.test_conversation_api tests.test_media_api tests.test_community_ops_api tests.test_community_ops_contract tests.test_trip_state_dto tests.test_trip_workflow_limits tests.test_trip_workflow_graph tests.test_trip_workflow_service tests.test_trip_profile_workflow tests.test_trip_profile_structured_input tests.test_rag_preparation tests.test_context_compaction tests.test_agentic_travel_time tests.test_planner_graph tests.test_itinerary_api tests.test_planning_review_orchestration tests.test_strict_json_schema tests.test_cancel_on_disconnect tests.test_tool_gateway_p2 tests.test_ps1_3_7_foundation_gate tests.test_narration
=======
uv run --locked python -m unittest tests.test_auth_jwt_flow tests.test_app tests.test_db tests.test_models tests.test_retention tests.test_qdrant tests.test_mock_services_and_eval tests.test_setup_test_db tests.test_health_endpoint tests.test_migrations tests.test_application_schema_migration tests.test_auth_conversation_hardening_migration tests.test_poi_images_migration tests.test_destination_registry tests.test_destination_pois_api tests.test_trip_profile tests.test_trip_profile_dtos tests.test_trip_profile_api_contract tests.test_trip_suggestions_api tests.test_intake_agent tests.test_agentic_model tests.test_agentic_trace tests.test_agentic_tools tests.test_agentic_tool_registry tests.test_agentic_skills tests.test_agentic_harness_graph tests.test_itinerary_validator tests.test_profile_api tests.test_conversation_api tests.test_media_api tests.test_community_ops_api tests.test_community_ops_contract tests.test_trip_state_dto tests.test_trip_workflow_limits tests.test_trip_workflow_graph tests.test_trip_workflow_service tests.test_trip_profile_workflow tests.test_trip_profile_structured_input tests.test_rag_preparation tests.test_context_compaction tests.test_agentic_travel_time tests.test_planner_graph tests.test_itinerary_api tests.test_strict_json_schema tests.test_cancel_on_disconnect tests.test_tool_gateway_p2 tests.test_ps1_3_7_foundation_gate tests.test_narration
>>>>>>> dev

if [ "$RUN_INTEGRATION" = true ]; then
    echo "-> Backend Database Integration Tests..."
    uv run --locked python -m unittest discover -s tests/integration -t . -p "test_*.py" -v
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
fi

echo "✅ TOÀN BỘ CÁC BƯỚC CI ĐÃ THÀNH CÔNG!"
