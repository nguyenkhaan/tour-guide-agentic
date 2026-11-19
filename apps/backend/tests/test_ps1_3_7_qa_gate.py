"""Independent QA verification test suite for PS1.3.7 Foundation Gate (#36).

Provides autonomous verification across:
1. TripProfileService state preservation on model failure (AC 2).
2. LangGraph UC-01 boundary and contradiction resolution (AC 2).
3. Cross-user isolation 404 enforcement across trips, sessions, and messages (AC 4).
4. Redaction of sensitive tokens, coordinates, citizen IDs, and passwords (AC 5).
5. Architecture boundary enforcement and migration safety checks (AC 3, AC 6).
"""

import ast
import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, cast
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.privacy import redact_common_identifiers
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.payload_filter import build_trace_payload
from src.agentic.workflows.intake.contract import (
    ExtractedTravelers,
    ModelResult,
    TripProfileExtraction,
    TripProfilePromptInput,
)
from src.agentic.workflows.intake.graph import IntakeAgent
from src.agentic.workflows.trip.contract import IntakeInput, TripWorkflowDeps
from src.agentic.workflows.trip.graph import create_trip_workflow
from src.models.agent_sessions import AgentSessionModel
from src.models.trip_states import TripStateModel
from src.modules.auth.auth_service import _hash_password, _verify_password
from src.modules.conversation.conversation_service import ConversationService
from src.modules.conversation.message_dto import CreateMessageRequest
from src.modules.profile.profile_dto import UpdateUserProfileRequest
from src.modules.profile.profile_service import ProfileService
from src.modules.trip_profile.trip_profile_dto import UpdateTripProfileRequest
from src.modules.trip_profile.trip_profile_service import TripProfileService
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile
from tests.auth_helpers import use_synthetic_auth
from tests.test_conversation_api import _InMemoryConversationAsyncSession
from tests.test_profile_api import _InMemoryProfileAsyncSession

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = REPO_ROOT / "apps" / "backend"
MIGRATIONS_DIR = BACKEND_ROOT / "migrations"


class _MockModelResultGenerator:
    def __init__(self, extraction: TripProfileExtraction) -> None:
        self.extraction = extraction

    async def generate_trip_profile(
        self, prompt_input: TripProfilePromptInput
    ) -> ModelResult[TripProfileExtraction]:
        del prompt_input
        return ModelResult(self.extraction, 40, 0, 40, "mock")


class IndependentTripProfileResilienceTests(unittest.IsolatedAsyncioTestCase):
    """Verifies that model failure during PATCH /api/trips/{trip_id}/profile preserves state."""

    async def test_update_failure_preserves_committed_trip_profile_and_version(self) -> None:
        trip_id = uuid4()
        now = datetime.now(UTC)
        initial_profile = TripProfile(
            destination_id="da-lat",
            start_date=date(2027, 2, 1),
            end_date=date(2027, 2, 3),
            travelers=Travelers(adults=2, children=()),
            budget_vnd=BudgetVnd(total=5_000_000),
            route="plan",
        )

        trip_row = TripStateModel(
            trip_id=trip_id,
            user_id="user-a",
            destination_id="da-lat",
            requested_destination=None,
            start_date=initial_profile.start_date,
            end_date=initial_profile.end_date,
            status="draft",
            version=1,
            state_json={"profile": initial_profile.model_dump(mode="json")},
            created_at=now,
            updated_at=now,
        )

        session_id = uuid4()
        del now

        mock_db = AsyncMock(spec=AsyncSession)

        async def fake_get_owned_trip(*args: Any, **kwargs: Any) -> TripStateModel:
            return trip_row

        async def fake_check_session(*args: Any, **kwargs: Any) -> None:
            return None

        async def fake_intake_failing(*args: Any, **kwargs: Any) -> Any:
            raise ToolError("unavailable", "model timeout", retryable=True)

        service = TripProfileService(mock_db)
        with (
            patch.object(service, "_get_owned_trip", side_effect=fake_get_owned_trip),
            patch.object(service, "_check_session", side_effect=fake_check_session),
            patch.object(service, "_intake", side_effect=fake_intake_failing),
        ):
            update_req = UpdateTripProfileRequest(
                agent_session_id=session_id,
                destination_id="da-lat",
                expected_version=1,
                request_text="Kéo dài chuyến đi thêm 2 ngày",
            )
            with self.assertRaises(ToolError):
                await service.update(trip_id, update_req, subject="user-a")

        # Verify database execute/commit was NOT called with an update statement
        self.assertEqual(trip_row.version, 1)
        self.assertEqual(trip_row.state_json["profile"]["start_date"], "2027-02-01")
        self.assertEqual(trip_row.state_json["profile"]["end_date"], "2027-02-03")
        mock_db.commit.assert_not_called()


