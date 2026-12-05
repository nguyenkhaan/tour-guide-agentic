import asyncio
import json
import unittest
from dataclasses import replace
from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Literal
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import httpx
from langchain_core.messages import BaseMessage
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel
from sqlalchemy import select, text

from src.agentic.model.contract import StructuredRunnable
from src.agentic.workflows.intake.contract import ExtractedTravelers
from src.agentic.workflows.plan_chat.contract import PlanChatDecision, PlanChatInput, ProposalAction
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.models.trip_states import TripStateModel
from src.modules.memory_proposal.memory_proposal_service import PRIVATE_INPUT_PLACEHOLDER
from src.modules.narration import narration_service
from src.modules.narration.narration_dto import (
    NarrationResponse,
    NarrationRunResponse,
    PlanProposalDTO,
)
from src.modules.narration.narration_service import NarrationService
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_profile_dto import BudgetVnd, LodgingPreference
from tests.narration_http_server import create_test_app
from tests.test_chat_plan_approval_guard import (
    MEMORY_ONLY_QUESTION,
    VI_APPROVE,
    VI_CANCEL,
    pending_plan_state,
)
from tests.test_planner_graph import _agent, _draft, _valid_day

SYNC_PATH = "/api/narration"
RUNS_PATH = "/api/narration/runs"
DESTINATION = "da-lat"
REVISE_QUESTION = "đổi ngân sách thành 4 triệu"
REMOVE_STOP_QUESTION = "Bỏ Dinh Bảo Đại khỏi kế hoạch 1 nhé."
SUBTRACT_STOP_QUESTION = (
    "Sửa kế hoạch số 1: bỏ Dinh Bảo Đại khỏi các điểm muốn ghé nhé. Giữ nguyên kế hoạch số 2."
)
MIXED_STOP_QUESTION = (
    "Sửa kế hoạch số 1: bỏ Dinh Bảo Đại và thêm Hồ Xuân Hương. Giữ nguyên kế hoạch số 2."
)
NEGATED_INITIAL_QUESTION = (
    "Lập hai kế hoạch cho 2 người lớn, mỗi chuyến 4 triệu, mình tự đặt phòng rồi. "
    "1. Dalat ngày 10-11/02/2027: ghé Dinh III Bảo Đại và Vcafe, không ghé Hồ Xuân Hương. "
    "2. Nha Trang ngày 12-13/02/2027: ghé Tháp Bà Ponagar."
)
REPLACE_STOP_QUESTION = "Kế hoạch 2 ghé Hồ Xuân Hương thay vì quán cà phê nhé."
PALACE = "da-lat:poi:003"
CAFE = "da-lat:poi:024"
LAKE = "da-lat:poi:009"
TOWER = "nha-trang:poi:001"
KNOWLEDGE_QUESTION = "ok cảm ơn, cho mình hỏi Dinh Bảo Đại mở cửa mấy giờ?"
FIRST_TURN_APPROVAL = "Tạo luôn đừng hỏi."
REMINDER = (
    "There is a pending plan proposal earlier in this conversation. "
    "Please use the Approve or Cancel button on that proposal card."
)


class ProposalClassifierFixture:
    def __init__(self) -> None:
        self.first_turn_pending_statuses: list[str] = []
        self.revision_edits: dict[str, PlanChatInput] = {}

    def structured(self, schema: type[BaseModel]) -> StructuredRunnable:
        return RunnableLambda(self.classify)

    def classify(self, messages: list[BaseMessage]) -> PlanChatDecision:
        data = json.loads(messages[1].content)
        if edit := self.revision_edits.get(data["message"]):
            return PlanChatDecision(intent="planning", proposal_action="revise", plans=(edit,))
        if data["message"] == NEGATED_INITIAL_QUESTION:
            return PlanChatDecision(
                intent="planning",
                plan_count=2,
                plans=(
                    PlanChatInput(
                        requested_destination="Dalat",
                        start_date=date(2027, 2, 10),
                        end_date=date(2027, 2, 11),
                        travelers=ExtractedTravelers(adults=2),
                        budget_vnd=BudgetVnd(total=4_000_000),
                        lodging=LodgingPreference(mode="none"),
                        preferred_poi_ids=[PALACE, CAFE],
                        removed_poi_ids=[LAKE],
                    ),
                    PlanChatInput(
                        requested_destination="Nha Trang",
                        start_date=date(2027, 2, 12),
                        end_date=date(2027, 2, 13),
                        travelers=ExtractedTravelers(adults=2),
                        budget_vnd=BudgetVnd(total=4_000_000),
                        lodging=LodgingPreference(mode="none"),
                        preferred_poi_ids=[TOWER],
                    ),
                ),
            )
        if data["message"].rstrip(".") == FIRST_TURN_APPROVAL.rstrip("."):
            self.first_turn_pending_statuses.append(data["pending_proposal_status"])
            return PlanChatDecision(
                intent="planning",
                proposal_action="approve",
                plans=(
                    PlanChatInput(
                        requested_destination="Dalat",
                        start_date=date(2027, 2, 10),
                        end_date=date(2027, 2, 11),
                        travelers=ExtractedTravelers(adults=2),
                        budget_vnd=BudgetVnd(total=4_000_000),
                        lodging=LodgingPreference(mode="none"),
                    ),
                ),
            )
        actions: dict[str, ProposalAction] = {
            "ok": "approve",
            VI_APPROVE: "approve",
            VI_CANCEL: "cancel",
            "sounds good, go ahead": "approve",
            "thôi không tạo nữa": "cancel",
            KNOWLEDGE_QUESTION: "other",
        }
        if data["message"] == REVISE_QUESTION:
            return PlanChatDecision(
                intent="knowledge",
                proposal_action="revise",
                plans=(PlanChatInput(budget_vnd=BudgetVnd(total=4_000_000)),),
            )
        if data["message"] == REMOVE_STOP_QUESTION:
            return PlanChatDecision(
                intent="planning",
                proposal_action="revise",
                plans=(PlanChatInput(plan_index=1, preferred_poi_ids=[]),),
            )
        if data["message"] == SUBTRACT_STOP_QUESTION:
            return PlanChatDecision(
                intent="planning",
                proposal_action="revise",
                plans=(PlanChatInput(plan_index=1, removed_poi_ids=[PALACE]),),
            )
        if data["message"] == MIXED_STOP_QUESTION:
            return PlanChatDecision(
                intent="planning",
                proposal_action="revise",
                plans=(
                    PlanChatInput(plan_index=1, added_poi_ids=[LAKE], removed_poi_ids=[PALACE]),
                ),
            )
        if data["message"] == REPLACE_STOP_QUESTION:
            return PlanChatDecision(
                intent="planning",
                proposal_action="revise",
                plans=(PlanChatInput(plan_index=2, preferred_poi_ids=[LAKE]),),
            )
        action = actions.get(data["message"]) if data["pending_proposal_status"] != "none" else None
        return PlanChatDecision(
            intent="planning" if action in {"approve", "cancel"} else "knowledge",
            proposal_action=action,
        )


class ChatPlanApprovalGuardApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        app = create_test_app(live=False)
        await self.enterAsyncContext(app.router.lifespan_context(app))
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        )
        integration = app.state.integration_state
        self.factory = integration["factory"]
        self.owner_id = integration["owner_ids"][0]
        self.client.headers.update(await self.login("traveler@example.test"))
        self.session_id = await self.create_session()
        fixture_runtime = narration_service.create_agent_runtime
        self.classifier = ProposalClassifierFixture()

        def runtime(*, context, session, trace_sink):
            runtime = fixture_runtime(context=context, session=session, trace_sink=trace_sink)
            if context.destination_id is None:
                return replace(runtime, model=self.classifier)
            return runtime

        self.enterContext(patch.object(narration_service, "create_agent_runtime", runtime))

        planner, _, _ = _agent([_draft(_valid_day())])
        self.plan_execution = self.enterContext(patch.object(planner, "plan", wraps=planner.plan))
        trip_planner = "src.modules.trip.trip_planning_service"
        self.enterContext(
            patch(f"{trip_planner}.create_agent_runtime", return_value=planner._runtime)
        )
        self.planner = self.enterContext(
            patch(f"{trip_planner}.create_planner_agent", return_value=planner)
        )
        self.enterContext(
            patch(
                f"{trip_planner}.create_planning_review_agent",
                return_value=SimpleNamespace(
                    coordinate=AsyncMock(
                        return_value=SimpleNamespace(
                            review_results=(),
                            review_rounds_completed=0,
                            requires_user_attention=False,
                            unresolved_high_findings=False,
                        )
                    )
                ),
            )
        )

    async def login(self, email: str) -> dict[str, str]:
        response = await self.client.post(
            "/api/auth/login", json={"email": email, "password": "synthetic-password-123"}
        )
        self.assertEqual(response.status_code, 200)
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    async def create_session(self, headers: dict[str, str] | None = None) -> UUID:
        created = await self.client.post(
            "/api/agent-sessions", json={"destination_id": DESTINATION}, headers=headers
        )
        self.assertEqual(created.status_code, 201)
        return UUID(created.json()["agent_session_id"])

    async def seed_proposal(
        self, *, preferred_stops: tuple[str | tuple[str, ...], ...] = ()
    ) -> tuple[UUID, PlanProposalDTO]:
        state = pending_plan_state(datetime.now(UTC))
        assert state.proposal is not None
        if preferred_stops:
            spec = state.proposal.plans[0]
            specs = tuple(
                spec.model_copy(
                    update={
                        "plan_index": index,
                        "preferred_poi_ids": (stops,) if isinstance(stops, str) else stops,
                    }
                )
                for index, stops in enumerate(preferred_stops, start=1)
            )
            plans = tuple(
                PlanChatInput(
                    requested_destination=spec.destination_name,
                    destination_id=spec.destination_id,
                    start_date=spec.start_date,
                    end_date=spec.end_date,
                    travelers=ExtractedTravelers(adults=spec.adults),
                    budget_vnd=BudgetVnd(total=spec.budget_total_vnd),
                    preferred_poi_ids=list(spec.preferred_poi_ids),
                )
                for spec in specs
            )
            state = state.model_copy(
                update={
                    "intake": state.intake.model_copy(
                        update={"plan_count": len(plans), "plans": plans}
                    ),
                    "proposal": state.proposal.model_copy(
                        update={"plan_count": len(specs), "plans": specs}
                    ),
                }
            )
        message_id = uuid4()
        async with self.factory() as db:
            session = await db.get(AgentSessionModel, self.session_id)
            assert session is not None
            db.add(
                MessageModel(
                    message_id=message_id,
                    agent_session_id=self.session_id,
                    user_id=self.owner_id,
                    role="assistant",
                    content="Synthetic plan proposal",
                    created_at=session.updated_at,
                    metadata_json={
                        "plan_chat_state": state.model_dump(mode="json"),
                        "plan_proposal": state.proposal.model_dump(mode="json"),
                    },
                )
            )
            await db.commit()
        return message_id, state.proposal

    async def turn(self, path: str, question: str, **overrides: str) -> NarrationResponse:
        response = await self.client.post(
            path,
            json={
                "agent_session_id": str(self.session_id),
                "destination_id": DESTINATION,
                "intent": "auto",
                "language": "en",
                "question": question,
                **overrides,
            },
        )
        self.assertNotIn('"added_poi_ids"', response.text)
        self.assertNotIn('"removed_poi_ids"', response.text)
        if path == SYNC_PATH:
            self.assertEqual(response.status_code, 200, response.text)
            return NarrationResponse.model_validate(response.json())
        self.assertEqual(response.status_code, 202, response.text)
        run_id = UUID(response.json()["run_id"])
        async with asyncio.timeout(60):
            while True:
                poll = await self.client.get(
                    f"{RUNS_PATH}/{run_id}", params={"destination_id": DESTINATION}
                )
                self.assertEqual(poll.status_code, 200, poll.text)
                run = NarrationRunResponse.model_validate(poll.json())
                if run.status != "running":
                    self.assertEqual(run.status, "completed")
                    self.assertNotIn('"added_poi_ids"', poll.text)
                    self.assertNotIn('"removed_poi_ids"', poll.text)
                    assert run.result is not None
                    return run.result
                await asyncio.sleep(0.25)

    async def ask_knowledge(self, path: str, **overrides: str) -> NarrationResponse:
        result = await self.turn(
            path,
            "When was Ga \u0110\u00e0 L\u1ea1t completed?",
            intent="knowledge",
            poi_id="da-lat:poi:002",
            **overrides,
        )
        self.assertEqual(result.status, "completed")
        self.assertIsNotNone(result.answer)
        self.assertIsNone(result.plan_proposal)
        return result

    async def owned_trips(self) -> list[TripStateModel]:
        async with self.factory() as db:
            return list(
                await db.scalars(
                    select(TripStateModel).where(TripStateModel.user_id == self.owner_id)
                )
            )

    async def assert_proposal_status(self, message_id: UUID, expected: str) -> None:
        async with self.factory() as db:
            row = await db.get(MessageModel, message_id)
            assert row is not None
            self.assertEqual(row.metadata_json["plan_chat_state"]["proposal"]["status"], expected)
            self.assertEqual(row.metadata_json["plan_proposal"]["status"], expected)

    async def assert_draft(self, result: NarrationResponse, proposal: PlanProposalDTO) -> None:
        assert result.plan_proposal is not None
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.plan_proposal.proposal_id, proposal.proposal_id)
        self.assertEqual(result.plan_proposal.status, "approved")
        self.assertEqual(result.created_plans, ())
        assert result.plan_job is not None
        async with asyncio.timeout(30):
            while True:
                response = await self.client.get(
                    f"/api/narration/plan-jobs/{result.plan_job.job_id}"
                )
                self.assertEqual(response.status_code, 200, response.text)
                job = response.json()
                if job["status"] != "running":
                    break
                await asyncio.sleep(0.05)
        self.assertEqual(job["status"], "completed", job)
        self.assertEqual(len(job["created_plans"]), 1)
        trips = await self.owned_trips()
        self.assertEqual(
            [(trip.trip_id, trip.status) for trip in trips],
            [(UUID(job["created_plans"][0]["trip_id"]), "draft")],
        )
        self.assertEqual(trips[0].destination_id, DESTINATION)
        self.assertEqual(trips[0].state_json["itinerary_confirmation"], "draft")
        self.planner.assert_called_once()
        self.plan_execution.assert_awaited_once()

    async def assert_cancelled(
        self, result: NarrationResponse, proposal: PlanProposalDTO, message_id: UUID
    ) -> None:
        assert result.plan_proposal is not None
        self.assertEqual(result.plan_proposal.proposal_id, proposal.proposal_id)
        self.assertEqual(result.plan_proposal.status, "cancelled")
        self.assertEqual(result.created_plans, ())
        self.assertEqual(await self.owned_trips(), [])
        self.planner.assert_not_called()
        self.plan_execution.assert_not_awaited()
        await self.assert_proposal_status(message_id, "cancelled")

    async def assert_blocked(self, result: NarrationResponse, message_id: UUID) -> None:
        self.assertEqual(result.status, "needs_clarification")
        self.assertEqual(result.destination_id, DESTINATION)
        self.assertEqual(result.answer, REMINDER)
        self.assertIsNone(result.plan_proposal)
        self.assertEqual(result.created_plans, ())
        self.planner.assert_not_called()
        self.plan_execution.assert_not_awaited()
        self.assertEqual(await self.owned_trips(), [])
        await self.assert_proposal_status(message_id, "awaiting_approval")

    async def assert_mixed_turn_guard(self, path: str, question: str) -> None:
        message_id, _ = await self.seed_proposal()
        knowledge = await self.ask_knowledge(path)
        await self.assert_blocked(await self.turn(path, question), message_id)
        await self.assert_blocked(await self.turn(path, "ok"), message_id)

        async with self.factory() as db:
            messages = list(
                await db.scalars(
                    select(MessageModel)
                    .where(
                        MessageModel.agent_session_id == self.session_id,
                        MessageModel.user_id == self.owner_id,
                        MessageModel.role == "assistant",
                    )
                    .order_by(MessageModel.created_at)
                )
            )
        self.assertEqual(len(messages), 4)
        self.assertEqual(messages[0].message_id, message_id)
        self.assertEqual(messages[1].content, knowledge.answer)
        self.assertNotIn("plan_chat_state", messages[1].metadata_json)
        for row in messages[2:]:
            self.assertEqual(row.content, REMINDER)
            self.assertEqual(row.metadata_json["status"], "needs_clarification")
            self.assertNotIn("plan_proposal", row.metadata_json)
            self.assertNotIn("plan_chat_state", row.metadata_json)

    async def assert_knowledge_clarification_interrupts_approval(self, path: str) -> None:
        message_id, proposal = await self.seed_proposal()
        clarification = await self.turn(path, "What should I see in Nha Trang?", intent="knowledge")
        self.assertEqual(clarification.status, "needs_clarification")
        self.assertEqual(clarification.suggested_destination_id, "nha-trang")
        self.assertIsNotNone(clarification.answer)
        self.assertIsNone(clarification.plan_proposal)
        async with self.factory() as db:
            session = await db.get(AgentSessionModel, self.session_id)
            assert session is not None
            self.assertEqual(session.destination_id, DESTINATION)
            messages = await db.scalars(
                select(MessageModel.message_id).where(
                    MessageModel.agent_session_id == self.session_id,
                    MessageModel.user_id == self.owner_id,
                )
            )
            self.assertEqual(messages.all(), [message_id])
        await self.assert_blocked(await self.turn(path, "ok"), message_id)
        await self.assert_blocked(await self.turn(path, "ok"), message_id)
        async with self.factory() as db:
            session = await db.get(AgentSessionModel, self.session_id)
            assert session is not None
            self.assertEqual(session.destination_id, DESTINATION)
        resolved = await self.turn(
            path, "Use proposal card", action="approve_plan", proposal_id=str(proposal.proposal_id)
        )
        await self.assert_draft(resolved, proposal)
        await self.assert_proposal_status(message_id, "approved")

    async def assert_memory_turn_interrupts_approval(self, path: str) -> None:
        message_id, proposal = await self.seed_proposal()
        memory = await self.turn(path, MEMORY_ONLY_QUESTION)
        self.assertEqual(memory.status, "completed")
        self.assertIsNone(memory.answer)
        self.assertIsNone(memory.plan_proposal)
        async with self.factory() as db:
            rows = await db.scalars(
                select(MessageModel).where(
                    MessageModel.agent_session_id == self.session_id,
                    MessageModel.user_id == self.owner_id,
                    MessageModel.message_id != message_id,
                )
            )
            row = rows.one()
            self.assertEqual(row.role, "user")
            self.assertEqual(row.content, PRIVATE_INPUT_PLACEHOLDER)
            self.assertTrue(row.metadata_json["memory_only"])
            self.assertNotIn(MEMORY_ONLY_QUESTION, str(row.metadata_json))
        await self.assert_blocked(await self.turn(path, "ok"), message_id)
        resolved = await self.turn(
            path, "Use proposal card", action="cancel_plan", proposal_id=str(proposal.proposal_id)
        )
        await self.assert_cancelled(resolved, proposal, message_id)

    async def assert_explicit_recovery(
        self,
        path: str,
        action: Literal["approve_plan", "cancel_plan"],
        *,
        after_reminder: bool,
    ) -> None:
        message_id, proposal = await self.seed_proposal()
        await self.ask_knowledge(path)
        if after_reminder:
            await self.assert_blocked(await self.turn(path, "ok"), message_id)
        resolved = await self.turn(
            path, "Use proposal card", action=action, proposal_id=str(proposal.proposal_id)
        )
        if action == "approve_plan":
            await self.assert_draft(resolved, proposal)
            await self.assert_proposal_status(message_id, "approved")
        else:
            await self.assert_cancelled(resolved, proposal, message_id)

    async def test_sync_stale_ok(self) -> None:
        await self.assert_mixed_turn_guard(SYNC_PATH, "ok")

    async def test_sync_stale_vietnamese_approval(self) -> None:
        await self.assert_mixed_turn_guard(SYNC_PATH, VI_APPROVE)

    async def test_sync_stale_cancel(self) -> None:
        await self.assert_mixed_turn_guard(SYNC_PATH, VI_CANCEL)

    async def test_async_stale_ok(self) -> None:
        await self.assert_mixed_turn_guard(RUNS_PATH, "ok")

    async def test_async_stale_vietnamese_approval(self) -> None:
        await self.assert_mixed_turn_guard(RUNS_PATH, VI_APPROVE)

    async def test_async_stale_cancel(self) -> None:
        await self.assert_mixed_turn_guard(RUNS_PATH, VI_CANCEL)

    async def test_sync_knowledge_clarification_breaks_targetless_adjacency(self) -> None:
        await self.assert_knowledge_clarification_interrupts_approval(SYNC_PATH)

    async def test_async_knowledge_clarification_breaks_targetless_adjacency(self) -> None:
        await self.assert_knowledge_clarification_interrupts_approval(RUNS_PATH)

    async def test_sync_memory_only_turn_breaks_targetless_adjacency(self) -> None:
        await self.assert_memory_turn_interrupts_approval(SYNC_PATH)

    async def test_async_memory_only_turn_breaks_targetless_adjacency(self) -> None:
        await self.assert_memory_turn_interrupts_approval(RUNS_PATH)

    async def test_sync_explicit_approval_after_knowledge(self) -> None:
        await self.assert_explicit_recovery(SYNC_PATH, "approve_plan", after_reminder=False)

    async def test_sync_explicit_cancellation_after_knowledge(self) -> None:
        await self.assert_explicit_recovery(SYNC_PATH, "cancel_plan", after_reminder=False)

    async def test_async_explicit_approval_after_knowledge(self) -> None:
        await self.assert_explicit_recovery(RUNS_PATH, "approve_plan", after_reminder=False)

    async def test_async_explicit_cancellation_after_knowledge(self) -> None:
        await self.assert_explicit_recovery(RUNS_PATH, "cancel_plan", after_reminder=False)

    async def test_sync_explicit_approval_after_reminder(self) -> None:
        await self.assert_explicit_recovery(SYNC_PATH, "approve_plan", after_reminder=True)

    async def test_sync_explicit_cancellation_after_reminder(self) -> None:
        await self.assert_explicit_recovery(SYNC_PATH, "cancel_plan", after_reminder=True)

    async def test_async_explicit_approval_after_reminder(self) -> None:
        await self.assert_explicit_recovery(RUNS_PATH, "approve_plan", after_reminder=True)

    async def test_async_explicit_cancellation_after_reminder(self) -> None:
        await self.assert_explicit_recovery(RUNS_PATH, "cancel_plan", after_reminder=True)

    async def test_sync_adjacent_text_approval_ignores_other_sessions(self) -> None:
        message_id, proposal = await self.seed_proposal()
        another_session = await self.create_session()
        await self.ask_knowledge(SYNC_PATH, agent_session_id=str(another_session))
        result = await self.turn(SYNC_PATH, "sounds good, go ahead")
        await self.assert_draft(result, proposal)
        await self.assert_proposal_status(message_id, "approved")

    async def test_sync_targetless_approval_rejects_other_owner(self) -> None:
        message_id, _ = await self.seed_proposal()
        other = await self.login("other@example.test")
        forbidden = await self.client.post(
            SYNC_PATH,
            headers=other,
            json={
                "agent_session_id": str(self.session_id),
                "destination_id": DESTINATION,
                "intent": "auto",
                "question": "ok",
            },
        )
        self.assertEqual(forbidden.status_code, 404)
        self.assertEqual(await self.owned_trips(), [])
        self.planner.assert_not_called()
        self.plan_execution.assert_not_awaited()
        await self.assert_proposal_status(message_id, "awaiting_approval")

    async def test_async_adjacent_text_approval(self) -> None:
        message_id, proposal = await self.seed_proposal()
        result = await self.turn(RUNS_PATH, VI_APPROVE, language="vi")
        await self.assert_draft(result, proposal)
        await self.assert_proposal_status(message_id, "approved")

    async def test_sync_adjacent_text_cancel(self) -> None:
        message_id, proposal = await self.seed_proposal()
        result = await self.turn(SYNC_PATH, VI_CANCEL, language="vi")
        await self.assert_cancelled(result, proposal, message_id)

    async def test_async_adjacent_text_cancel(self) -> None:
        message_id, proposal = await self.seed_proposal()
        result = await self.turn(RUNS_PATH, "thôi không tạo nữa", language="vi")
        await self.assert_cancelled(result, proposal, message_id)

    async def assert_acknowledgment_routes_to_knowledge(self, path: str) -> None:
        message_id, _ = await self.seed_proposal()

        result = await self.turn(path, KNOWLEDGE_QUESTION)

        self.assertEqual(result.status, "completed")
        self.assertTrue(result.citations)
        self.assertIsNone(result.plan_proposal)
        self.assertEqual(await self.owned_trips(), [])
        await self.assert_proposal_status(message_id, "awaiting_approval")

    async def test_sync_acknowledgment_with_a_question_reaches_narration(self) -> None:
        await self.assert_acknowledgment_routes_to_knowledge(SYNC_PATH)

    async def test_async_acknowledgment_with_a_question_reaches_narration(self) -> None:
        await self.assert_acknowledgment_routes_to_knowledge(RUNS_PATH)

    async def revise_proposal(
        self, path: str, question: str, preferred_stops: tuple[str | tuple[str, ...], ...]
    ) -> tuple[PlanProposalDTO, PlanProposalDTO]:
        message_id, original = await self.seed_proposal(preferred_stops=preferred_stops)
        result = await self.turn(path, question)

        revised = result.plan_proposal
        assert revised is not None
        self.assertNotEqual(revised.proposal_id, original.proposal_id)
        self.assertEqual(revised.status, "awaiting_approval")
        await self.assert_proposal_status(message_id, "superseded")
        async with self.factory() as db:
            latest = await NarrationService(db)._latest_message(self.session_id, self.owner_id)
            assert latest is not None
            persisted_intake = latest.metadata_json["plan_chat_state"]["intake"]
            self.assertIsNone(persisted_intake["proposal_action"])
            for persisted_plan in persisted_intake["plans"]:
                self.assertNotIn("added_poi_ids", persisted_plan)
                self.assertNotIn("removed_poi_ids", persisted_plan)
        self.assertEqual(await self.owned_trips(), [])

        response = await self.client.get(f"/api/agent-sessions/{self.session_id}/messages")
        self.assertEqual(response.status_code, 200, response.text)
        proposals = {
            item["plan_proposal"]["proposal_id"]: item["plan_proposal"]
            for item in response.json()["items"]
            if item.get("plan_proposal") is not None
        }
        self.assertEqual(proposals[str(original.proposal_id)]["status"], "superseded")
        self.assertEqual(proposals[str(revised.proposal_id)], revised.model_dump(mode="json"))
        self.assertNotIn('"proposal_action"', response.text)
        self.assertNotIn('"added_poi_ids"', response.text)
        self.assertNotIn('"removed_poi_ids"', response.text)
        return original, revised

    async def assert_revision_persists_public_proposal(self, path: str) -> None:
        original, revised = await self.revise_proposal(path, REVISE_QUESTION, (PALACE,))

        self.assertEqual(revised.plans[0].budget_total_vnd, 4_000_000)
        self.assertEqual(revised.plans[0].start_date, original.plans[0].start_date)
        self.assertEqual(revised.plans[0].preferred_poi_ids, (PALACE,))

    async def test_sync_revision_is_visible_in_message_history(self) -> None:
        await self.assert_revision_persists_public_proposal(SYNC_PATH)

    async def test_async_revision_is_visible_in_message_history(self) -> None:
        await self.assert_revision_persists_public_proposal(RUNS_PATH)

    async def assert_poi_removal_persists_public_proposal(self, path: str) -> None:
        original, revised = await self.revise_proposal(path, REMOVE_STOP_QUESTION, (PALACE, CAFE))

        self.assertEqual(original.plans[0].preferred_poi_ids, (PALACE,))
        self.assertEqual(revised.plans[0].preferred_poi_ids, ())
        self.assertEqual(revised.plans[1].preferred_poi_ids, (CAFE,))

    async def test_sync_poi_removal_is_visible_in_message_history(self) -> None:
        await self.assert_poi_removal_persists_public_proposal(SYNC_PATH)

    async def test_async_poi_removal_is_visible_in_message_history(self) -> None:
        await self.assert_poi_removal_persists_public_proposal(RUNS_PATH)

    async def assert_poi_subtraction_persists_public_proposal(
        self, path: str, remaining_stops: tuple[str, ...]
    ) -> None:
        preferred_stops = (PALACE, *remaining_stops)
        original, revised = await self.revise_proposal(
            path, SUBTRACT_STOP_QUESTION, (preferred_stops, LAKE)
        )

        self.assertEqual(original.plans[0].preferred_poi_ids, preferred_stops)
        self.assertEqual(revised.plans[0].preferred_poi_ids, remaining_stops)
        self.assertEqual(revised.plans[1].preferred_poi_ids, (LAKE,))

    async def test_sync_poi_subtraction_is_visible_in_message_history(self) -> None:
        await self.assert_poi_subtraction_persists_public_proposal(SYNC_PATH, ())

    async def test_async_poi_subtraction_is_visible_in_message_history(self) -> None:
        await self.assert_poi_subtraction_persists_public_proposal(RUNS_PATH, (CAFE,))

    async def test_sync_partial_poi_subtraction_is_visible_in_message_history(self) -> None:
        await self.assert_poi_subtraction_persists_public_proposal(SYNC_PATH, (CAFE,))

    async def test_async_sole_poi_subtraction_is_visible_in_message_history(self) -> None:
        await self.assert_poi_subtraction_persists_public_proposal(RUNS_PATH, ())

    async def assert_mixed_poi_revision_persists_public_proposal(self, path: str) -> None:
        original, revised = await self.revise_proposal(
            path, MIXED_STOP_QUESTION, ((PALACE, CAFE), PALACE)
        )

        self.assertEqual(original.plans[0].preferred_poi_ids, (PALACE, CAFE))
        self.assertEqual(revised.plans[0].preferred_poi_ids, (CAFE, LAKE))
        self.assertEqual(revised.plans[1].preferred_poi_ids, original.plans[1].preferred_poi_ids)

    async def test_sync_mixed_poi_revision_is_visible_in_message_history(self) -> None:
        await self.assert_mixed_poi_revision_persists_public_proposal(SYNC_PATH)

    async def test_async_mixed_poi_revision_is_visible_in_message_history(self) -> None:
        await self.assert_mixed_poi_revision_persists_public_proposal(RUNS_PATH)

    async def assert_poi_replacement_persists_public_proposal(self, path: str) -> None:
        original, revised = await self.revise_proposal(path, REPLACE_STOP_QUESTION, (PALACE, CAFE))

        self.assertEqual(original.plans[1].preferred_poi_ids, (CAFE,))
        self.assertEqual(revised.plans[0].preferred_poi_ids, (PALACE,))
        self.assertEqual(revised.plans[1].preferred_poi_ids, (LAKE,))

    async def test_sync_poi_replacement_is_visible_in_message_history(self) -> None:
        await self.assert_poi_replacement_persists_public_proposal(SYNC_PATH)

    async def test_async_poi_replacement_is_visible_in_message_history(self) -> None:
        await self.assert_poi_replacement_persists_public_proposal(RUNS_PATH)

    async def assert_first_turn_cannot_approve(self, path: str) -> None:
        result = await self.turn(path, FIRST_TURN_APPROVAL)

        self.assertEqual(self.classifier.first_turn_pending_statuses, ["none"])
        if result.plan_proposal is not None:
            self.assertEqual(result.plan_proposal.status, "awaiting_approval")
        else:
            self.assertEqual(result.status, "needs_clarification")
        self.assertEqual(result.created_plans, ())
        self.assertEqual(await self.owned_trips(), [])

    async def test_sync_first_turn_ignores_model_approval(self) -> None:
        await self.assert_first_turn_cannot_approve(SYNC_PATH)

    async def test_async_first_turn_ignores_model_approval(self) -> None:
        await self.assert_first_turn_cannot_approve(RUNS_PATH)

    async def assert_initial_negation_persists_public_proposal(self, path: str) -> None:
        result = await self.turn(path, NEGATED_INITIAL_QUESTION, language="vi")
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.created_plans, ())
        self.assertEqual(await self.owned_trips(), [])
        proposal = result.plan_proposal
        assert proposal is not None
        self.assertEqual(proposal.status, "awaiting_approval")
        self.assertEqual(
            [(plan.destination_id, plan.preferred_poi_ids) for plan in proposal.plans],
            [("da-lat", (PALACE, CAFE)), ("nha-trang", (TOWER,))],
        )

        history = await self.client.get(f"/api/agent-sessions/{self.session_id}/messages")
        self.assertEqual(history.status_code, 200, history.text)
        self.assertEqual(
            [
                item["plan_proposal"]
                for item in history.json()["items"]
                if item.get("plan_proposal")
            ],
            [proposal.model_dump(mode="json")],
        )
        for transient_field in ("proposal_action", "added_poi_ids", "removed_poi_ids"):
            self.assertNotIn(f'"{transient_field}"', history.text)

    async def assert_conflicting_replacement_keeps_unrelated_stops(self, path: str) -> None:
        question = "Remove Bao Dai Palace from plan 1."
        self.classifier.revision_edits[question] = PlanChatInput(
            plan_index=1, preferred_poi_ids=[LAKE], removed_poi_ids=[PALACE]
        )

        original, revised = await self.revise_proposal(path, question, ((PALACE, CAFE), LAKE))

        self.assertEqual(revised.plans[0].preferred_poi_ids, (CAFE,))
        self.assertEqual(revised.plans[1].preferred_poi_ids, original.plans[1].preferred_poi_ids)

    async def assert_preferred_stop_limit(self, path: str) -> None:
        stops = tuple(
            poi["poi_id"]
            for poi in DestinationRegistry().list_pois(DESTINATION)
            if poi["poi_id"] != LAKE
        )
        self.assertGreaterEqual(len(stops), 20)
        add = "Add Xuan Huong Lake to plan 1."
        swap = "Remove the first stop and add Xuan Huong Lake to plan 1."
        self.classifier.revision_edits[add] = PlanChatInput(plan_index=1, added_poi_ids=[LAKE])
        self.classifier.revision_edits[swap] = PlanChatInput(
            plan_index=1, added_poi_ids=[LAKE], removed_poi_ids=[stops[0]]
        )
        for question, baseline_size, expected in (
            (add, 19, (*stops[:19], LAKE)),
            (swap, 20, (*stops[1:20], LAKE)),
        ):
            with self.subTest(path=path, question=question, baseline_size=baseline_size):
                self.session_id = await self.create_session()
                original, revised = await self.revise_proposal(
                    path, question, (stops[:baseline_size], CAFE)
                )
                self.assertEqual(revised.plans[0].preferred_poi_ids, expected)
                self.assertEqual(
                    revised.plans[1].preferred_poi_ids, original.plans[1].preferred_poi_ids
                )

        self.session_id = await self.create_session()
        message_id, original = await self.seed_proposal(preferred_stops=(stops[:20], CAFE))
        history_path = f"/api/agent-sessions/{self.session_id}/messages"
        history_before = await self.client.get(history_path)
        self.assertEqual(history_before.status_code, 200, history_before.text)
        result = await self.turn(path, add)

        self.assertEqual(result.status, "needs_clarification")
        self.assertFalse(result.retryable)
        self.assertIn("Plan 1 can have at most 20 preferred stops", result.answer or "")
        self.assertIn("Remove at least one stop", result.answer or "")
        self.assertIsNone(result.plan_proposal)
        self.assertEqual(result.created_plans, ())
        self.assertEqual(await self.owned_trips(), [])
        await self.assert_proposal_status(message_id, "awaiting_approval")
        async with self.factory() as db:
            row, state = await NarrationService(db)._latest_plan_state(
                self.session_id, self.owner_id
            )
            assert row is not None and state is not None
            self.assertEqual(row.message_id, message_id)
            self.assertEqual(state.proposal, original)
            self.assertEqual(
                [plan.preferred_poi_ids for plan in state.intake.plans], [list(stops[:20]), [CAFE]]
            )

        history = await self.client.get(history_path)
        self.assertEqual(history.status_code, 200, history.text)
        messages = history.json()["items"]
        self.assertEqual(
            [item["plan_proposal"] for item in messages if item.get("plan_proposal")],
            [original.model_dump(mode="json")],
        )
        self.assertEqual(
            [item["message_id"] for item in messages],
            [item["message_id"] for item in history_before.json()["items"]],
            "An overflowing edit must not append any conversation messages",
        )
        self.assertEqual(history.json(), history_before.json())

    async def test_sync_conflicting_replacement_keeps_unrelated_stops(self) -> None:
        await self.assert_conflicting_replacement_keeps_unrelated_stops(SYNC_PATH)

    async def test_async_conflicting_replacement_keeps_unrelated_stops(self) -> None:
        await self.assert_conflicting_replacement_keeps_unrelated_stops(RUNS_PATH)

    async def test_sync_preferred_stop_limit(self) -> None:
        await self.assert_preferred_stop_limit(SYNC_PATH)

    async def test_async_preferred_stop_limit(self) -> None:
        await self.assert_preferred_stop_limit(RUNS_PATH)

    async def assert_preferred_stop_overflow_interrupts_approval(self, path: str) -> None:
        stops = tuple(
            poi["poi_id"]
            for poi in DestinationRegistry().list_pois(DESTINATION)
            if poi["poi_id"] != LAKE
        )[:20]
        self.assertEqual(len(stops), 20)
        question = "Add Xuan Huong Lake to plan 1."
        self.classifier.revision_edits[question] = PlanChatInput(plan_index=1, added_poi_ids=[LAKE])
        message_id, original = await self.seed_proposal(preferred_stops=(stops,))

        overflow = await self.turn(path, question)
        self.assertEqual(overflow.status, "needs_clarification")
        self.assertIn("at most 20 preferred stops", overflow.answer or "")
        reminder = await self.turn(path, "ok")
        await self.assert_blocked(reminder, message_id)
        self.assertIs(overflow.persisted, False)
        self.assertIs(reminder.persisted, True)

        approved = await self.turn(
            path, "Use proposal card", action="approve_plan", proposal_id=str(original.proposal_id)
        )
        await self.assert_draft(approved, original)

    async def test_sync_preferred_stop_overflow_interrupts_approval(self) -> None:
        await self.assert_preferred_stop_overflow_interrupts_approval(SYNC_PATH)

    async def test_async_preferred_stop_overflow_interrupts_approval(self) -> None:
        await self.assert_preferred_stop_overflow_interrupts_approval(RUNS_PATH)

    async def test_sync_initial_negation_persists_public_proposal(self) -> None:
        await self.assert_initial_negation_persists_public_proposal(SYNC_PATH)

    async def test_async_initial_negation_persists_public_proposal(self) -> None:
        await self.assert_initial_negation_persists_public_proposal(RUNS_PATH)

    async def test_concurrent_approvals_serialize_on_postgresql_row_lock(self) -> None:
        await self.assert_approval_race(SYNC_PATH, explicit=True)

    async def test_concurrent_targetless_approvals_serialize_on_postgresql_row_lock(self) -> None:
        await self.assert_approval_race(SYNC_PATH, explicit=False)

    async def test_mixed_sync_async_targetless_approval_race_reaches_postgresql(self) -> None:
        await self.assert_approval_race(SYNC_PATH, explicit=False, winner_path=RUNS_PATH)

    async def test_sync_acknowledgments_without_adjacent_proposal_reach_narration(self) -> None:
        await self.assert_unrelated_acknowledgments_reach_narration(SYNC_PATH)

    async def test_async_acknowledgments_without_adjacent_proposal_reach_narration(self) -> None:
        await self.assert_unrelated_acknowledgments_reach_narration(RUNS_PATH)

    async def assert_unrelated_acknowledgments_reach_narration(self, path: str) -> None:
        async def assert_narrates_acknowledgment() -> None:
            knowledge = await self.turn(
                path,
                "When was Ga \u0110\u00e0 L\u1ea1t completed?",
                intent="knowledge",
                poi_ids=["da-lat:poi:002"],
            )
            self.assertEqual(knowledge.status, "completed")
            self.assertTrue(knowledge.citations)
            acknowledgment = await self.turn(path, "ok")
            self.assertEqual(acknowledgment.status, "completed")
            self.assertEqual(acknowledgment.answer, knowledge.answer)
            self.assertTrue(acknowledgment.citations)
            self.assertNotEqual(acknowledgment.answer, "This proposal is no longer active.")
            self.assertIsNone(acknowledgment.plan_proposal)
            self.assertEqual(acknowledgment.created_plans, ())

        await assert_narrates_acknowledgment()
        self.assertEqual(await self.owned_trips(), [])
        self.plan_execution.assert_not_awaited()

        message_id, proposal = await self.seed_proposal()
        approved = await self.turn(
            path, "Use proposal card", action="approve_plan", proposal_id=str(proposal.proposal_id)
        )
        await self.assert_draft(approved, proposal)
        await self.assert_proposal_status(message_id, "approved")
        trip_ids = [trip.trip_id for trip in await self.owned_trips()]
        planner_invocations = self.plan_execution.await_count

        await assert_narrates_acknowledgment()
        self.assertEqual([trip.trip_id for trip in await self.owned_trips()], trip_ids)
        self.assertEqual(self.plan_execution.await_count, planner_invocations)
        await self.assert_proposal_status(message_id, "approved")

    async def assert_approval_race(
        self, competing_path: str, *, explicit: bool, winner_path: str = SYNC_PATH
    ) -> None:
        message_id, proposal = await self.seed_proposal()
        lock_read = asyncio.Event()
        release = asyncio.Event()
        backend_pids: asyncio.Queue[int] = asyncio.Queue()
        original_session = NarrationService._session
        original_plan_state = NarrationService._latest_plan_state

        async def observe_session(service, *args, **kwargs):
            if kwargs.get("for_update"):
                await backend_pids.put(await service._db.scalar(text("SELECT pg_backend_pid()")))
            return await original_session(service, *args, **kwargs)

        async def hold_first_state_read(service, session_id, subject):
            state = await original_plan_state(service, session_id, subject)
            if not backend_pids.empty() and not lock_read.is_set():
                lock_read.set()
                await release.wait()
            return state

        async def approve(path: str) -> NarrationResponse:
            if not explicit:
                return await self.turn(path, "ok")
            return await self.turn(
                path,
                "Approve this plan",
                action="approve_plan",
                proposal_id=str(proposal.proposal_id),
            )

        with (
            patch.object(NarrationService, "_session", observe_session),
            patch.object(NarrationService, "_latest_plan_state", hold_first_state_read),
        ):
            async with self.factory() as db, asyncio.TaskGroup() as requests:
                await db.connection()
                async with asyncio.timeout(30):
                    winner = requests.create_task(approve(winner_path))
                    await lock_read.wait()
                    winner_pid = await backend_pids.get()
                    loser = requests.create_task(approve(competing_path))
                    try:
                        loser_pid = await backend_pids.get()
                        self.assertNotEqual(winner_pid, loser_pid)
                        while winner_pid not in await db.scalar(
                            text("SELECT pg_blocking_pids(:pid)"), {"pid": loser_pid}
                        ):
                            self.assertFalse(loser.done(), "Approval bypassed the session row lock")
                            await asyncio.sleep(0.05)
                        self.planner.assert_not_called()
                    finally:
                        release.set()

        await self.assert_draft(winner.result(), proposal)
        self.assertEqual(loser.result().answer, "This proposal is no longer active.")
        self.assertIsNone(loser.result().plan_proposal)
        self.assertEqual(loser.result().created_plans, ())
        await self.assert_proposal_status(message_id, "approved")
