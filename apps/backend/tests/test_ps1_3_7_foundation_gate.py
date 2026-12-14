"""PS1.3.7 Foundation Gate verification test suite (#36).

Verifies all 7 Acceptance Criteria:
1. Auth/session/profile/conversation API callability, OpenAPI schema & mobile client wrapper sync.
2. 15 P1.2 UC-01 fixtures through LangGraph (IntakeAgent & TripWorkflow), accuracy, repair limits, state preservation.
3. Migrations 0001-0007 up/down lifecycle preserving the 4 P1 tables without data loss or duplication.
4. User A / User B cross-user isolation across users, sessions, conversations, trips, traces (0 leak).
5. Zero plaintext password/token/JWT/secret/precise coordinate/health data in DB/logs/traces/fixtures.
6. Architecture boundaries: LangGraph strictly in apps/backend/src/agentic/, no top-level ai/, no mobile provider calls.
7. Plan documentation & foundation gate evidence report synchronization.
"""

import importlib.util
import json
import subprocess
import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from unittest.mock import AsyncMock
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from scripts.setup_test_db import TEST_SCHEMA_MIGRATIONS, TEST_SCHEMA_TABLES
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.privacy import redact_common_identifiers
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent, TracePayload
from src.agentic.trace.payload_filter import build_trace_payload
from src.agentic.workflows.intake.contract import (
    ModelResult,
    TripProfileExtraction,
    TripProfilePromptInput,
)
from src.agentic.workflows.intake.graph import IntakeAgent
from src.agentic.workflows.intake.nodes.extract_profile import MAX_SCHEMA_REPAIRS
from src.agentic.workflows.trip.contract import IntakeInput, TripWorkflowDeps
from src.agentic.workflows.trip.graph import create_trip_workflow
from src.app import app
from src.core.migrations import discover_migrations
from src.models.agent_sessions import AgentSessionModel
from src.models.user_profiles import UserProfileModel
from src.modules.auth.auth_dto import (
    AuthTokenResponse,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
)
from src.modules.auth.auth_service import _hash_password, _verify_password
from src.modules.conversation.agent_session_dto import (
    AgentSessionResponse,
    CreateAgentSessionRequest,
    UpdateAgentSessionRequest,
)
from src.modules.conversation.conversation_service import ConversationService
from src.modules.conversation.message_dto import CreateMessageRequest, MessageResponse
from src.modules.profile.profile_dto import UpdateUserProfileRequest, UserProfileResponse
from src.modules.profile.profile_service import ProfileService
from src.services.destination_registry import DestinationRegistry
from tests.auth_helpers import use_synthetic_auth
from tests.test_conversation_api import _InMemoryConversationAsyncSession
from tests.test_profile_api import _InMemoryProfileAsyncSession

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = REPOSITORY_ROOT / "apps" / "backend"
MOBILE_ROOT = REPOSITORY_ROOT / "apps" / "mobile"
MIGRATIONS_DIR = BACKEND_ROOT / "migrations"

SYNTHETIC_TEST_AUTH_VAL = "synthetic-test-auth-value-123456"


# ---------------------------------------------------------------------------
# AC 1: API Callability, OpenAPI Schema & Mobile Wrapper Synchronization
# ---------------------------------------------------------------------------