class IndependentUC01BoundaryTests(unittest.IsolatedAsyncioTestCase):
    """Verifies boundary cases and contradiction handling in UC-01 intake."""

    async def test_conflicting_duration_routes_to_ask_user(self) -> None:
        ctx = AuthenticatedRunContext(user_id="qa-user", trip_id=uuid4(), destination_id="da-lat")

        extraction = TripProfileExtraction(
            destination_id="da-lat",
            start_date=date(2027, 1, 20),
            end_date=date(2027, 1, 23),  # 4 days
            stated_duration_days=2,  # Conflicting duration
            travelers=ExtractedTravelers(adults=2, children=[]),
            budget_vnd=BudgetVnd(total=5_000_000),
            language="vi",
        )

        async def _sink(e: Any) -> None:
            del e

        trace = TraceRecorder(ctx, _sink)
        intake_agent = IntakeAgent(_MockModelResultGenerator(extraction))
        deps = TripWorkflowDeps(context=ctx, trace=trace, intake_agent=intake_agent)
        workflow = create_trip_workflow(deps)

        result = await workflow.run(
            "intake",
            destination_id="da-lat",
            intake_input=IntakeInput(
                "Đi Đà Lạt 2 ngày từ 20 đến 23 tháng 1",
                selected_destination_id="da-lat",
            ),
        )
        self.assertIsNotNone(result.intake)
        profile = result.intake.profile
        self.assertEqual(profile.route, "ask_user")
        self.assertGreaterEqual(len(result.intake.questions), 1)
        self.assertLessEqual(len(result.intake.questions), 3)

    async def test_unsupported_destination_routes_to_unsupported(self) -> None:
        ctx = AuthenticatedRunContext(user_id="qa-user", trip_id=uuid4(), destination_id=None)

        extraction = TripProfileExtraction(
            destination_id=None,
            requested_destination="Hà Giang",
            start_date=date(2027, 2, 10),
            end_date=date(2027, 2, 12),
            travelers=ExtractedTravelers(adults=2, children=[]),
            budget_vnd=BudgetVnd(total=5_000_000),
            language="vi",
        )

        async def _sink(e: Any) -> None:
            del e

        trace = TraceRecorder(ctx, _sink)
        intake_agent = IntakeAgent(_MockModelResultGenerator(extraction))
        deps = TripWorkflowDeps(context=ctx, trace=trace, intake_agent=intake_agent)
        workflow = create_trip_workflow(deps)

        result = await workflow.run(
            "intake",
            destination_id=None,
            intake_input=IntakeInput(
                "Lên kế hoạch đi Hà Giang",
                selected_destination_id=None,
                requested_destination="Hà Giang",
            ),
        )
        self.assertIsNotNone(result.intake)
        profile = result.intake.profile
        self.assertEqual(profile.route, "unsupported")


