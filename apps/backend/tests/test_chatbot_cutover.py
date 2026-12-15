"""Task 13 unit tests: chatbot cutover guards, server-projected legacy capability, compaction, and job quiesce."""

import asyncio
import json
import unittest
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from unittest.mock import AsyncMock
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.workflows.assistant_chat.contract import (
    AssistantRunRequest,
    AssistantTurnResult,
)
from src.agentic.workflows.plan_chat.contract import PlanDraft, PlanIntakeState
from src.agentic.workflows.trip_companion.compaction import _COMPACT_PROMPT
from src.app import app
from src.db import get_db
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.modules.assistant_chat import assistant_chat_service as ac_mod
from src.modules.assistant_chat.assistant_chat_service import AssistantChatService
from src.modules.conversation.conversation_dto import UpdateAgentSessionRequest
from src.modules.conversation.conversation_service import ConversationService
from src.modules.itinerary_proposal.itinerary_proposal_service import ItineraryProposalService
from src.modules.narration.chat_plan_job_manager import ChatPlanJobManager
from src.modules.narration.narration_dto import (
    PlanProposalDTO,
    PlanProposalSpecDTO,
)
from src.modules.narration.narration_service import NARRATION_RUNS
from src.modules.trip_companion import companion_runs
from tests.auth_helpers import make_access_token, use_synthetic_auth
from tests.test_conversation_api import _InMemoryConversationAsyncSession
from tests.test_itinerary_proposal import _make_candidate


def _auth_user(user_id: str = "user-cutover", jti: str = "jti-cutover-1") -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=user_id,
        role="user",
        jti=jti,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )


def _pending_legacy_state(now: datetime) -> PlanIntakeState:
    start = now.date() + timedelta(days=10)
    return PlanIntakeState(
        draft=PlanDraft(),
        draft_expires_at=now + timedelta(minutes=20),
        proposal_expires_at=now + timedelta(minutes=20),
        proposal=PlanProposalDTO(
            proposal_id=uuid4(),
            status="awaiting_approval",
            plan_count=1,
            plans=(
                PlanProposalSpecDTO(
                    plan_index=1,
                    destination_id="da-lat",
                    destination_name="Đà Lạt",
                    start_date=start,
                    end_date=start + timedelta(days=1),
                    adults=2,
                    budget_total_vnd=4_000_000,
                    lodging_mode="none",
                    transport="motorbike",
                ),
            ),
        ),
    )


class _CutoverFakeDb(_InMemoryConversationAsyncSession):
    async def scalar(self, stmt: Any) -> Any:
        return (await self.execute(stmt)).scalar_one_or_none()

    async def scalars(self, stmt: Any) -> Any:
        return (await self.execute(stmt)).scalars()


class _RecordingAssistantGraph:
    def __init__(self) -> None:
        self.prompts: list[tuple[AssistantRunRequest, tuple[Any, ...]]] = []

    async def run(
        self,
        body: AssistantRunRequest,
        *,
        history: tuple[Any, ...] = (),
        **_: Any,
    ) -> AssistantTurnResult:
        self.prompts.append((body, history))
        return AssistantTurnResult(
            status="completed",
            outcome="general_travel_advice",
            answer="Đã ghi nhận ngữ cảnh hiện tại.",
        )


class ChatbotCutoverTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.db = _CutoverFakeDb()
        ac_mod.ASSISTANT_RUNS.clear()
        ac_mod.RESERVED.clear()
        companion_runs.COMPANION_RUNS.clear()
        NARRATION_RUNS.clear()
        self.addCleanup(ac_mod.ASSISTANT_RUNS.clear)
        self.addCleanup(ac_mod.RESERVED.clear)
        self.addCleanup(companion_runs.COMPANION_RUNS.clear)
        self.addCleanup(NARRATION_RUNS.clear)

    def _seed_legacy_general_session(
        self, owner: str, *, with_pending_proposal: bool = True
    ) -> tuple[AgentSessionModel, MessageModel, PlanProposalDTO | None]:
        now = datetime.now(UTC)
        session = AgentSessionModel(
            agent_session_id=uuid4(),
            user_id=owner,
            destination_id="da-lat",
            trip_id=None,
            kind="place_qa",
            title="Trò chuyện với trợ lý",
            summary=None,
            status="active",
            created_at=now - timedelta(minutes=10),
            updated_at=now - timedelta(minutes=5),
            archived_at=None,
        )
        self.db.committed_sessions[session.agent_session_id] = session
        proposal: PlanProposalDTO | None = None
        metadata: dict[str, Any] = {"intent": "trip", "request_intent": "auto"}
        if with_pending_proposal:
            state = _pending_legacy_state(now)
            proposal = state.proposal
            assert proposal is not None
            metadata["plan_chat_state"] = state.model_dump(mode="json")
            metadata["plan_proposal"] = proposal.model_dump(mode="json")
        msg = MessageModel(
            message_id=uuid4(),
            agent_session_id=session.agent_session_id,
            user_id=owner,
            role="assistant",
            content="Bạn có đồng ý tạo kế hoạch nháp này không?",
            citations_json=[],
            metadata_json=metadata,
            run_id=str(uuid4()),
            created_at=now - timedelta(minutes=5),
        )
        self.db.committed_messages[msg.message_id] = msg
        return session, msg, proposal

    async def test_legacy_approval_rejected_after_cutover(self) -> None:
        user = _auth_user()
        session, msg, proposal = self._seed_legacy_general_session(
            user.user_id, with_pending_proposal=True
        )
        assert proposal is not None

        async def override_db() -> AsyncIterator[AsyncSession]:
            yield cast(AsyncSession, self.db)

        app.dependency_overrides[get_db] = override_db
        self.addCleanup(app.dependency_overrides.clear)
        use_synthetic_auth(self)
        token = make_access_token(user.user_id)
        headers = {"Authorization": f"Bearer {token}"}
        with TestClient(app) as client:
            # 1. Old client calling /api/narration/runs with approve_plan MUST get 409!
            legacy_approve_response = client.post(
                "/api/narration/runs",
                headers=headers,
                json={
                    "agent_session_id": str(session.agent_session_id),
                    "destination_id": "da-lat",
                    "intent": "auto",
                    "question": "Đồng ý tạo kế hoạch",
                    "action": "approve_plan",
                    "proposal_id": str(proposal.proposal_id),
                },
            )
            self.assertEqual(legacy_approve_response.status_code, 409)
            self.assertIn("detail", legacy_approve_response.json())

            # 2. Old client calling sync /api/narration with intent="auto" MUST also get 409!
            legacy_send_response = client.post(
                "/api/narration",
                headers=headers,
                json={
                    "agent_session_id": str(session.agent_session_id),
                    "destination_id": "da-lat",
                    "intent": "auto",
                    "question": "Lên lịch trình đi Đà Lạt 2 ngày",
                },
            )
            self.assertEqual(legacy_send_response.status_code, 409)

            # 3. Pending legacy proposal was marked superseded in persisted state under lock!
            persisted_msg = self.db.committed_messages[msg.message_id]
            self.assertEqual(persisted_msg.metadata_json["plan_proposal"]["status"], "superseded")
            self.assertEqual(
                persisted_msg.metadata_json["plan_chat_state"]["proposal"]["status"],
                "superseded",
            )

            # 4. Existing legacy history GET MUST remain 200 readable, and never show awaiting_approval!
            legacy_history_response = client.get(
                f"/api/agent-sessions/{session.agent_session_id}/messages",
                headers=headers,
            )
            self.assertEqual(legacy_history_response.status_code, 200)
            items = legacy_history_response.json()["items"]
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["plan_proposal"]["status"], "superseded")

    async def test_legacy_title_cannot_switch_kind(self) -> None:
        user = _auth_user()
        now = datetime.now(UTC)
        # A normal place_qa session whose title looks like "Trợ lý du lịch" (no legacy metadata).
        normal_place_qa = AgentSessionModel(
            agent_session_id=uuid4(),
            user_id=user.user_id,
            destination_id="da-lat",
            trip_id=None,
            kind="place_qa",
            title="Trợ lý du lịch",
            summary=None,
            status="active",
            created_at=now,
            updated_at=now,
            archived_at=None,
        )
        self.db.committed_sessions[normal_place_qa.agent_session_id] = normal_place_qa
        self.db.committed_messages[uuid4()] = MessageModel(
            message_id=uuid4(),
            agent_session_id=normal_place_qa.agent_session_id,
            user_id=user.user_id,
            role="assistant",
            content="Ga Đà Lạt là nhà ga cổ kính.",
            citations_json=[],
            metadata_json={"intent": "knowledge", "request_intent": "knowledge"},
            run_id=str(uuid4()),
            created_at=now,
        )

        # A real legacy general-chat session detected strictly by verified metadata.
        legacy_session, _, _ = self._seed_legacy_general_session(
            user.user_id, with_pending_proposal=False
        )

        conv = ConversationService(cast(AsyncSession, self.db), user=user)
        fetched_normal = await conv.get_session(normal_place_qa.agent_session_id, user.user_id)
        self.assertEqual(fetched_normal.kind, "place_qa")
        self.assertFalse(fetched_normal.legacy_general_chat)

        fetched_legacy = await conv.get_session(legacy_session.agent_session_id, user.user_id)
        self.assertEqual(fetched_legacy.kind, "place_qa")
        self.assertTrue(fetched_legacy.legacy_general_chat)

        # Renaming title cannot switch kind or legacy_general_chat!
        renamed = await conv.update_session(
            normal_place_qa.agent_session_id,
            UpdateAgentSessionRequest(title="Trò chuyện với trợ lý"),
            user.user_id,
        )
        self.assertEqual(renamed.kind, "place_qa")
        self.assertFalse(renamed.legacy_general_chat)

        listed = await conv.list_sessions(user.user_id)
        by_id = {item.agent_session_id: item for item in listed.items}
        self.assertFalse(by_id[normal_place_qa.agent_session_id].legacy_general_chat)
        self.assertTrue(by_id[legacy_session.agent_session_id].legacy_general_chat)

    async def test_existing_trips_and_history_remain_readable(self) -> None:
        user = _auth_user()
        now = datetime.now(UTC)
        legacy_session, _, _ = self._seed_legacy_general_session(
            user.user_id, with_pending_proposal=True
        )
        assistant_session = AgentSessionModel(
            agent_session_id=uuid4(),
            user_id=user.user_id,
            destination_id=None,
            trip_id=None,
            kind="assistant_chat",
            title="Chat tổng mới",
            summary=None,
            status="active",
            created_at=now,
            updated_at=now,
            archived_at=None,
        )
        self.db.committed_sessions[assistant_session.agent_session_id] = assistant_session
        self.db.committed_messages[uuid4()] = MessageModel(
            message_id=uuid4(),
            agent_session_id=assistant_session.agent_session_id,
            user_id=user.user_id,
            role="assistant",
            content="Xin chào, mình có thể giúp gì cho chuyến đi của bạn?",
            citations_json=[],
            metadata_json={"outcome": "greeting"},
            run_id=str(uuid4()),
            created_at=now,
        )

        conv = ConversationService(cast(AsyncSession, self.db), user=user)
        page = await conv.list_sessions(user.user_id)
        kinds = {
            item.agent_session_id: (item.kind, item.legacy_general_chat) for item in page.items
        }
        self.assertEqual(kinds[legacy_session.agent_session_id], ("place_qa", True))
        self.assertEqual(kinds[assistant_session.agent_session_id], ("assistant_chat", False))

        legacy_messages = await conv.list_messages(legacy_session.agent_session_id, user.user_id)
        self.assertEqual(len(legacy_messages.items), 1)
        assert legacy_messages.items[0].plan_proposal is not None
        self.assertEqual(legacy_messages.items[0].plan_proposal.status, "superseded")

        new_messages = await conv.list_messages(assistant_session.agent_session_id, user.user_id)
        self.assertEqual(len(new_messages.items), 1)
        self.assertEqual(
            new_messages.items[0].content, "Xin chào, mình có thể giúp gì cho chuyến đi của bạn?"
        )

    async def test_compaction_keeps_pending_field_but_not_other_trip_context(self) -> None:
        user = _auth_user()
        graph = _RecordingAssistantGraph()

        @asynccontextmanager
        async def session_factory() -> AsyncIterator[AsyncSession]:
            yield cast(AsyncSession, self.db)

        @asynccontextmanager
        async def graph_factory(*_: Any) -> AsyncIterator[_RecordingAssistantGraph]:
            yield graph

        def runtime_factory(*, context: AuthenticatedRunContext, **_: Any) -> Any:
            return type("_R", (), {"context": context})()

        service = AssistantChatService(
            cast(AsyncSession, self.db),
            session_factory=session_factory,
            graph_factory=graph_factory,
            runtime_factory=runtime_factory,
            trip_verifier=AsyncMock(return_value=None),
        )
        session = await service.create_session(user, "Chuyển ngữ cảnh chuyến đi")
        trip_a_id = str(uuid4())
        trip_b_id = str(uuid4())
        previous_trip_private_context = "Khách sạn bí mật của chuyến A: Dalat Secret Villa 99"
        now = datetime.now(UTC)

        # Seed history belonging to Trip A + general turn, and set active selected trip to Trip B.
        self.db.committed_messages[uuid4()] = MessageModel(
            message_id=uuid4(),
            agent_session_id=session.agent_session_id,
            user_id=user.user_id,
            role="user",
            content=previous_trip_private_context,
            citations_json=[],
            metadata_json={"context_trip_id": trip_a_id},
            run_id=str(uuid4()),
            created_at=now - timedelta(minutes=4),
        )
        self.db.committed_messages[uuid4()] = MessageModel(
            message_id=uuid4(),
            agent_session_id=session.agent_session_id,
            user_id=user.user_id,
            role="assistant",
            content="Đã xem lịch trình chuyến A.",
            citations_json=[],
            metadata_json={"context_trip_id": trip_a_id},
            run_id=str(uuid4()),
            created_at=now - timedelta(minutes=3),
        )
        self.db.committed_messages[uuid4()] = MessageModel(
            message_id=uuid4(),
            agent_session_id=session.agent_session_id,
            user_id=user.user_id,
            role="user",
            content="Mình muốn ưu tiên đi nhẹ nhàng vào buổi sáng.",
            citations_json=[],
            metadata_json={},
            run_id=str(uuid4()),
            created_at=now - timedelta(minutes=2),
        )

        # Store selected_trip = Trip B AND pending create_intake draft in session summary.
        row = self.db.committed_sessions[session.agent_session_id]
        row.summary = json.dumps(
            {
                "selected_trip": {
                    "trip_id": trip_b_id,
                    "title": "Nha Trang tháng 1",
                    "destination_id": "nha-trang",
                },
                "create_intake": {
                    "draft": {"requested_destination": "Nha Trang"},
                    "draft_expires_at": (now + timedelta(minutes=20)).isoformat(),
                },
            }
        )

        started = await service.start_run(
            user,
            session.agent_session_id,
            AssistantRunRequest(
                content="Gợi ý chuẩn bị hành lý đi biển nhé",
                language="vi",
                client_turn_id="ctx-switch-0001",
            ),
        )
        record = ac_mod.ASSISTANT_RUNS[started.run_id]
        assert record.task is not None
        await asyncio.wait_for(asyncio.shield(record.task), timeout=5.0)

        self.assertEqual(len(graph.prompts), 1)
        active_model_prompt = " ".join(str(m.content) for m in graph.prompts[0][1])
        self.assertNotIn(previous_trip_private_context, active_model_prompt)
        self.assertNotIn("chuyến A", active_model_prompt)
        self.assertIn("nhẹ nhàng vào buổi sáng", active_model_prompt)

        # Also when selected_trip is cleared (None), Trip A's messages must NOT leak back into prompt!
        row.summary = json.dumps({})
        started2 = await service.start_run(
            user,
            session.agent_session_id,
            AssistantRunRequest(
                content="Đi du lịch nên mang giày gì?",
                language="vi",
                client_turn_id="ctx-switch-0002",
            ),
        )
        record2 = ac_mod.ASSISTANT_RUNS[started2.run_id]
        assert record2.task is not None
        await asyncio.wait_for(asyncio.shield(record2.task), timeout=5.0)
        active_prompt_no_trip = " ".join(str(m.content) for m in graph.prompts[1][1])
        self.assertNotIn(previous_trip_private_context, active_prompt_no_trip)
        # DB history itself is preserved intact.
        self.assertTrue(
            any(
                previous_trip_private_context in m.content
                for m in self.db.committed_messages.values()
            )
        )
        # Companion compaction prompt explicitly guards against other-trip context & keeps pending proposals.
        self.assertIn("proposal", _COMPACT_PROMPT.lower())
        self.assertIn("other trip", _COMPACT_PROMPT.lower())

    async def test_restart_does_not_replay_pending_create(self) -> None:
        user = _auth_user()
        graph = _RecordingAssistantGraph()

        @asynccontextmanager
        async def session_factory() -> AsyncIterator[AsyncSession]:
            yield cast(AsyncSession, self.db)

        @asynccontextmanager
        async def graph_factory(*_: Any) -> AsyncIterator[_RecordingAssistantGraph]:
            yield graph

        service = AssistantChatService(
            cast(AsyncSession, self.db),
            session_factory=session_factory,
            graph_factory=graph_factory,
            runtime_factory=lambda **_: object(),
        )
        session = await service.create_session(user, "Chờ xác nhận tạo chuyến")

        # Issue a pending awaiting_confirmation create proposal (0 trips created).
        prop_service = ItineraryProposalService(cast(AsyncSession, self.db))
        candidate = _make_candidate(session_id=session.agent_session_id, operation="create")
        issued = await prop_service.issue(user, session.agent_session_id, candidate)
        self.assertEqual(issued.status, "awaiting_confirmation")
        self.assertEqual(len(self.db.committed_trips), 0)

        # Simulate worker restart: wipe all in-memory run registries.
        ac_mod.ASSISTANT_RUNS.clear()
        ac_mod.RESERVED.clear()
        companion_runs.COMPANION_RUNS.clear()
        NARRATION_RUNS.clear()

        # Reading history & proposal state after restart NEVER creates a trip or auto-commits!
        conv = ConversationService(cast(AsyncSession, self.db), user=user)
        history = await conv.list_messages(session.agent_session_id, user.user_id)
        self.assertEqual(len(history.items), 1)
        assert history.items[0].itinerary_proposal is not None
        self.assertEqual(history.items[0].itinerary_proposal.status, "awaiting_confirmation")
        self.assertEqual(len(self.db.committed_trips), 0)

        rechecked = await prop_service.get(user, session.agent_session_id, issued.proposal_id)
        self.assertEqual(rechecked.status, "awaiting_confirmation")
        self.assertEqual(len(self.db.committed_trips), 0)

    async def test_cutover_refuses_restart_with_unsettled_authorized_jobs(self) -> None:
        owner = "user-quiesce"
        session_id = uuid4()
        now = datetime.now(UTC)
        proposal = _pending_legacy_state(now).proposal
        assert proposal is not None

        release_worker = asyncio.Event()
        worker_started = asyncio.Event()

        async def slow_executor(*_: Any) -> None:
            worker_started.set()
            await release_worker.wait()

        @asynccontextmanager
        async def noop_session() -> AsyncIterator[Any]:
            yield cast(AsyncSession, self.db)

        manager = ChatPlanJobManager(
            sessionmaker=cast(Any, noop_session),
            plan_executor=slow_executor,
        )

        # 1. Admission still open -> cutover is NOT ready even with zero jobs!
        initial_report = manager.cutover_readiness()
        self.assertFalse(initial_report.ready)
        self.assertTrue(initial_report.admission_open)
        with self.assertRaises(HTTPException) as open_err:
            manager.assert_cutover_ready()
        self.assertEqual(open_err.exception.status_code, 409)

        # 2. Reserve + start an authorized job, then close admission (quiesce without cancelling!).
        job_view = manager.reserve(owner, session_id, proposal, "vi")
        # Before start (queued/unsettled reservation) -> not ready.
        self.assertFalse(manager.cutover_readiness().ready)

        manager.start(job_view.job_id, proposal, uuid4(), cast(Any, noop_session))
        await asyncio.wait_for(worker_started.wait(), timeout=2.0)

        manager.close_admission()
        # New admissions are blocked with 409, while read-only poll/list STILL work!
        with self.assertRaises(HTTPException) as blocked_err:
            manager.reserve(owner, uuid4(), proposal, "vi")
        self.assertEqual(blocked_err.exception.status_code, 409)
        self.assertEqual(manager.get(owner, job_view.job_id).status, "running")
        self.assertEqual(len(manager.list_for_session(owner, session_id)), 1)

        # While the authorized job is still running, cutover MUST refuse restart!
        running_report = manager.cutover_readiness()
        cutover_ready_with_unsettled_job = running_report.ready
        self.assertFalse(cutover_ready_with_unsettled_job)
        self.assertIn(job_view.job_id, running_report.active_job_ids)
        with self.assertRaises(HTTPException) as running_err:
            manager.assert_cutover_ready()
        self.assertEqual(running_err.exception.status_code, 409)

        # 3. Unknown commit outcome job also blocks cutover until explicitly reconciled!
        unknown_id = uuid4()
        manager._jobs[unknown_id] = manager._jobs[job_view.job_id]
        # Replace with a separate unknown-outcome job record.
        manager._jobs[unknown_id] = type(manager._jobs[job_view.job_id])(
            owner=owner,
            view=job_view.model_copy(
                update={
                    "job_id": unknown_id,
                    "status": "cancelled",
                    "items": tuple(
                        item.model_copy(update={"status": "cancelled"}) for item in job_view.items
                    ),
                }
            ),
            language="vi",
            terminal_at=0.0,
            commit_outcome="unknown",
        )
        manager._jobs[unknown_id].reservation_settled.set()

        # Let the running worker finish naturally (terminal).
        release_worker.set()
        supervisor = manager._jobs[job_view.job_id].supervisor
        assert supervisor is not None
        await asyncio.wait_for(asyncio.shield(supervisor), timeout=5.0)

        # Still NOT ready because `unknown_id` has commit_outcome == "unknown"!
        unknown_report = manager.cutover_readiness()
        self.assertFalse(unknown_report.ready)
        self.assertIn(unknown_id, unknown_report.unsettled_job_ids)

        # 4. Once unknown job is explicitly reconciled AND admission is closed -> cutover ready!
        manager.mark_reconciled(unknown_id)
        final_report = manager.cutover_readiness()
        self.assertTrue(final_report.ready)
        self.assertFalse(final_report.admission_open)
        self.assertEqual(final_report.active_job_ids, ())
        self.assertEqual(final_report.unsettled_job_ids, ())
        self.assertIs(manager.assert_cutover_ready().ready, True)


if __name__ == "__main__":
    unittest.main()
