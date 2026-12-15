"""Task 12 unit tests: post-answer memory suggestions, strict consent/expiry/JWT, and Place Q&A isolation."""

import asyncio
import unittest
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.workflows.assistant_chat.contract import AssistantRunRequest, AssistantTurnResult
from src.agentic.workflows.place_qa.contract import PlaceQaDecision
from src.middlewares.auth_middleware import AuthenticatedUser
from src.modules.assistant_chat import assistant_chat_service as ac_mod
from src.modules.assistant_chat.assistant_chat_service import AssistantChatService
from src.modules.itinerary_proposal.itinerary_proposal_service import ItineraryProposalService
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import (
    PRIVATE_INPUT_PLACEHOLDER,
    MemoryProposalService,
    MemoryProposalStore,
    prepare_memory_input,
)
from src.modules.narration.narration_dto import NarrationRequest
from src.modules.narration.narration_service import NarrationService
from src.modules.trip_companion import companion_runs
from src.modules.trip_companion.companion_dto import CompanionRunRequest
from src.modules.trip_companion.companion_service import TripCompanionService
from src.shared.memory_dto import (
    ConfirmMemoryProposalRequest,
    CreateMemoryRequest,
    MemoryItemResponse,
)
from tests.companion_fakes import CompanionFakeDb
from tests.test_conversation_api import _InMemoryConversationAsyncSession
from tests.test_itinerary_proposal import _make_candidate
from tests.test_trip_companion_context import _trip as _companion_context
from tests.test_trip_companion_service import _answer as _companion_answer
from tests.test_trip_companion_service import _Graph as _CompanionGraph
from tests.test_trip_companion_service import _trip_row as _companion_trip_row


def _auth_user(
    user_id: str = "user-mem",
    jti: str = "jti-1",
    *,
    now: datetime | None = None,
) -> AuthenticatedUser:
    base = now or datetime.now(UTC)
    return AuthenticatedUser(
        user_id=user_id,
        role="user",
        jti=jti,
        expires_at=base + timedelta(hours=1),
    )


class _InMemoryTestDb(_InMemoryConversationAsyncSession):
    async def scalar(self, stmt: Any) -> Any:
        return (await self.execute(stmt)).scalar_one_or_none()

    async def scalars(self, stmt: Any) -> Any:
        return (await self.execute(stmt)).scalars()


class _InMemoryMemoryRepo:
    """Minimal MemoryService double for offline Task 12 tests; tracks every insert/delete."""

    def __init__(self, db: AsyncSession, clock: Any) -> None:
        self.db = db
        self.clock = clock
        self.items: dict[UUID, MemoryItemResponse] = {}
        self.insert_spy = AsyncMock(side_effect=self._create)
        self.delete_spy = AsyncMock(side_effect=self._delete)

    def _destination(self, destination_id: str | None) -> None:
        return None

    async def lock_owner(self, user_id: str) -> None:
        return None

    async def preview(
        self, user_id: str, content: Any
    ) -> tuple[tuple[MemoryItemResponse, ...], tuple[MemoryItemResponse, ...]]:
        existing = tuple(
            item
            for item in self.items.values()
            if item.kind == content.kind and item.scope == content.scope
        )
        return existing, ()

    async def create(
        self, user_id: str, body: CreateMemoryRequest, *args: Any, **kwargs: Any
    ) -> MemoryItemResponse:
        return await self.insert_spy(user_id, body, *args, **kwargs)

    async def _create(
        self, user_id: str, body: CreateMemoryRequest, *_: Any, **__: Any
    ) -> MemoryItemResponse:
        now = self.clock()
        days = 30 if body.sensitivity == "sensitive" else 90
        item = MemoryItemResponse(
            memory_id=uuid4(),
            kind=body.kind,
            scope=body.scope,
            destination_id=body.destination_id,
            sensitivity=body.sensitivity,
            value=body.value,
            source=body.source,
            consent_at=now if body.sensitivity == "sensitive" else None,
            expires_at=now + timedelta(days=days),
            created_at=now,
            updated_at=now,
        )
        self.items[item.memory_id] = item
        return item

    async def delete(self, user_id: str, memory_id: UUID) -> None:
        await self.delete_spy(user_id, memory_id)

    async def _delete(self, user_id: str, memory_id: UUID) -> None:
        self.items.pop(memory_id, None)