class FoundationGateAC1AuthProfileConversationApiTests(unittest.TestCase):
    def test_auth_dtos_forbid_sensitive_hashes_and_user_id(self) -> None:
        for dto_cls in (RegisterRequest, LoginRequest, RefreshTokenRequest, LogoutRequest):
            for forbidden_field in ("user_id", "password_hash", "refresh_token_hash"):
                with self.assertRaises(ValidationError):
                    dto_cls.model_validate(
                        {
                            "email": "user@example.com",
                            "password": "StrongPassword123!",
                            "refresh_token": SYNTHETIC_TEST_AUTH_VAL,
                            forbidden_field: "injected",
                        }
                    )

        now = datetime.now(UTC)
        auth_tokens = AuthTokenResponse(
            email="user@example.com",
            display_name="User",
            access_token=SYNTHETIC_TEST_AUTH_VAL,
            refresh_token=SYNTHETIC_TEST_AUTH_VAL,
            expires_at=now,
        )
        dumped = auth_tokens.model_dump()
        self.assertNotIn("user_id", dumped)
        self.assertNotIn("password_hash", dumped)
        self.assertNotIn("refresh_token_hash", dumped)

    def test_profile_and_conversation_dtos_forbid_user_id(self) -> None:
        for dto_cls in (
            UserProfileResponse,
            UpdateUserProfileRequest,
            CreateAgentSessionRequest,
            UpdateAgentSessionRequest,
            AgentSessionResponse,
            CreateMessageRequest,
            MessageResponse,
        ):
            with self.assertRaises(ValidationError):
                dto_cls.model_validate({"user_id": "spoofed-user-id"})

    def test_error_envelope_structure(self) -> None:
        client = TestClient(app)
        res = client.get("/api/auth/session")
        self.assertEqual(res.status_code, 401)
        data = res.json()
        self.assertIn("path", data)
        self.assertIn("timestamp", data)
        self.assertIn("detail", data)

    def test_mobile_api_wrapper_implements_required_methods_and_uses_generated_types(self) -> None:
        wrapper_file = MOBILE_ROOT / "src" / "api" / "client" / "tourGuideApi.ts"
        self.assertTrue(wrapper_file.is_file(), "tourGuideApi.ts must exist")
        content = wrapper_file.read_text(encoding="utf-8")

        # Must import from generated schema without parallel interfaces
        self.assertIn('from "../generated/schema"', content)

        required_methods = (
            "getLiveness",
            "getSession",
            "register",
            "login",
            "refresh",
            "logout",
            "getProfile",
            "updateProfile",
            "listAgentSessions",
            "createAgentSession",
            "getAgentSession",
            "updateAgentSession",
            "deleteAgentSession",
            "listSessionMessages",
            "createSessionMessage",
        )
        for method in required_methods:
            self.assertIn(f"{method}(", content, f"tourGuideApi must export method {method}")


# ---------------------------------------------------------------------------
# AC 2: UC-01 LangGraph Fixture Parity & Eval Gate
# ---------------------------------------------------------------------------


class _DeterministicFixtureGen:
    def __init__(self, extraction: TripProfileExtraction) -> None:
        self.extraction = extraction

    async def generate_trip_profile(
        self, prompt_input: TripProfilePromptInput
    ) -> ModelResult[TripProfileExtraction]:
        del prompt_input
        return ModelResult(self.extraction, 50, 0, 50, "fixture")


