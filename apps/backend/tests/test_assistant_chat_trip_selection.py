"""Unit tests for Task 8: owner-scoped trip search, selection turns, and bounded context."""

import asyncio
import unittest
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

from fastapi import HTTPException
from langchain_core.messages import BaseMessage
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.model.config import AgentModelConfig
from src.agentic.model.token_counter import TokenCount
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.context_budget import build_context_budget
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.assistant_chat.contract import (
    AssistantDecision,
    AssistantRunRequest,
)
from src.agentic.workflows.assistant_chat.graph import AssistantChatGraph
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.trip_states import TripStateModel
from src.modules.assistant_chat import assistant_chat_service as ac_mod
from src.modules.assistant_chat.assistant_chat_dto import TripChoicePage
from src.modules.assistant_chat.assistant_chat_service import AssistantChatService
from src.modules.trip.trip_service import TripChoiceSummary, TripService
from src.services.destination_registry import DestinationRegistry
from tests.test_conversation_api import _InMemoryConversationAsyncSession

_SYNTHETIC_CREDENTIAL = "synthetic-not-a-secret"


def _auth_user(user_id: str = "user-a", jti: str = "jti-a") -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=user_id,
        role="user",
        jti=jti,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )


def _trip_row(
    *,
    user_id: str,
    destination_id: str,
    title: str,
    start: date,
    end: date,
    updated_at: datetime | None = None,
    deleted_at: datetime | None = None,
    expires_at: datetime | None = None,
    version: int = 1,
) -> TripStateModel:
    now = updated_at or datetime.now(UTC)
    return TripStateModel(
        trip_id=uuid4(),
        user_id=user_id,
        destination_id=destination_id,
        title=title,
        start_date=start,
        end_date=end,
        status="planned",
        version=version,
        state_json={"secret_trip_marker": f"DETAIL-{title}"},
        created_at=now,
        updated_at=now,
        deleted_at=deleted_at,
        expires_at=expires_at or (datetime.now(UTC) + timedelta(days=30)),
    )


class _FakeModel:
    def __init__(self, responses: list[Any]) -> None:
        self._responses = list(responses)
        self.calls: list[list[BaseMessage]] = []

    def structured(self, schema: type[Any], **_: Any) -> Any:
        parent = self

        class _Runner:
            async def ainvoke(self, messages: list[BaseMessage], **__: Any) -> Any:
                parent.calls.append(list(messages))
                nxt = parent._responses.pop(0)
                return nxt if isinstance(nxt, schema) else schema.model_validate(nxt)

        return _Runner()