class _StubAssistantGraph:
    def __init__(self, answer: str = "Mình gợi ý các quán chay ngon ở Đà Lạt nhé.") -> None:
        self.answer = answer
        self.calls: list[AssistantRunRequest] = []
        self.gate: asyncio.Event | None = None

    async def run(
        self,
        body: AssistantRunRequest,
        *,
        history: Any = (),
        on_stage: Any = None,
        language: Any = None,
        **_: Any,
    ) -> AssistantTurnResult:
        self.calls.append(body)
        if self.gate is not None:
            await self.gate.wait()
        return AssistantTurnResult(
            status="completed",
            outcome="general_travel_advice",
            answer=self.answer,
        )


class ChatMemorySuggestionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        ac_mod.ASSISTANT_RUNS.clear()
        ac_mod.RESERVED.clear()
        companion_runs.COMPANION_RUNS.clear()
        companion_runs.RESERVED.clear()
        self.addCleanup(ac_mod.ASSISTANT_RUNS.clear)
        self.addCleanup(ac_mod.RESERVED.clear)
        self.addCleanup(companion_runs.COMPANION_RUNS.clear)
        self.addCleanup(companion_runs.RESERVED.clear)

        self.now = datetime(2026, 12, 15, 3, 0, tzinfo=UTC)
        self.clock = lambda: self.now
        self.db = _InMemoryTestDb()
        self.store = MemoryProposalStore()
        self.memory_repo = _InMemoryMemoryRepo(cast(AsyncSession, self.db), self.clock)
        self.memory_proposals = MemoryProposalService(
            cast(MemoryService, self.memory_repo),
            store=self.store,
            clock=self.clock,
        )

    def _assistant_service(
        self,
        graph: _StubAssistantGraph,
        *,
        memory_proposals: MemoryProposalService | None = None,
    ) -> AssistantChatService:
        @asynccontextmanager
        async def session_factory() -> AsyncIterator[AsyncSession]:
            yield cast(AsyncSession, self.db)

        @asynccontextmanager
        async def graph_factory(*_: Any) -> AsyncIterator[_StubAssistantGraph]:
            yield graph

        def runtime_factory(*, context: AuthenticatedRunContext, **_: Any) -> Any:
            return type("_R", (), {"context": context})()

        return AssistantChatService(
            cast(AsyncSession, self.db),
            session_factory=session_factory,
            graph_factory=graph_factory,
            runtime_factory=runtime_factory,
            memory_proposals=memory_proposals or self.memory_proposals,
        )

    async def _settle_assistant(
        self, service: AssistantChatService, user: AuthenticatedUser, session_id: UUID, run_id: UUID
    ) -> Any:
        record = ac_mod.ASSISTANT_RUNS.get(run_id)
        if record is not None and record.task is not None:
            await asyncio.wait_for(asyncio.shield(record.task), timeout=5.0)
        return await service.get_run(user, session_id, run_id)

    async def test_suggestion_after_answer_without_write(self) -> None:
        user = _auth_user(now=self.now)
        graph = _StubAssistantGraph("Mình đã ghi nhận nhu cầu cho câu trả lời này.")
        graph.gate = asyncio.Event()
        service = self._assistant_service(graph)
        session = await service.create_session(user, "Tư vấn ẩm thực")

        started = await service.start_run(
            user,
            session.agent_session_id,
            AssistantRunRequest(
                content="Tôi thích ăn chay. Gợi ý chuẩn bị đi chơi cuối tuần?",
                language="vi",
                client_turn_id="mem-after-0001",
            ),
        )
        # While running, answer has not arrived yet -> suggestion MUST NOT appear before answer.
        self.assertEqual(started.status, "running")
        self.assertIsNone(started.memory_suggestion)
        self.memory_repo.insert_spy.assert_not_called()

        graph.gate.set()
        result = await self._settle_assistant(
            service, user, session.agent_session_id, started.run_id
        )

        self.assertEqual(result.status, "completed")
        self.assertIsNotNone(result.assistant_message)
        self.assertIsNotNone(result.memory_suggestion)
        self.assertEqual(result.memory_suggestion.status, "proposed")
        self.assertEqual(len(result.memory_suggestion.proposals), 1)
        proposal = result.memory_suggestion.proposals[0]
        self.assertEqual(proposal.retention_days, 90)
        self.assertFalse(proposal.requires_sensitive_consent)
        # No memory write occurs until explicit confirm!
        self.memory_repo.insert_spy.assert_not_called()

        # Also verify TripCompanion emits suggestion AFTER answer completes, not while running.
        comp_db = CompanionFakeDb()
        trip = _companion_trip_row(owner=user.user_id)
        comp_db.add(trip)
        comp_gate = asyncio.Event()
        comp_graph = _CompanionGraph(_companion_answer(), gate=comp_gate)

        @asynccontextmanager
        async def comp_session() -> AsyncIterator[AsyncSession]:
            yield cast(AsyncSession, comp_db)

        @asynccontextmanager
        async def comp_graph_factory(*_: Any) -> AsyncIterator[_CompanionGraph]:
            yield comp_graph

        comp_repo = _InMemoryMemoryRepo(cast(AsyncSession, comp_db), self.clock)
        comp_proposals = MemoryProposalService(
            cast(MemoryService, comp_repo),
            store=self.store,
            clock=self.clock,
        )
        comp_service = TripCompanionService(
            cast(AsyncSession, comp_db),
            user=user,
            memory_proposals=comp_proposals,
            session_factory=comp_session,
            graph_factory=comp_graph_factory,
            runtime_factory=lambda **_: object(),
            context_loader=lambda *_: asyncio.sleep(0, result=_companion_context()),
            trace_sink_factory=lambda *_: lambda _: asyncio.sleep(0),
        )
        comp_started = await comp_service.start_run(
            trip.trip_id,
            CompanionRunRequest(
                content="Tôi thích ăn chay",
                language="vi",
                client_turn_id="comp-mem-0001",
            ),
        )
        self.assertEqual(comp_started.status, "running")
        self.assertIsNone(comp_started.memory_suggestion)
        comp_gate.set()
        comp_record = companion_runs.COMPANION_RUNS[comp_started.run_id]
        assert comp_record.task is not None
        await asyncio.wait_for(asyncio.shield(comp_record.task), timeout=5.0)
        comp_settled = await comp_service.get_run(trip.trip_id, comp_started.run_id)
        self.assertEqual(comp_settled.status, "completed")
        self.assertIsNotNone(comp_settled.memory_suggestion)
        self.assertEqual(comp_settled.memory_suggestion.status, "proposed")
        comp_repo.insert_spy.assert_not_called()
        self.memory_repo.insert_spy.assert_not_called()

        # Confirming as owner writes memory with 90-day retention.
        saved = await self.memory_proposals.confirm(
            user.user_id,
            user.jti,
            proposal.proposal_id,
            ConfirmMemoryProposalRequest(consent_to_sensitive_storage=False),
        )
        self.assertEqual(self.memory_repo.insert_spy.await_count, 1)
        self.assertEqual((saved.expires_at - saved.created_at).days, 90)
        # After confirm, polling the same run must NOT re-offer the already-saved proposal!
        polled_after = await service.get_run(user, session.agent_session_id, started.run_id)
        self.assertIsNone(polled_after.memory_suggestion)

    async def test_trip_budget_is_not_global_preference(self) -> None:
        user = _auth_user(now=self.now)
        graph = _StubAssistantGraph("Mình đã hiểu thông tin chuyến đi của bạn.")
        service = self._assistant_service(graph)
        session = await service.create_session(user, "Hỏi chung")

        for idx, text in enumerate(
            (
                "Chuyến này ngân sách 5 triệu",
                "Nhóm này có hai người",
                "Ăn chay có lợi gì?",
                "Tôi có nên ăn chay khi đi Đà Lạt không?",
            ),
            start=1,
        ):
            with self.subTest(text=text):
                prepared = prepare_memory_input(text, None)
                self.assertEqual(prepared.candidates, ())
                started = await service.start_run(
                    user,
                    session.agent_session_id,
                    AssistantRunRequest(
                        content=text,
                        language="vi",
                        client_turn_id=f"mem-nonpref-{idx:04d}",
                    ),
                )
                settled = await self._settle_assistant(
                    service, user, session.agent_session_id, started.run_id
                )
                self.assertEqual(settled.status, "completed")
                self.assertIsNone(settled.memory_suggestion)
        self.memory_repo.insert_spy.assert_not_called()

    async def test_decline_does_not_cancel_itinerary(self) -> None:
        user = _auth_user(now=self.now)
        graph = _StubAssistantGraph("Đã trả lời câu hỏi du lịch.")
        service = self._assistant_service(graph)
        session = await service.create_session(user, "Lịch trình & sở thích")

        # 1. Pre-existing saved memory AND awaiting_confirmation itinerary proposal.
        existing_mem = await self.memory_repo.create(
            user.user_id,
            CreateMemoryRequest(
                kind="pace",
                scope="global",
                sensitivity="normal",
                value={"preferred_pace": "relaxed"},
                source="Tôi thích đi chậm",
            ),
        )
        prop_service = ItineraryProposalService(cast(AsyncSession, self.db))
        candidate = _make_candidate(session_id=session.agent_session_id, operation="create")
        itinerary_prop = await prop_service.issue(user, session.agent_session_id, candidate)
        self.assertEqual(itinerary_prop.status, "awaiting_confirmation")

        # 2. User states a new preference -> receives memory_suggestion -> declines it.
        started = await service.start_run(
            user,
            session.agent_session_id,
            AssistantRunRequest(
                content="Tôi thích ăn chay",
                language="vi",
                client_turn_id="mem-decline-0001",
            ),
        )
        settled = await self._settle_assistant(
            service, user, session.agent_session_id, started.run_id
        )
        assert settled.memory_suggestion is not None
        proposal_id = settled.memory_suggestion.proposals[0].proposal_id

        self.memory_proposals.decline(user.user_id, user.jti, proposal_id)

        # Declining does NOT write new memory, does NOT delete existing memory, and does NOT cancel itinerary proposal!
        self.assertEqual(len(self.memory_repo.items), 1)
        self.assertIn(existing_mem.memory_id, self.memory_repo.items)
        self.memory_repo.delete_spy.assert_not_called()

        still_waiting = await prop_service.get(
            user, session.agent_session_id, itinerary_prop.proposal_id
        )
        self.assertEqual(still_waiting.status, "awaiting_confirmation")

        # Polling run after decline no longer offers the declined proposal.
        after_decline = await service.get_run(user, session.agent_session_id, started.run_id)
        self.assertIsNone(after_decline.memory_suggestion)

    async def test_sensitive_save_requires_separate_consent(self) -> None:
        user = _auth_user(now=self.now)
        graph = _StubAssistantGraph("Không được gọi với câu thuần sức khỏe.")
        service = self._assistant_service(graph)
        session = await service.create_session(user, "Sức khỏe")

        started = await service.start_run(
            user,
            session.agent_session_id,
            AssistantRunRequest(
                content="Tôi bị dị ứng đậu phộng",
                language="vi",
                client_turn_id="mem-sens-0001",
            ),
        )
        # Pure health input skips model completely, stores placeholder, returns safe ack + RAM suggestion!
        self.assertEqual(len(graph.calls), 0)
        self.assertEqual(started.status, "completed")
        self.assertEqual(started.user_message.content, PRIVATE_INPUT_PLACEHOLDER)
        self.assertIsNotNone(started.assistant_message)
        self.assertIsNotNone(started.memory_suggestion)
        assert started.memory_suggestion is not None
        self.assertEqual(started.memory_suggestion.status, "proposed")
        proposal = started.memory_suggestion.proposals[0]
        self.assertTrue(proposal.requires_sensitive_consent)
        self.assertEqual(proposal.sensitivity, "sensitive")
        self.assertEqual(proposal.retention_days, 30)

        # Raw health text MUST NOT appear in any persisted DB message or metadata!
        persisted_dump = " ".join(
            f"{m.content} {m.metadata_json}" for m in self.db.committed_messages.values()
        )
        self.assertNotIn("đậu phộng", persisted_dump)
        self.assertNotIn("dị ứng", persisted_dump)

        # Saving without separate sensitive consent -> 422 and zero memory write.
        with self.assertRaises(HTTPException) as denied:
            await self.memory_proposals.confirm(
                user.user_id,
                user.jti,
                proposal.proposal_id,
                ConfirmMemoryProposalRequest(consent_to_sensitive_storage=False),
            )
        self.assertEqual(denied.exception.status_code, 422)
        self.memory_repo.insert_spy.assert_not_called()

        # Saving WITH explicit separate sensitive consent -> inserts with 30-day TTL.
        saved = await self.memory_proposals.confirm(
            user.user_id,
            user.jti,
            proposal.proposal_id,
            ConfirmMemoryProposalRequest(consent_to_sensitive_storage=True),
        )
        self.assertEqual(self.memory_repo.insert_spy.await_count, 1)
        self.assertEqual(saved.sensitivity, "sensitive")
        self.assertEqual((saved.expires_at - saved.created_at).days, 30)

    async def test_expired_or_changed_jwt_disables_old_proposal(self) -> None:
        user_jti_1 = _auth_user(jti="jti-login-1", now=self.now)
        user_jti_2 = _auth_user(jti="jti-login-2", now=self.now)
        graph = _StubAssistantGraph("Mình gợi ý các món chay.")
        service = self._assistant_service(graph)
        session = await service.create_session(user_jti_1, "Phiên 1")

        started = await service.start_run(
            user_jti_1,
            session.agent_session_id,
            AssistantRunRequest(
                content="Tôi thích ăn chay",
                language="vi",
                client_turn_id="mem-jwt-0001",
            ),
        )
        settled = await self._settle_assistant(
            service, user_jti_1, session.agent_session_id, started.run_id
        )
        assert settled.memory_suggestion is not None
        proposal_id = settled.memory_suggestion.proposals[0].proposal_id

        # 1. Changed JWT (new login jti) cannot see or confirm the proposal.
        other_login_poll = await service.get_run(
            user_jti_2, session.agent_session_id, started.run_id
        )
        self.assertIsNone(other_login_poll.memory_suggestion)
        with self.assertRaises(HTTPException) as wrong_jti:
            await self.memory_proposals.confirm(
                user_jti_2.user_id,
                user_jti_2.jti,
                proposal_id,
                ConfirmMemoryProposalRequest(consent_to_sensitive_storage=False),
            )
        self.assertEqual(wrong_jti.exception.status_code, 404)

        # 2. Expired clock (> 15m TTL) hides suggestion and rejects confirm with 404.
        self.now = self.now + timedelta(minutes=16)
        expired_poll = await service.get_run(user_jti_1, session.agent_session_id, started.run_id)
        self.assertIsNone(expired_poll.memory_suggestion)
        with self.assertRaises(HTTPException) as expired_confirm:
            await self.memory_proposals.confirm(
                user_jti_1.user_id,
                user_jti_1.jti,
                proposal_id,
                ConfirmMemoryProposalRequest(consent_to_sensitive_storage=False),
            )
        self.assertEqual(expired_confirm.exception.status_code, 404)
        self.memory_repo.insert_spy.assert_not_called()

    async def test_deleted_memory_not_restored_by_history(self) -> None:
        user = _auth_user(now=self.now)
        graph = _StubAssistantGraph("Đã trả lời.")
        service = self._assistant_service(graph)
        session = await service.create_session(user, "Xóa sở thích")

        # Turn 1: User states preference, confirms save, then deletes that memory.
        run1 = await service.start_run(
            user,
            session.agent_session_id,
            AssistantRunRequest(
                content="Tôi thích ăn chay",
                language="vi",
                client_turn_id="mem-del-0001",
            ),
        )
        settled1 = await self._settle_assistant(
            service, user, session.agent_session_id, run1.run_id
        )
        assert settled1.memory_suggestion is not None
        saved = await self.memory_proposals.confirm(
            user.user_id,
            user.jti,
            settled1.memory_suggestion.proposals[0].proposal_id,
            ConfirmMemoryProposalRequest(consent_to_sensitive_storage=False),
        )
        await self.memory_repo.delete(user.user_id, saved.memory_id)
        self.assertEqual(self.memory_repo.items, {})

        # Turn 2: Subsequent ordinary question in the same session does NOT re-extract or restore deleted memory!
        run2 = await service.start_run(
            user,
            session.agent_session_id,
            AssistantRunRequest(
                content="Đà Lạt buổi tối có gì vui?",
                language="vi",
                client_turn_id="mem-del-0002",
            ),
        )
        settled2 = await self._settle_assistant(
            service, user, session.agent_session_id, run2.run_id
        )
        self.assertIsNone(settled2.memory_suggestion)
        self.assertEqual(self.memory_repo.items, {})
        self.assertEqual(self.memory_repo.insert_spy.await_count, 1)

        # Restart (clear RAM) + replay turn 1 from DB -> never recreates proposal from history!
        ac_mod.ASSISTANT_RUNS.clear()
        replayed = await service.start_run(
            user,
            session.agent_session_id,
            AssistantRunRequest(
                content="Tôi thích ăn chay",
                language="vi",
                client_turn_id="mem-del-0001",
            ),
        )
        self.assertIsNone(replayed.memory_suggestion)
        self.assertEqual(self.memory_repo.items, {})

    async def test_place_qa_never_invokes_memory(self) -> None:
        user = _auth_user(now=self.now)
        with (
            unittest.mock.patch(
                "src.modules.memory_proposal.memory_proposal_service.MemoryProposalService.suggest_for_input",
                new_callable=AsyncMock,
                side_effect=AssertionError("Place Q&A must never invoke MemoryProposalService"),
            ) as mock_suggest,
            unittest.mock.patch(
                "src.agentic.memory.reader.MemoryReader.read_user_preferences",
                new_callable=AsyncMock,
                side_effect=AssertionError("Place Q&A must never invoke MemoryReader"),
            ) as mock_reader,
        ):
            service = NarrationService(cast(AsyncSession, self.db), user=user)
            service._classify_place_qa_scope = AsyncMock(  # type: ignore[method-assign]
                return_value=PlaceQaDecision(
                    route="out_of_scope",
                    out_of_scope_reason="general_out_of_scope",
                )
            )
            response = await service.narrate(
                NarrationRequest(
                    destination_id="da-lat",
                    question="Tôi thích ăn chay",
                    intent="knowledge",
                ),
                subject=user.user_id,
            )
        self.assertEqual(response.outcome, "out_of_scope")
        mock_suggest.assert_not_called()
        mock_reader.assert_not_called()

    async def test_memory_suggestion_failure_does_not_rollback_answer(self) -> None:
        user = _auth_user(now=self.now)
        failing_proposals = MagicMock()
        failing_proposals.suggest_for_input = AsyncMock(
            side_effect=RuntimeError("memory subsystem unavailable")
        )
        graph = _StubAssistantGraph("Câu trả lời đã được lưu an toàn.")

        @asynccontextmanager
        async def session_factory() -> AsyncIterator[AsyncSession]:
            yield cast(AsyncSession, self.db)

        @asynccontextmanager
        async def graph_factory(*_: Any) -> AsyncIterator[_StubAssistantGraph]:
            yield graph

        service = AssistantChatService(
            cast(AsyncSession, self.db),
            memory_proposals=failing_proposals,
            session_factory=session_factory,
            graph_factory=graph_factory,
            runtime_factory=lambda **_: object(),
            trace_sink_factory=lambda *_: lambda _: asyncio.sleep(0),
        )
        session = await service.create_session(user, "Lỗi gợi ý bộ nhớ")
        started = await service.start_run(
            user,
            session.agent_session_id,
            AssistantRunRequest(
                content="Tôi thích ăn chay",
                language="vi",
                client_turn_id="mem-fail-0001",
            ),
        )
        settled = await self._settle_assistant(
            service, user, session.agent_session_id, started.run_id
        )
        self.assertEqual(settled.status, "completed")
        self.assertIsNotNone(settled.assistant_message)
        assert settled.assistant_message is not None
        self.assertEqual(settled.assistant_message.content, "Câu trả lời đã được lưu an toàn.")
        self.assertIsNone(settled.memory_suggestion)
        self.assertEqual(len(self.db.committed_messages), 2)


if __name__ == "__main__":
    unittest.main()