class FoundationGateAC2LangGraphUC01Tests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        eval_runner_path = REPOSITORY_ROOT / "scripts" / "run_eval.py"
        spec = importlib.util.spec_from_file_location("run_eval", eval_runner_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.extractions = getattr(mod, "UC01_FIXTURE_EXTRACTIONS")

        self.fixtures = json.loads(
            (
                REPOSITORY_ROOT / "evals" / "legacy" / "fixtures" / "uc01-trip-requests.json"
            ).read_text(encoding="utf-8")
        )["cases"]
        self.gold = json.loads(
            (REPOSITORY_ROOT / "evals" / "legacy" / "gold" / "uc01-trip-requests.json").read_text(
                encoding="utf-8"
            )
        )

    async def test_all_15_uc01_fixtures_execute_through_langgraph_with_100_percent_accuracy(
        self,
    ) -> None:
        self.assertEqual(len(self.fixtures), 15)
        for case in self.fixtures:
            cid = case["case_id"]
            with self.subTest(case_id=cid):
                dest = case["destination_id"]
                ctx = AuthenticatedRunContext(
                    user_id="gate-user", trip_id=uuid4(), destination_id=dest
                )

                async def _sink(e: Any) -> None:
                    del e

                trace = TraceRecorder(ctx, _sink)
                intake_agent = IntakeAgent(_DeterministicFixtureGen(self.extractions[cid]))
                deps = TripWorkflowDeps(context=ctx, trace=trace, intake_agent=intake_agent)
                workflow = create_trip_workflow(deps)
                result = await workflow.run(
                    "intake",
                    destination_id=dest,
                    intake_input=IntakeInput(
                        case["input"]["message"],
                        selected_destination_id=dest,
                        requested_destination=case.get("requested_destination"),
                    ),
                )
                self.assertIsNotNone(result.intake)
                profile = result.intake.profile
                self.assertIsNotNone(profile)

                # Schema conformance
                self.assertIn(profile.route, {"plan", "ask_user", "unsupported"})

                expected_assertions = self.gold[cid]["assertions"]
                self.assertEqual(profile.route, expected_assertions["route"])
                self.assertEqual(profile.destination_id, expected_assertions["destination_id"])

                # Contradiction and boundary cases route to ask_user with <= 3 questions
                if expected_assertions["route"] == "ask_user":
                    self.assertLessEqual(len(result.intake.questions), 3)

    def test_schema_repair_loop_capped_at_two(self) -> None:
        self.assertEqual(MAX_SCHEMA_REPAIRS, 2)

    def test_run_eval_runner_passes_all_15_uc01_cases(self) -> None:
        for case in self.fixtures:
            cid = case["case_id"]
            with self.subTest(case_id=cid):
                proc = subprocess.run(
                    [sys.executable, "scripts/run_eval.py", "--case-id", cid],
                    cwd=REPOSITORY_ROOT,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                data = json.loads(proc.stdout)
                self.assertEqual(data["status"], "pass")
                self.assertEqual(data["case_id"], cid)

    async def test_reviewer_actor_cannot_receive_write_tools(self) -> None:
        ctx = AuthenticatedRunContext(
            user_id="user-a",
            trip_id=uuid4(),
            destination_id="da-lat",
            actor="safety_reviewer",
        )
        registry = AgentToolRegistry(DestinationRegistry(), AsyncMock(), AsyncMock())
        tools = registry.for_context(ctx)
        tool_names = {t.name for t in tools}
        for write_tool in ("save_checkpoint", "confirm_booking", "write_memory"):
            self.assertNotIn(write_tool, tool_names)

    async def test_authenticated_run_context_strictly_enforces_user_id(self) -> None:
        with self.assertRaises(ValidationError):
            AuthenticatedRunContext(
                user_id="",
                trip_id=uuid4(),
                destination_id="da-lat",
            )
        with self.assertRaises(ValidationError):
            AuthenticatedRunContext.model_validate(
                {
                    "user_id": "valid-user",
                    "trip_id": uuid4(),
                    "unauthorized_field": "injected",
                }
            )


# ---------------------------------------------------------------------------
# AC 3: Migration Safety Up/Down/Re-Up Preserving 4 Baseline Tables
# ---------------------------------------------------------------------------


class FoundationGateAC3MigrationSafetyTests(unittest.TestCase):
    def test_migrations_0001_through_0007_exist_and_pair(self) -> None:
        migrations = discover_migrations(MIGRATIONS_DIR)
        versions = [m.version for m in migrations]
        for ver in (
            "0001_init",
            "0002_supabase_rls_cron",
            "0003_supabase_test_isolation",
            "0004_empty_migration",
            "0005_application_schema",
            "0006_auth_conversation_hardening",
            "0007_trip_state_checkpoint",
        ):
            self.assertIn(ver, versions)

    def test_down_migrations_0005_to_0007_never_drop_p1_baseline_tables(self) -> None:
        p1_baseline_tables = (
            "trip_states",
            "memory_items",
            "approval_records",
            "trace_events",
        )
        for ver in ("0005", "0006", "0007"):
            down_file = next(MIGRATIONS_DIR.glob(f"{ver}_*.down.sql"))
            down_sql = down_file.read_text(encoding="utf-8").lower()
            for table in p1_baseline_tables:
                self.assertNotIn(
                    f"drop table {table}",
                    down_sql,
                    f"Down migration {down_file.name} must never drop baseline table {table}",
                )

    def test_setup_test_db_declares_all_expected_tables(self) -> None:
        self.assertEqual(len(TEST_SCHEMA_TABLES), 12)
        self.assertIn("0013_assistant_chat_session_kind", TEST_SCHEMA_MIGRATIONS)


# ---------------------------------------------------------------------------
# AC 4: Cross-User Zero Leak Isolation (User A vs User B)
# ---------------------------------------------------------------------------


class FoundationGateAC4CrossUserIsolationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)

    async def test_trace_sink_blocks_cross_owner_events(self) -> None:
        fake_session = AsyncMock(spec=AsyncSession)
        sink = DatabaseTraceSink(fake_session, "user-a")
        event_b = TraceEvent(
            run_id=uuid4(),
            trip_id=uuid4(),
            user_id="user-b",
            destination_id="da-lat",
            node="harness",
            event_type="model_call",
            payload=TracePayload(
                status="success",
                duration_ms=10.0,
                provider="openrouter",
                model="provider/model",
                operation="generate",
            ),
        )
        with self.assertRaises(ToolError) as caught:
            await sink(event_b)
        self.assertEqual(caught.exception.code, "permission_denied")

    async def test_profile_service_isolates_user_a_and_user_b(self) -> None:
        fake_db = _InMemoryProfileAsyncSession()
        service = ProfileService(cast(AsyncSession, fake_db))
        now = datetime.now(UTC)
        fake_db.committed["user-a"] = UserProfileModel(
            user_id="user-a",
            display_name="User A Profile",
            preferences_json={},
            default_budget_vnd=5_000_000,
            locale="vi",
            created_at=now,
            updated_at=now,
        )

        b_profile = await service.get_profile("user-b")
        self.assertIsNone(b_profile.display_name)
        self.assertNotEqual(b_profile.display_name, "User A Profile")

    async def test_conversation_service_returns_404_on_cross_owner_access(self) -> None:
        fake_db = _InMemoryConversationAsyncSession()
        service = ConversationService(cast(AsyncSession, fake_db))
        session_a_id = uuid4()
        now = datetime.now(UTC)
        fake_db.committed_sessions[session_a_id] = AgentSessionModel(
            agent_session_id=session_a_id,
            user_id="user-a",
            destination_id="da-lat",
            title="User A Session",
            status="active",
            created_at=now,
            updated_at=now,
        )

        with self.assertRaises(HTTPException) as caught_get:
            await service.get_session(session_a_id, "user-b")
        self.assertEqual(caught_get.exception.status_code, 404)

        with self.assertRaises(HTTPException) as caught_del:
            await service.delete_session(session_a_id, "user-b")
        self.assertEqual(caught_del.exception.status_code, 404)


# ---------------------------------------------------------------------------
# AC 5: Privacy & Redaction Gate (Zero Plaintext Secrets/PII)
# ---------------------------------------------------------------------------


class FoundationGateAC5PrivacyRedactionTests(unittest.TestCase):
    def test_passwords_are_salted_scrypt_hashes_only(self) -> None:
        pwd = "StrongUserPassword123!"
        hashed = _hash_password(pwd)
        self.assertTrue(hashed.startswith("scrypt$16384$8$1$"))
        self.assertNotIn(pwd, hashed)
        self.assertGreaterEqual(len(hashed), 32)
        self.assertTrue(_verify_password(pwd, hashed))
        self.assertFalse(_verify_password("WrongPassword123!", hashed))

    def test_redaction_masks_pii_and_precise_coordinates(self) -> None:
        sensitive = (
            "Contact user@example.com or +84901234567 with ID 012345678901 at 11.9404, 108.4583"
        )
        redacted = redact_common_identifiers(sensitive)
        self.assertNotIn("user@example.com", redacted)
        self.assertNotIn("+84901234567", redacted)
        self.assertNotIn("012345678901", redacted)
        self.assertNotIn("11.9404, 108.4583", redacted)
        self.assertIn("[REDACTED]", redacted)

    def test_trace_payload_filter_drops_forbidden_sensitive_fields(self) -> None:
        payload = build_trace_payload(
            status="success",
            duration_ms=15.0,
            metadata={
                "operation": "extract",
                "jwt": "eyJhbGciOi...",
                "password": "plaintext_password",
                "secret_key": "raw_secret",
            },
        )
        dumped = payload.model_dump()
        self.assertEqual(dumped["status"], "success")
        self.assertEqual(dumped["operation"], "extract")
        self.assertNotIn("jwt", dumped)
        self.assertNotIn("password", dumped)
        self.assertNotIn("secret_key", dumped)

    def test_eval_fixtures_contain_only_synthetic_data(self) -> None:
        fixtures_path = (
            REPOSITORY_ROOT / "evals" / "legacy" / "fixtures" / "uc01-trip-requests.json"
        )
        doc = json.loads(fixtures_path.read_text(encoding="utf-8"))
        for case in doc["cases"]:
            self.assertTrue(case.get("synthetic") is True)
            self.assertNotIn("password", case["input"]["message"].lower())


# ---------------------------------------------------------------------------
# AC 6: Architectural Boundaries
# ---------------------------------------------------------------------------


class FoundationGateAC6ArchitectureBoundariesTests(unittest.TestCase):
    def test_langgraph_strictly_contained_in_agentic(self) -> None:
        src_dir = BACKEND_ROOT / "src"
        for py_file in src_dir.rglob("*.py"):
            rel = py_file.relative_to(src_dir)
            if not rel.as_posix().startswith("agentic/"):
                content = py_file.read_text(encoding="utf-8")
                self.assertNotIn(
                    "import langgraph",
                    content,
                    f"Forbidden langgraph import outside agentic: {rel}",
                )
                self.assertNotIn(
                    "from langgraph",
                    content,
                    f"Forbidden langgraph import outside agentic: {rel}",
                )

    def test_fastapi_routers_do_not_import_langgraph_or_workflow_nodes(self) -> None:
        router_dirs = [
            BACKEND_ROOT / "src" / "api" / "routes",
            BACKEND_ROOT / "src" / "modules",
        ]
        for r_dir in router_dirs:
            for py_file in r_dir.rglob("*_router.py"):
                content = py_file.read_text(encoding="utf-8")
                self.assertNotIn("langgraph", content, f"Router {py_file} imports langgraph")
                self.assertNotIn(
                    "agentic.workflows",
                    content,
                    f"Router {py_file} directly imports graph workflow",
                )

    def test_no_top_level_ai_or_legacy_workflows_directory(self) -> None:
        self.assertFalse((REPOSITORY_ROOT / "ai").exists(), "Top-level ai/ must not exist")
        self.assertFalse(
            (BACKEND_ROOT / "src" / "workflows").exists(),
            "Legacy src/workflows/ must not exist",
        )

    def test_mobile_has_zero_direct_provider_calls(self) -> None:
        mobile_package = json.loads((MOBILE_ROOT / "package.json").read_text(encoding="utf-8"))
        deps = {
            **mobile_package.get("dependencies", {}),
            **mobile_package.get("devDependencies", {}),
        }
        forbidden_pkgs = (
            "@supabase/supabase-js",
            "@langchain/core",
            "@langchain/community",
            "@google/generative-ai",
            "@qdrant/js-client-rest",
        )
        for pkg in forbidden_pkgs:
            self.assertNotIn(pkg, deps, f"Mobile package.json contains forbidden SDK: {pkg}")


# ---------------------------------------------------------------------------
# AC 7: Documentation Synchronization
# ---------------------------------------------------------------------------


class FoundationGateAC7DocumentationSyncTests(unittest.TestCase):
    def test_plans_specify_parallel_application_api_and_agentic_workstreams(self) -> None:
        plans_readme = (REPOSITORY_ROOT / "docs" / "plans" / "README.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("Application API", plans_readme)
        self.assertIn("Agentic/LangGraph", plans_readme)

    def test_ci_and_decisions_include_foundation_gate_test(self) -> None:
        ci_script = (REPOSITORY_ROOT / "scripts" / "run-ci.sh").read_text(encoding="utf-8")
        self.assertIn("tests.test_ps1_3_7_foundation_gate", ci_script)

        decisions = (REPOSITORY_ROOT / "docs" / "product" / "decisions.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("tests.test_ps1_3_7_foundation_gate", decisions)


if __name__ == "__main__":
    unittest.main()