class _FakeCounter:
    async def count(self, messages: Sequence[BaseMessage]) -> TokenCount:
        total = sum(len(str(getattr(item, "content", ""))) for item in messages)
        return TokenCount(tokens=max(1, total // 4), source="estimated")


def _model_config() -> AgentModelConfig:
    return AgentModelConfig(
        provider="openai",
        model="gpt-4o-mini",
        api_key=_SYNTHETIC_CREDENTIAL,
        timeout_ms=10_000,
        max_retries=1,
        temperature=0.0,
        max_output_tokens=1024,
        context_window_tokens=16_000,
    )


def _runtime(model: _FakeModel, events: list[TraceEvent], user_id: str = "user-a") -> AgentRuntime:
    async def sink(event: TraceEvent) -> None:
        events.append(event)

    context = AuthenticatedRunContext(
        user_id=user_id,
        trip_id=None,
        destination_id=None,
        agent_session_id=uuid4(),
        run_id=uuid4(),
        actor="assistant_chat",
    )
    return AgentRuntime(
        context=context,
        model=model,  # type: ignore[arg-type]
        trace=TraceRecorder(context=context, sink=sink),
        model_provider="openai",
        model_name="gpt-4o-mini",
    )


class _TripSearchSpyDb(_InMemoryConversationAsyncSession):
    """Extends in-memory conversation DB with TripService.search_trip_choices SQL inspection."""

    def __init__(self) -> None:
        super().__init__()
        self.trips: dict[UUID, TripStateModel] = {}
        self.executed_sql: list[str] = []

    def add_trip(self, row: TripStateModel) -> None:
        self.trips[row.trip_id] = row
        self.committed_trips[row.trip_id] = row

    async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> Any:
        sql_text = str(statement)
        self.executed_sql.append(sql_text)
        return await super().execute(statement, *args, **kwargs)


class AssistantChatTripSelectionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        ac_mod.ASSISTANT_RUNS.clear()
        ac_mod.RESERVED.clear()
        self.db = _TripSearchSpyDb()
        self.enabled_ids = frozenset(
            item.destination_id for item in DestinationRegistry().catalog()
        )
        self.addCleanup(ac_mod.ASSISTANT_RUNS.clear)
        self.addCleanup(ac_mod.RESERVED.clear)

    async def test_many_matches_do_not_load_trip_detail(self) -> None:
        owner = _auth_user("user-a")
        t1 = _trip_row(
            user_id="user-a",
            destination_id="da-lat",
            title="Đà Lạt cuối tuần",
            start=date(2026, 12, 20),
            end=date(2026, 12, 22),
            updated_at=datetime(2026, 12, 15, 1, 0, tzinfo=UTC),
        )
        t2 = _trip_row(
            user_id="user-a",
            destination_id="da-lat",
            title="Đà Lạt tháng 1",
            start=date(2027, 1, 10),
            end=date(2027, 1, 12),
            updated_at=datetime(2026, 12, 14, 1, 0, tzinfo=UTC),
        )
        load_trip_detail = AsyncMock(side_effect=AssertionError("Must not load detail before pick"))

        async def fake_search(
            user_id: str,
            *,
            enabled_destination_ids: Sequence[str],
            query: str = "",
            destination_id: str | None = None,
            cursor: str | None = None,
            limit: int = 5,
        ) -> tuple[list[TripChoiceSummary], str | None]:
            self.assertEqual(user_id, "user-a")
            self.assertTrue(set(enabled_destination_ids).issubset(self.enabled_ids))
            return (
                [
                    TripChoiceSummary(
                        trip_id=t.trip_id,
                        title=t.title,
                        destination_id=str(t.destination_id),
                        start_date=t.start_date,
                        end_date=t.end_date,
                        updated_at=t.updated_at,
                    )
                    for t in (t1, t2)
                ],
                None,
            )

        service = AssistantChatService(
            cast(AsyncSession, self.db),
            trip_searcher=fake_search,
            trip_context_loader=load_trip_detail,
        )
        session = await service.create_session(owner, "Tìm chuyến")
        page = await service.find_trip_choices(owner, session.agent_session_id, "Đà Lạt")

        self.assertGreater(len(page.items), 1)
        load_trip_detail.assert_not_called()
        self.assertTrue(all(item.destination_id in self.enabled_ids for item in page.items))
        # Each item exposes ONLY ID, title, destination, and dates.
        for item in page.items:
            self.assertEqual(
                set(item.model_dump().keys()),
                {"trip_id", "title", "destination_id", "start_date", "end_date"},
            )

        # Also verify graph stops and asks user to choose without calling load_trip_detail.
        events: list[TraceEvent] = []
        model = _FakeModel(
            [
                AssistantDecision(
                    action="find_trips",
                    outcome="clarification",
                    trip_query="Đà Lạt",
                )
            ]
        )

        async def graph_finder(query: str) -> TripChoicePage:
            return page

        graph = AssistantChatGraph(
            _runtime(model, events),
            destinations=DestinationRegistry(),
            trip_finder=graph_finder,
            trip_context_loader=load_trip_detail,
            counter=_FakeCounter(),
            budget=build_context_budget(_model_config()),
        )
        result = await graph.run(
            AssistantRunRequest(
                content="Chuyến Đà Lạt của tôi ngày mai đi đâu?",
                language="vi",
                client_turn_id="turn-many-0001",
            )
        )
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.outcome, "clarification")
        self.assertIsNotNone(result.trip_choices)
        self.assertEqual(len(result.trip_choices.items), 2)  # type: ignore[union-attr]
        load_trip_detail.assert_not_called()

    async def test_other_owner_or_disabled_destination_not_returned(self) -> None:
        # Inspect the real SQL query compiled by TripService.search_trip_choices
        captured_statements: list[Any] = []

        class _SqlCaptureSession:
            async def execute(self, stmt: Any) -> Any:
                captured_statements.append(stmt)

                class _Empty:
                    def all(self) -> list[Any]:
                        return []

                return _Empty()

        trip_service = TripService(cast(AsyncSession, _SqlCaptureSession()))
        rows, cursor = await trip_service.search_trip_choices(
            "user-a",
            enabled_destination_ids=sorted(self.enabled_ids),
            query="Đà Lạt",
            limit=5,
        )
        self.assertEqual(rows, [])
        self.assertIsNone(cursor)
        self.assertEqual(len(captured_statements), 1)
        compiled = str(captured_statements[0].compile())
        # Must filter owner AND enabled destinations in SQL, and NEVER select state_json!
        self.assertIn("trip_states.user_id =", compiled)
        self.assertIn("trip_states.destination_id IN", compiled)
        self.assertIn("trip_states.deleted_at IS NULL", compiled)
        self.assertIn("trip_states.expires_at >", compiled)
        self.assertNotIn("trip_states.state_json", compiled)

        # Explicitly requesting a disabled destination returns empty without querying DB.
        disabled_rows, disabled_cursor = await trip_service.search_trip_choices(
            "user-a",
            enabled_destination_ids=sorted(self.enabled_ids),
            destination_id="phu-quoc",
            limit=5,
        )
        self.assertEqual(disabled_rows, [])
        self.assertIsNone(disabled_cursor)
        self.assertEqual(len(captured_statements), 1)

    async def test_choice_must_belong_to_current_selection_turn(self) -> None:
        owner = _auth_user("user-a")
        t1 = _trip_row(
            user_id="user-a",
            destination_id="da-lat",
            title="Chuyến 1",
            start=date(2026, 12, 20),
            end=date(2026, 12, 22),
        )
        t2 = _trip_row(
            user_id="user-a",
            destination_id="nha-trang",
            title="Chuyến 2",
            start=date(2026, 12, 25),
            end=date(2026, 12, 27),
        )
        t3_unlisted = _trip_row(
            user_id="user-a",
            destination_id="da-lat",
            title="Chuyến ngoài danh sách",
            start=date(2027, 2, 1),
            end=date(2027, 2, 3),
        )
        all_trips = {t1.trip_id: t1, t2.trip_id: t2, t3_unlisted.trip_id: t3_unlisted}
        search_batches = [[t1, t2], [t2]]

        async def fake_search(
            user_id: str,
            *,
            enabled_destination_ids: Sequence[str],
            query: str = "",
            destination_id: str | None = None,
            cursor: str | None = None,
            limit: int = 5,
        ) -> tuple[list[TripChoiceSummary], str | None]:
            batch = search_batches.pop(0)
            return (
                [
                    TripChoiceSummary(
                        trip_id=t.trip_id,
                        title=t.title,
                        destination_id=str(t.destination_id),
                        start_date=t.start_date,
                        end_date=t.end_date,
                        updated_at=t.updated_at,
                    )
                    for t in batch
                ],
                None,
            )

        async def fake_verify_trip(
            db: AsyncSession, user_id: str, trip_id: UUID
        ) -> TripStateModel | None:
            row = all_trips.get(trip_id)
            if row is None or row.user_id != user_id:
                return None
            return row

        service = AssistantChatService(
            cast(AsyncSession, self.db),
            trip_searcher=fake_search,
            trip_verifier=fake_verify_trip,
        )
        session = await service.create_session(owner, "Chọn chuyến")

        turn1 = await service.find_trip_choices(owner, session.agent_session_id, "")
        turn2 = await service.find_trip_choices(owner, session.agent_session_id, "Nha Trang")
        self.assertNotEqual(turn1.selection_turn_id, turn2.selection_turn_id)

        # Stale selection_turn_id from turn 1 -> 409 Conflict.
        with self.assertRaises(HTTPException) as stale_err:
            await service.select_trip(
                owner, session.agent_session_id, turn1.selection_turn_id, t1.trip_id
            )
        self.assertEqual(stale_err.exception.status_code, 409)

        # Trip ID not offered in current selection turn -> 409 Conflict.
        with self.assertRaises(HTTPException) as unlisted_err:
            await service.select_trip(
                owner, session.agent_session_id, turn2.selection_turn_id, t3_unlisted.trip_id
            )
        self.assertEqual(unlisted_err.exception.status_code, 409)

        # Valid selection from turn 2 succeeds, keeps session unpinned (trip_id=None, destination_id=None).
        updated = await service.select_trip(
            owner, session.agent_session_id, turn2.selection_turn_id, t2.trip_id
        )
        self.assertEqual(updated.kind, "assistant_chat")
        self.assertIsNone(updated.trip_id)
        self.assertIsNone(updated.destination_id)
        self.assertIsNone(updated.summary)

        # Reusing the already-consumed selection_turn_id -> 409 Conflict.
        with self.assertRaises(HTTPException) as reused_err:
            await service.select_trip(
                owner, session.agent_session_id, turn2.selection_turn_id, t2.trip_id
            )
        self.assertEqual(reused_err.exception.status_code, 409)

    async def test_switch_trip_excludes_previous_context(self) -> None:
        owner = _auth_user("user-a")
        trip_a = _trip_row(
            user_id="user-a",
            destination_id="da-lat",
            title="Chuyến Đà Lạt Alpha",
            start=date(2026, 12, 20),
            end=date(2026, 12, 22),
            version=2,
        )
        trip_b = _trip_row(
            user_id="user-a",
            destination_id="nha-trang",
            title="Chuyến Nha Trang Beta",
            start=date(2026, 12, 26),
            end=date(2026, 12, 28),
            version=5,
        )
        trips_by_id = {trip_a.trip_id: trip_a, trip_b.trip_id: trip_b}
        captured_prompts: list[str] = []

        class _RecordingGraph:
            async def run(
                self,
                body: AssistantRunRequest,
                *,
                history: tuple[BaseMessage, ...] = (),
                on_stage: Any = None,
                language: str | None = None,
                selected_trip_context: dict[str, Any] | None = None,
                trip_finder: Any = None,
                trip_context_loader: Any = None,
            ) -> Any:
                from src.agentic.workflows.assistant_chat.contract import AssistantTurnResult

                prompt_snapshot = (
                    f"QUERY={body.content} | "
                    f"HISTORY={[m.content for m in history]} | "
                    f"CTX={selected_trip_context}"
                )
                captured_prompts.append(prompt_snapshot)
                marker = (selected_trip_context or {}).get("trip_marker", "NONE")
                return AssistantTurnResult(
                    status="completed",
                    outcome="trip_qa",
                    destination_id=(selected_trip_context or {}).get("destination_id"),
                    answer=f"Chi tiết chuyến: {marker}",
                )

        @asynccontextmanager
        async def session_factory() -> AsyncIterator[AsyncSession]:
            yield cast(AsyncSession, self.db)

        @asynccontextmanager
        async def graph_factory(
            runtime: Any, destinations: Any, session: AsyncSession
        ) -> AsyncIterator[_RecordingGraph]:
            yield _RecordingGraph()

        def runtime_factory(
            *, context: AuthenticatedRunContext, session: Any, trace_sink: Any
        ) -> Any:
            return type("_R", (), {"context": context, "trace_sink": trace_sink})()

        async def fake_search(
            user_id: str,
            *,
            enabled_destination_ids: Sequence[str],
            query: str = "",
            destination_id: str | None = None,
            cursor: str | None = None,
            limit: int = 5,
        ) -> tuple[list[TripChoiceSummary], str | None]:
            return (
                [
                    TripChoiceSummary(
                        trip_id=t.trip_id,
                        title=t.title,
                        destination_id=str(t.destination_id),
                        start_date=t.start_date,
                        end_date=t.end_date,
                        updated_at=t.updated_at,
                    )
                    for t in (trip_a, trip_b)
                ],
                None,
            )

        async def fake_verify_trip(
            db: AsyncSession, user_id: str, trip_id: UUID
        ) -> TripStateModel | None:
            row = trips_by_id.get(trip_id)
            return row if row and row.user_id == user_id else None

        async def fake_load_context(
            db: AsyncSession, owner_id: str, trip_id: UUID, destination_id: str
        ) -> dict[str, Any]:
            row = trips_by_id[trip_id]
            return {
                "trip_id": str(row.trip_id),
                "destination_id": row.destination_id,
                "version": row.version,
                "title": row.title,
                "trip_marker": f"SECRET_DETAIL_{row.title}",
            }

        service = AssistantChatService(
            cast(AsyncSession, self.db),
            session_factory=session_factory,
            graph_factory=graph_factory,
            runtime_factory=runtime_factory,
            trip_searcher=fake_search,
            trip_verifier=fake_verify_trip,
            trip_context_loader=fake_load_context,
        )
        session = await service.create_session(owner, "Đổi chuyến")

        # Select Trip A and run turn 1.
        page1 = await service.find_trip_choices(owner, session.agent_session_id, "")
        await service.select_trip(
            owner, session.agent_session_id, page1.selection_turn_id, trip_a.trip_id
        )
        run1 = await service.start_run(
            owner,
            session.agent_session_id,
            AssistantRunRequest(
                content="Ngày mai tôi đi đâu?",
                language="vi",
                client_turn_id="turn-switch-0001",
            ),
        )
        while (
            await service.get_run(owner, session.agent_session_id, run1.run_id)
        ).status == "running":
            await asyncio.sleep(0.01)

        # Switch to Trip B and run turn 2.
        page2 = await service.find_trip_choices(owner, session.agent_session_id, "")
        await service.select_trip(
            owner, session.agent_session_id, page2.selection_turn_id, trip_b.trip_id
        )
        run2 = await service.start_run(
            owner,
            session.agent_session_id,
            AssistantRunRequest(
                content="Chuyến này có lịch trình gì?",
                language="vi",
                client_turn_id="turn-switch-0002",
            ),
        )
        while (
            await service.get_run(owner, session.agent_session_id, run2.run_id)
        ).status == "running":
            await asyncio.sleep(0.01)

        self.assertEqual(len(captured_prompts), 2)
        self.assertIn("SECRET_DETAIL_Chuyến Đà Lạt Alpha", captured_prompts[0])
        self.assertNotIn("SECRET_DETAIL_Chuyến Nha Trang Beta", captured_prompts[0])

        # After switching to Trip B, Trip A context & Trip A assistant answers MUST be excluded!
        self.assertIn("SECRET_DETAIL_Chuyến Nha Trang Beta", captured_prompts[1])
        self.assertNotIn("SECRET_DETAIL_Chuyến Đà Lạt Alpha", captured_prompts[1])
        self.assertNotIn(str(trip_a.trip_id), captured_prompts[1])

        # History in DB is preserved (both turns' user + assistant messages remain stored).
        self.assertEqual(len(self.db.committed_messages), 4)


if __name__ == "__main__":
    unittest.main()
