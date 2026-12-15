import unittest
from datetime import UTC, datetime, timedelta
from typing import Literal
from unittest.mock import ANY, AsyncMock, Mock, patch
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.workflows.place_qa.contract import PlaceQaDecision
from src.agentic.workflows.place_qa.graph import PlaceQaGraph
from src.agentic.workflows.plan_chat.contract import (
    PlanChatOutcome,
    PlanDraft,
    PlanIntakeState,
    TurnKind,
)
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.modules.memory_proposal.memory_proposal_service import PRIVATE_INPUT_PLACEHOLDER
from src.modules.narration import narration_service
from src.modules.narration.narration_dto import (
    NarrationRequest,
    NarrationResponse,
    PlanProposalDTO,
    PlanProposalSpecDTO,
)
from src.services.destination_registry import DestinationRegistry

VI_APPROVE = "\u0111\u1ed3ng \u00fd"
VI_CANCEL = "hu\u1ef7"
MEMORY_ONLY_QUESTION = "T\u00f4i b\u1ecb d\u1ecb \u1ee9ng v\u1edbi \u0111\u1eadu ph\u1ed9ng"


def pending_plan_state(now: datetime) -> PlanIntakeState:
    start = now.date() + timedelta(days=14)
    return PlanIntakeState(
        draft=PlanDraft(),
        draft_expires_at=now + timedelta(minutes=15),
        proposal_expires_at=now + timedelta(minutes=15),
        proposal=PlanProposalDTO(
            proposal_id=uuid4(),
            status="awaiting_approval",
            plan_count=1,
            plans=(
                PlanProposalSpecDTO(
                    plan_index=1,
                    destination_id="da-lat",
                    destination_name="Da Lat",
                    start_date=start,
                    end_date=start,
                    adults=2,
                    budget_total_vnd=5_000_000,
                    lodging_mode="none",
                    transport="motorbike",
                ),
            ),
        ),
    )


class ChatPlanApprovalGuardTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.db = Mock(spec=AsyncSession)
        self.service = narration_service.NarrationService(self.db)
        self.subject = "synthetic-owner"
        self.now = datetime.now(UTC)
        self.session = AgentSessionModel(
            agent_session_id=uuid4(),
            user_id=self.subject,
            destination_id="nha-trang",
            updated_at=self.now,
        )
        self.state = pending_plan_state(self.now)
        self.proposal = self.state.proposal
        assert self.proposal is not None
        self.proposal_row = self.assistant_message(
            {"plan_chat_state": self.state.model_dump(mode="json")}
        )
        self.session_lookup = self.enterContext(
            patch.object(self.service, "_session", return_value=self.session)
        )
        self.enterContext(patch.object(narration_service, "LEGACY_CHAT_PLAN_CUTOVER", False))
        self.enterContext(patch.object(self.service, "_knowledge_only_session", return_value=False))
        self.enterContext(patch.object(narration_service, "get_sessionmaker"))
        self.jobs = narration_service.CHAT_PLAN_JOBS
        self.addCleanup(self.jobs.clear)
        self.create_plans = self.enterContext(patch.object(self.jobs, "start"))
        self.plan_chat = self.enterContext(
            patch.object(
                narration_service,
                "run_plan_intake",
                new=AsyncMock(return_value=PlanChatOutcome(kind="knowledge")),
            )
        )
        recent_rows = Mock()
        recent_rows.scalars.return_value.all.return_value = []
        self.db.execute.return_value = recent_rows

    def classify(
        self,
        action: Literal["approve", "cancel", "other"] | None,
        *,
        intent: Literal["planning", "knowledge"] = "planning",
    ) -> None:
        kind: TurnKind = (
            "knowledge" if intent == "knowledge" or action in (None, "other") else action
        )
        self.plan_chat.return_value = PlanChatOutcome(kind=kind, state=self.state)

    def assistant_message(self, metadata: dict) -> MessageModel:
        return MessageModel(message_id=uuid4(), role="assistant", metadata_json=metadata)

    def request(
        self,
        question: str,
        *,
        language: Literal["en", "vi"] = "en",
        action: Literal["approve_plan", "cancel_plan"] | None = None,
        intent: Literal["auto", "knowledge"] = "auto",
    ) -> NarrationRequest:
        return NarrationRequest(
            agent_session_id=self.session.agent_session_id,
            destination_id="da-lat",
            intent=intent,
            question=question,
            language=language,
            action=action,
            proposal_id=self.proposal.proposal_id if action else None,
        )

    async def turn(
        self,
        question: str,
        *,
        language: Literal["en", "vi"] = "en",
        action: Literal["approve_plan", "cancel_plan"] | None = None,
    ) -> NarrationResponse:
        response = await self.service._plan_turn(
            self.request(question, language=language, action=action),
            self.subject,
            question,
            DestinationRegistry(),
            None,
            None,
        )
        assert isinstance(response, NarrationResponse)
        if action is not None:
            self.session_lookup.assert_awaited_with(
                self.session.agent_session_id,
                self.subject,
                "da-lat",
                for_update=True,
                general_chat=True,
            )
        else:
            self.session_lookup.assert_any_await(
                self.session.agent_session_id,
                self.subject,
                "da-lat",
                for_update=False,
                general_chat=True,
            )
            self.session_lookup.assert_any_await(
                self.session.agent_session_id,
                self.subject,
                "da-lat",
                for_update=True,
                general_chat=True,
            )
        return response

    def assert_resolved(self, result: NarrationResponse, status: str) -> None:
        assert result.plan_proposal is not None
        self.assertEqual(result.plan_proposal.proposal_id, self.proposal.proposal_id)
        self.assertEqual(result.plan_proposal.status, status)
        self.assertEqual(
            self.proposal_row.metadata_json["plan_chat_state"]["proposal"]["status"], status
        )

    async def test_adjacent_text_approval(self) -> None:
        self.db.scalar.side_effect = [self.proposal_row] * 4

        async def classify_after_rollback(*args, **kwargs):
            self.db.rollback.assert_awaited_once()
            self.assertEqual(
                [call.kwargs["for_update"] for call in self.session_lookup.await_args_list],
                [False],
            )
            return PlanChatOutcome(kind="approve", state=self.state)

        self.plan_chat.side_effect = classify_after_rollback
        self.assert_resolved(await self.turn(VI_APPROVE, language="vi"), "approved")
        self.create_plans.assert_called_once()
        self.db.rollback.assert_awaited_once()
        self.plan_chat.assert_awaited_once_with(
            ANY, ANY, VI_APPROVE, self.state, ANY, "vi", ANY, ANY
        )

    async def test_adjacent_text_cancel(self) -> None:
        self.classify("cancel")
        self.db.scalar.side_effect = [self.proposal_row] * 4
        self.assert_resolved(await self.turn(VI_CANCEL, language="vi"), "cancelled")
        self.create_plans.assert_not_called()

    async def test_post_llm_lock_recheck_prevents_double_execution(self) -> None:
        consumed_state = self.state.model_copy(
            update={"proposal": self.proposal.model_copy(update={"status": "approved"})}
        )
        consumed_row = MessageModel(
            message_id=self.proposal_row.message_id,
            role="assistant",
            metadata_json={"plan_chat_state": consumed_state.model_dump(mode="json")},
        )
        self.classify("approve")
        self.db.scalar.side_effect = [self.proposal_row, self.proposal_row, consumed_row]

        result = await self.turn(VI_APPROVE, language="vi")

        self.assertEqual(result.answer, "Đề xuất này không còn hiệu lực.")
        self.assertEqual(result.created_plans, ())
        self.create_plans.assert_not_called()
        self.assertEqual(self.db.rollback.await_count, 2)

    async def test_knowledge_turn_during_classification_interrupts_approval(self) -> None:
        self.classify("approve")
        self.db.scalar.side_effect = [
            self.proposal_row,
            self.proposal_row,
            self.proposal_row,
            self.assistant_message({"intent": "knowledge"}),
        ]

        result = await self.turn(VI_APPROVE)

        self.assertEqual(result.status, "needs_clarification")
        self.assertIsNone(result.plan_proposal)
        self.create_plans.assert_not_called()

    async def test_proposal_can_expire_during_classification(self) -> None:
        expired = self.state.model_copy(
            update={"proposal_expires_at": self.now - timedelta(seconds=1)}
        )
        expired_row = MessageModel(
            message_id=self.proposal_row.message_id,
            role="assistant",
            metadata_json={"plan_chat_state": expired.model_dump(mode="json")},
        )
        self.classify("approve")
        self.db.scalar.side_effect = [
            self.proposal_row,
            self.proposal_row,
            expired_row,
            expired_row,
        ]

        result = await self.turn(VI_APPROVE)

        self.assertEqual(result.answer, "This proposal is no longer active.")
        self.assertIsNone(result.plan_proposal)
        self.create_plans.assert_not_called()

    async def test_non_adjacent_text_saves_reminder_without_reactivating_proposal(self) -> None:
        for question, language, context in (
            ("ok", "en", {"intent": "knowledge"}),
            (VI_APPROVE, "vi", {"intent": "knowledge"}),
            (VI_CANCEL, "vi", {"intent": "knowledge"}),
        ):
            with self.subTest(question=question):
                latest = self.assistant_message(context)
                for text in (question, "ok"):
                    self.classify("cancel" if text == VI_CANCEL else "approve")
                    self.db.scalar.side_effect = [self.proposal_row, latest]
                    result = await self.turn(text, language=language)
                    self.assertEqual(result.status, "needs_clarification")
                    self.assertIn(
                        "proposal card" if language == "en" else "th\u1ebb \u0111\u1ec1 xu\u1ea5t",
                        result.answer or "",
                    )
                    self.assertIsNone(result.plan_proposal)
                    self.assertEqual(result.created_plans, ())
                    latest = self.db.add_all.call_args.args[0][-1]
                    self.assertEqual(latest.role, "assistant")
                    self.assertEqual(latest.content, result.answer)
                    self.assertEqual(latest.metadata_json["status"], "needs_clarification")
                    self.assertNotIn("plan_chat_state", latest.metadata_json)
                    self.assertNotIn("plan_proposal", latest.metadata_json)
                    self.assertEqual(
                        self.proposal_row.metadata_json["plan_chat_state"],
                        self.state.model_dump(mode="json"),
                    )
                    self.assertEqual(self.session.destination_id, "nha-trang")
        self.db.commit.assert_awaited()
        self.create_plans.assert_not_called()

    async def test_knowledge_clarification_interrupts_without_saving_history(self) -> None:
        recent_rows = Mock()
        recent_rows.scalars.return_value.all.return_value = []
        self.db.execute.return_value = recent_rows
        self.db.scalar.side_effect = [self.proposal_row]
        with (
            patch(
                "src.modules.narration.narration_service.create_agent_runtime",
                return_value=Mock(),
            ),
            patch.object(
                PlaceQaGraph,
                "classify",
                new=AsyncMock(return_value=PlaceQaDecision(route="knowledge")),
            ),
        ):
            clarification = await self.service.narrate(
                self.request("What should I see in Nha Trang?", intent="knowledge"), self.subject
            )
        self.assertEqual(clarification.status, "needs_clarification")
        self.assertEqual(clarification.suggested_destination_id, "nha-trang")
        self.session_lookup.assert_awaited_with(
            self.session.agent_session_id,
            self.subject,
            "da-lat",
            for_update=True,
            general_chat=False,
        )
        self.assertEqual(self.session.destination_id, "nha-trang")
        self.assertEqual(self.session.updated_at, self.now)
        self.db.add_all.assert_not_called()
        self.db.commit.assert_awaited_once()
        self.assertEqual(
            self.proposal_row.metadata_json["plan_chat_state"], self.state.model_dump(mode="json")
        )

        self.db.scalar.side_effect = [self.proposal_row, self.proposal_row]
        self.classify("approve")
        self.assertEqual((await self.turn("ok")).status, "needs_clarification")
        self.create_plans.assert_not_called()

    async def test_latest_memory_only_user_row_interrupts_approval(self) -> None:
        memory = await self.service.narrate(self.request(MEMORY_ONLY_QUESTION), self.subject)
        self.assertIsNone(memory.answer)
        (user_message,) = self.db.add_all.call_args.args[0]
        self.assertEqual(user_message.role, "user")
        self.assertEqual(user_message.content, PRIVATE_INPUT_PLACEHOLDER)
        self.assertTrue(user_message.metadata_json["memory_only"])

        self.classify("approve")
        self.db.scalar.side_effect = [self.proposal_row, user_message]
        self.assertEqual((await self.turn("ok")).status, "needs_clarification")
        self.create_plans.assert_not_called()

    async def test_action_is_ignored_when_no_pending_proposal_exists(self) -> None:
        approved = self.proposal.model_copy(update={"status": "approved"})
        self.service._resolve_proposal(self.proposal_row, self.state, approved)
        self.classify("approve", intent="knowledge")
        self.db.scalar.side_effect = [self.proposal_row]

        response = await self.service._plan_turn(
            self.request("ok"), self.subject, "ok", DestinationRegistry(), None, None
        )

        self.assertIsInstance(response, narration_service.RouteToKnowledge)
        self.db.rollback.assert_awaited_once()
        self.db.add_all.assert_not_called()
        self.create_plans.assert_not_called()

    async def test_unrelated_acknowledgments_fall_through_to_narration(self) -> None:
        intake_row = self.assistant_message(
            {
                "plan_chat_state": self.state.model_copy(update={"proposal": None}).model_dump(
                    mode="json"
                )
            }
        )
        approved = self.proposal.model_copy(update={"status": "approved"})
        self.service._resolve_proposal(self.proposal_row, self.state, approved)
        for rows in ([None], [intake_row], [self.proposal_row, self.assistant_message({})]):
            with self.subTest(rows=rows):
                self.classify("other", intent="knowledge")
                self.db.scalar.side_effect = rows
                response = await self.service._plan_turn(
                    self.request("ok"), self.subject, "ok", DestinationRegistry(), None, None
                )
                self.assertIsInstance(response, narration_service.RouteToKnowledge)
        self.db.add_all.assert_not_called()
        self.create_plans.assert_not_called()

    async def test_explicit_approval_does_not_need_adjacent_assistant_lookup(self) -> None:
        self.db.scalar.side_effect = [self.proposal_row]
        self.assert_resolved(
            await self.turn("Approve this plan", action="approve_plan"), "approved"
        )
        self.create_plans.assert_called_once()
        self.plan_chat.assert_not_awaited()

    async def test_explicit_cancel_does_not_need_adjacent_assistant_lookup(self) -> None:
        self.db.scalar.side_effect = [self.proposal_row]
        self.assert_resolved(await self.turn("Cancel this plan", action="cancel_plan"), "cancelled")
        self.create_plans.assert_not_called()

    def test_message_timestamps_advance_with_a_frozen_clock(self) -> None:
        timestamps = []
        with patch.object(narration_service, "datetime") as clock:
            clock.now.return_value = self.now
            for answer in ("First answer", None, "Third answer"):
                result = NarrationResponse(
                    run_id=uuid4(),
                    destination_id="da-lat",
                    status="completed",
                    answer=answer,
                    language="en",
                    citations=(),
                    insufficient_evidence=False,
                    retryable=False,
                    progress=(),
                )
                self.service._save_messages(self.session, self.subject, "Question", result)
                messages = self.db.add_all.call_args.args[0]
                timestamps.extend(message.created_at for message in messages)
                self.assertEqual(messages[-1].created_at, self.session.updated_at)
        self.assertEqual(
            timestamps, [self.now + timedelta(microseconds=offset) for offset in range(1, 6)]
        )
