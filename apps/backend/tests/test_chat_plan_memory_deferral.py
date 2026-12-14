"""Deferred UC-07 suggestions in general-chat planning (design 2026-12-07 §6.4)."""

import json
from unittest.mock import AsyncMock, patch

from src.agentic.workflows.intake.contract import ExtractedTravelers
from src.agentic.workflows.plan_chat.contract import PlanPatch, PlanTurn
from src.app import app
from src.middlewares.auth_middleware import AuthenticatedUser, auth_middleware
from src.modules.memory_proposal.memory_proposal_service import PreparedMemoryInput
from src.modules.narration import narration_service
from src.shared.memory_dto import MemoryProposalResultResponse
from tests.test_chat_plan_intake_service import FULL, RUNS, IntakeHarness


class FakeSuggestions:
    def __init__(self) -> None:
        self.calls: list[tuple[str, PreparedMemoryInput]] = []

    def __call__(self, _memory):
        return self

    async def suggest_for_input(self, user, prepared, *, trip_id=None):
        self.calls.append((user.jti, prepared))
        return MemoryProposalResultResponse(status="needs_clarification", message="synthetic")


class ChatPlanMemoryDeferralTests(IntakeHarness):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.user = AuthenticatedUser(user_id="test-user", role="user", jti="a")
        app.dependency_overrides[auth_middleware] = lambda: self.user
        self.suggestions = FakeSuggestions()
        self.enterContext(
            patch.object(narration_service, "MemoryProposalService", self.suggestions)
        )

    async def run_turn(self, question: str, *turns: PlanTurn) -> dict:
        self.model.responses.extend(turns)
        response = await self.client.post(
            RUNS,
            json={
                "agent_session_id": str(self.session.agent_session_id),
                "destination_id": "da-lat",
                "language": "vi",
                "intent": "auto",
                "question": question,
            },
        )
        self.assertEqual(response.status_code, 202, response.text)
        run = response.json()
        self.assertIsNone(run.get("memory_suggestion"), "no suggestion while running")
        record = narration_service.NARRATION_RUNS[__import__("uuid").UUID(run["run_id"])]
        assert record.task is not None
        await record.task
        polled = await self.client.get(
            f"{RUNS}/{run['run_id']}", params={"destination_id": "da-lat"}
        )
        return polled.json()

    async def test_planning_question_turn_has_no_memory_suggestion(self):
        run = await self.run_turn(
            "mình thích đi chậm",
            PlanTurn(kind="plan", patch=PlanPatch(pace="relaxed")),
        )
        self.assertEqual(run["status"], "completed")
        self.assertIsNone(run["memory_suggestion"])
        self.assertEqual(self.suggestions.calls, [])

    async def test_preference_message_id_recorded_in_state(self):
        await self.run_turn(
            "Tôi muốn một chuyến đi 2 người",
            PlanTurn(kind="plan", patch=PlanPatch(travelers=ExtractedTravelers(adults=2))),
        )
        await self.run_turn(
            "mình thích đi chậm", PlanTurn(kind="answer", patch=PlanPatch(pace="relaxed"))
        )
        state = self.latest_state()
        assert state is not None
        preference_row = [row for row in self.db.messages if row.role == "user"][-1]
        self.assertEqual(state.preference_message_ids, (preference_row.message_id,))

    async def test_proposal_turn_creates_fresh_proposals_with_current_jti(self):
        await self.run_turn(
            "mình thích đi chậm",
            PlanTurn(kind="plan", patch=PlanPatch(requested_destination="Đà Lạt", pace="relaxed")),
        )
        self.user = AuthenticatedUser(user_id="test-user", role="user", jti="b")
        run = await self.run_turn("đủ rồi", PlanTurn(kind="answer", patch=FULL))
        self.assertIsNotNone(run["result"]["plan_proposal"])
        self.assertIsNotNone(run["memory_suggestion"])
        ((jti, prepared),) = self.suggestions.calls
        self.assertEqual(jti, "b")
        self.assertEqual(prepared.candidates, ("mình thích đi chậm",))
        record = next(iter(narration_service.NARRATION_RUNS.values()))
        latest = max(narration_service.NARRATION_RUNS.values(), key=lambda item: item.touched)
        self.assertEqual(latest.proposer_jti, "b")
        self.assertIsNotNone(record)

    async def test_health_statement_in_planning_suggests_immediately(self):
        await self.run_turn(
            "Đi Đà Lạt", PlanTurn(kind="plan", patch=PlanPatch(requested_destination="Đà Lạt"))
        )
        run = await self.run_turn("bé nhà mình dị ứng đậu phộng", PlanTurn(kind="answer"))
        self.assertIsNotNone(run["memory_suggestion"])
        ((_, prepared),) = self.suggestions.calls
        self.assertTrue(prepared.redacted or prepared.needs_clarification)
        state = self.latest_state()
        assert state is not None
        self.assertEqual(state.preference_message_ids, ())
        payloads = json.dumps([data for _, data in self.model.calls], ensure_ascii=False)
        self.assertNotIn("đậu phộng", payloads)

    async def test_knowledge_turn_in_general_chat_still_suggests_after_completion(self):
        self.queue_rag()
        run = await self.run_turn(
            "mình thích đi chậm, Ga Đà Lạt xây năm nào?", PlanTurn(kind="knowledge")
        )
        self.assertEqual(run["status"], "completed")
        self.assertIsNotNone(run["memory_suggestion"])
        self.assertEqual(len(self.suggestions.calls), 1)

    async def test_knowledge_entry_point_never_invokes_memory_under_d29(self):
        self.model.responses.extend(())
        with patch.object(
            narration_service.NarrationService, "_execute_run", AsyncMock(return_value=None)
        ):
            response = await self.client.post(
                RUNS,
                json={
                    "agent_session_id": str(self.session.agent_session_id),
                    "destination_id": "da-lat",
                    "language": "vi",
                    "intent": "knowledge",
                    "question": "mình thích đi chậm",
                },
            )
        self.assertEqual(response.status_code, 202, response.text)
        self.assertIsNone(response.json()["memory_suggestion"])
        self.assertEqual(len(self.suggestions.calls), 0)