class IndependentCrossUserIsolationTests(unittest.IsolatedAsyncioTestCase):
    """Verifies strict 404 isolation across user boundaries."""

    def setUp(self) -> None:
        use_synthetic_auth(self)

    async def test_cross_user_cannot_access_or_modify_other_agent_session_or_message(self) -> None:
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

        # GET session by user-b -> 404
        with self.assertRaises(HTTPException) as caught_get:
            await service.get_session(session_a_id, "user-b")
        self.assertEqual(caught_get.exception.status_code, 404)

        # POST message to user-a's session by user-b -> 404
        with self.assertRaises(HTTPException) as caught_msg:
            await service.create_message(
                session_a_id,
                CreateMessageRequest(role="user", content="Unauthorized message"),
                "user-b",
            )
        self.assertEqual(caught_msg.exception.status_code, 404)

        # DELETE session by user-b -> 404
        with self.assertRaises(HTTPException) as caught_del:
            await service.delete_session(session_a_id, "user-b")
        self.assertEqual(caught_del.exception.status_code, 404)

    async def test_cross_user_profile_mutation_isolation(self) -> None:
        fake_db = _InMemoryProfileAsyncSession()
        service = ProfileService(cast(AsyncSession, fake_db))

        # Update profile for user-b
        updated_b = await service.update_profile(
            UpdateUserProfileRequest(display_name="User B Name", default_budget_vnd=3_000_000),
            "user-b",
        )
        self.assertEqual(updated_b.display_name, "User B Name")

        # user-a's profile remains untouched / empty
        profile_a = await service.get_profile("user-a")
        self.assertIsNone(profile_a.display_name)
        self.assertIsNone(profile_a.default_budget_vnd)


class IndependentPrivacyAndSecurityTests(unittest.TestCase):
    """Verifies that sensitive tokens, precise coordinates, and passwords are protected."""

    def test_scrypt_password_hashing_and_verification(self) -> None:
        plain_password = "P@ssword2026_Complex!"
        hashed = _hash_password(plain_password)
        self.assertTrue(hashed.startswith("scrypt$"))
        self.assertTrue(_verify_password(plain_password, hashed))
        self.assertFalse(_verify_password("wrong_password", hashed))

    def test_redaction_removes_identifiers_and_coordinates(self) -> None:
        sample = (
            "Contact test.traveler@example.com or +84912345678 (ID: 012345678901) "
            "at coordinates 11.9404, 108.4583"
        )
        redacted = redact_common_identifiers(sample)
        self.assertNotIn("test.traveler@example.com", redacted)
        self.assertNotIn("+84912345678", redacted)
        self.assertNotIn("012345678901", redacted)
        self.assertNotIn("11.9404, 108.4583", redacted)
        self.assertIn("[REDACTED]", redacted)

    def test_trace_payload_filter_drops_sensitive_jwt_and_credentials(self) -> None:
        payload = build_trace_payload(
            status="success",
            duration_ms=12.5,
            metadata={
                "operation": "verify_profile",
                "jwt": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                "password": "plain_password_secret",
                "access_token": "raw_token",
            },
        )
        data = payload.model_dump()
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["operation"], "verify_profile")
        self.assertNotIn("jwt", data)
        self.assertNotIn("password", data)
        self.assertNotIn("access_token", data)


class IndependentArchitectureAndMigrationTests(unittest.TestCase):
    """Verifies migration boundaries and strict containment of LangGraph."""

    def test_no_router_imports_langgraph_nodes_or_workflows(self) -> None:
        router_dirs = [
            BACKEND_ROOT / "src" / "api" / "routes",
            BACKEND_ROOT / "src" / "modules",
        ]
        for r_dir in router_dirs:
            for py_file in r_dir.rglob("*_router.py"):
                tree = ast.parse(py_file.read_text(encoding="utf-8"))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            self.assertNotIn(
                                "langgraph",
                                alias.name,
                                f"{py_file.name} must not import langgraph",
                            )
                    elif isinstance(node, ast.ImportFrom):
                        module = node.module or ""
                        self.assertNotIn(
                            "langgraph",
                            module,
                            f"{py_file.name} must not import from langgraph",
                        )
                        self.assertNotIn(
                            "src.agentic.workflows",
                            module,
                            f"{py_file.name} must not import from workflows",
                        )

    def test_migrations_down_preserve_baseline_tables(self) -> None:
        p1_tables = {"trip_states", "memory_items", "approval_records", "trace_events"}
        for down_file in MIGRATIONS_DIR.glob("*.down.sql"):
            sql = down_file.read_text(encoding="utf-8").lower()
            for tbl in p1_tables:
                self.assertNotIn(
                    f"drop table {tbl}",
                    sql,
                    f"{down_file.name} unexpectedly drops baseline table {tbl}",
                )


if __name__ == "__main__":
    unittest.main()
