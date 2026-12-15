"""Regression tests for Chat tong reviewer findings."""

import asyncio
import unittest
from contextlib import AsyncExitStack, ExitStack, asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

from fastapi import HTTPException
from langchain_core.messages import AIMessage, ToolMessage
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.skills.registry import SkillRegistry
from src.agentic.skills.runner import SkillRunner
from src.agentic.tools.adjust_itinerary.contract import AdjustItineraryToolInput
from src.agentic.tools.adjust_itinerary.tool import AdjustItineraryTool
from src.agentic.tools.create_itinerary.contract import CreateItineraryToolInput
from src.agentic.tools.create_itinerary.tool import CreateItineraryTool
from src.agentic.tools.shared.contract import ApprovalStageOutcome, ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.assistant_chat.contract import AssistantChatResult
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.models.memory_items import MemoryItemModel
from src.models.messages import MessageModel
from src.models.trip_states import TripStateModel
from src.modules.assistant_chat.approval_dto import (
    ApprovalReferenceDTO,
    ApprovalRequestDTO,
    ItineraryApprovalPreviewDTO,
    TripSelectionItemDTO,
)
from src.modules.assistant_chat.approval_stage_store import (
    InMemoryApprovalStageStore,
    InMemoryTripSelectionStore,
    StagedApprovalRecord,
)
from src.modules.assistant_chat.assistant_chat_dto import (
    CancelAssistantApprovalRequest,
    ConfirmAssistantApprovalRequest,
    SelectAssistantTripRequest,
    SendAssistantChatMessageRequest,
)
from src.modules.assistant_chat.assistant_chat_service import (
    _SESSION_LOCKS,
    AssistantChatService,
)
from src.modules.conversation.conversation_service import ConversationService
from src.modules.memory.memory_dto import CreateMemoryRequest
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import (
    MemoryProposalService,
    MemoryProposalStore,
)
from src.modules.trip.trip_dto import ReplanItineraryRequest
from src.modules.trip.trip_planning_service import TripPlanningService
from src.modules.trip.trip_service import TripService
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import ItineraryResponse
from src.shared.planning_preview import StagedPlanPreview
from src.shared.trip_profile_dto import BudgetVnd, LodgingPreference, Travelers, TripProfile
from src.shared.trip_state_dto import TripState
from tests.test_assistant_chat_graph import _ScriptedToolModel, _tool_call
from tests.test_memory_api import MemorySession
from tests.test_memory_dtos import content as memory_content

START = date(2026, 12, 20)
OWNER = "reviewer-fix-owner"
MODULE = "src.modules.assistant_chat.assistant_chat_service"


def _sample_itinerary(
    trip_id: UUID,
    *,
    version: int = 1,
    include_lodging: bool = False,
) -> ItineraryResponse:
    slots: list[dict[str, Any]] = [
        {
            "slot_id": "day-1-slot-1",
            "poi_id": "da-lat:poi:001",
            "poi_name": "Ga Đà Lạt",
            "destination_id": "da-lat",
            "start_time": "08:30:00",
            "end_time": "10:00:00",
            "slot_role": "activity",
        },
        {
            "slot_id": "day-1-slot-2",
            "poi_id": "da-lat:poi:002",
            "poi_name": "Hồ Xuân Hương",
            "destination_id": "da-lat",
            "start_time": "10:30:00",
            "end_time": "12:00:00",
            "slot_role": "activity",
        },
    ]
    if include_lodging:
        slots.append(
            {
                "slot_id": "day-1-stay",
                "poi_id": "da-lat:poi:026",
                "poi_name": "Khách sạn Đà Lạt",
                "destination_id": "da-lat",
                "start_time": "14:00:00",
                "end_time": "15:00:00",
                "slot_role": "lodging_checkin",
            }
        )
    return ItineraryResponse.model_validate(
        {
            "trip_id": trip_id,
            "run_id": uuid4(),
            "destination_id": "da-lat",
            "version": version,
            "status": "draft",
            "validation_status": "valid",
            "planner_rounds": 1,
            "weather_status": {},
            "itinerary": {
                "trip_id": str(trip_id),
                "destination_id": "da-lat",
                "days": (
                    {
                        "day_number": 1,
                        "date": START,
                        "slots": tuple(slots),
                    },
                ),
            },
            "validation": {
                "is_valid": True,
                "status": "valid",
                "violations": (),
                "summary": {
                    "total_cost_vnd": 0,
                    "has_incomplete_budget": True,
                    "total_activity_minutes": {},
                    "total_walking_distance_m": {},
                    "unverified_walking_legs": 0,
                },
            },
            "review_round": 1,
            "review_complete": True,
            "requires_user_attention": False,
        }
    )


def _sample_state(
    trip_id: UUID,
    *,
    include_lodging: bool = False,
    bookings: list[dict[str, Any]] | None = None,
) -> TripState:
    response = _sample_itinerary(trip_id, include_lodging=include_lodging)
    profile = TripProfile(
        destination_id="da-lat",
        start_date=START,
        end_date=START,
        travelers=Travelers(adults=2, children=[]),
        budget_vnd=BudgetVnd(total=5_000_000),
        lodging=LodgingPreference(
            mode="selected" if include_lodging else "none",
            accommodation_poi_id="da-lat:poi:026" if include_lodging else None,
        ),
        route="plan",
    )
    return TripState(
        profile=profile,
        itinerary_confirmation="draft",
        itinerary={
            "itinerary": response.itinerary.model_dump(mode="json"),
            "validation": response.validation.model_dump(mode="json"),
        },
        bookings=bookings or [],
    )


class _ScalarResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalars(self) -> "_ScalarResult":
        return self

    def all(self) -> list[Any]:
        return list(self._rows)

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None


class _InMemoryAssistantSession:
    """Minimal in-memory session supporting AgentSessionModel, MessageModel, and TripStateModel."""

    def __init__(self, *, session_row: AgentSessionModel, trips: list[TripStateModel]) -> None:
        self.session_row = session_row
        self.trips = {trip.trip_id: trip for trip in trips}
        self.messages: list[MessageModel] = []

    @asynccontextmanager
    async def begin(self):
        yield self

    async def rollback(self) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def flush(self) -> None:
        return None

    def add(self, row: Any) -> None:
        if isinstance(row, MessageModel):
            self.messages.append(row)
        elif isinstance(row, TripStateModel):
            self.trips[row.trip_id] = row

    def add_all(self, rows: list[Any]) -> None:
        for row in rows:
            self.add(row)

    async def scalar(self, statement: Any) -> Any:
        text = str(statement)
        if "FROM agent_sessions" in text:
            return self.session_row
        if "FROM trip_states" in text:
            params = statement.compile().params
            for value in params.values():
                if isinstance(value, UUID) and value in self.trips:
                    return self.trips[value]
            return next(iter(self.trips.values()), None)
        if "FROM messages" in text:
            return None
        return None

    async def execute(self, statement: Any) -> Any:
        text = str(statement)
        if "FROM messages" in text:
            assistant_rows = [row for row in self.messages if row.role == "assistant"]
            return _ScalarResult(assistant_rows)
        if "FROM trip_states" in text:
            return _ScalarResult(list(self.trips.values()))
        return _ScalarResult([])

    async def scalars(self, statement: Any) -> _ScalarResult:
        return await self.execute(statement)


class _TransactionalAssistantSession(_InMemoryAssistantSession):
    in_transaction = False

    @asynccontextmanager
    async def begin(self):
        self.in_transaction = True
        trip_values = [(trip, trip.version, trip.state_json) for trip in self.trips.values()]
        message_values = [(message, message.metadata_json) for message in self.messages]
        message_count = len(self.messages)
        try:
            yield self
        except Exception:
            for trip, version, state in trip_values:
                trip.version, trip.state_json = version, state
            for message, metadata in message_values:
                message.metadata_json = metadata
            del self.messages[message_count:]
            raise
        finally:
            self.in_transaction = False

    async def rollback(self) -> None:
        if self.in_transaction:
            raise AssertionError("The transaction owner must handle rollback")

    async def commit(self) -> None:
        if self.in_transaction:
            raise AssertionError("The transaction owner must handle commit")

    @asynccontextmanager
    async def begin_nested(self):
        assert self.in_transaction
        yield self

    async def execute(self, statement: Any) -> _ScalarResult:
        if str(statement).startswith("UPDATE trip_states"):
            assert self.in_transaction
            params = statement.compile().params
            trip = self.trips[params["trip_id_1"]]
            if trip.version != params["version_2"]:
                return _ScalarResult([])
            trip.state_json = params["state_json"]
            trip.version += 1
            return _ScalarResult([trip])
        return await super().execute(statement)


class TurnCommitTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        now = datetime.now(UTC)
        self.session_id = uuid4()
        self.trip_id = uuid4()
        self.user = AuthenticatedUser(user_id=OWNER, role="user", jti="turn-commit")
        self.before = _sample_state(self.trip_id)
        self.trip = TripStateModel(
            trip_id=self.trip_id,
            user_id=OWNER,
            destination_id="da-lat",
            title="Da Lat trip",
            start_date=START,
            end_date=START,
            status="draft",
            version=1,
            state_json=self.before.model_dump(mode="json"),
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=1),
        )
        self.db = _TransactionalAssistantSession(
            session_row=AgentSessionModel(
                agent_session_id=self.session_id,
                user_id=OWNER,
                kind="assistant_chat",
                status="active",
                created_at=now,
                updated_at=now,
            ),
            trips=[self.trip],
        )
        self.approvals = InMemoryApprovalStageStore()
        self.selections = InMemoryTripSelectionStore()
        self.service = AssistantChatService(
            self.db,  # type: ignore[arg-type]
            approval_stage_store=self.approvals,
            trip_selection_store=self.selections,
            memory_proposals=SimpleNamespace(suggest_for_input=AsyncMock(return_value=None)),  # type: ignore[arg-type]
        )
        stack = self.enterContext(ExitStack())
        stack.enter_context(patch.object(self.service, "_history", AsyncMock(return_value=[])))
        stack.enter_context(patch.object(self.service, "_write_trace", AsyncMock()))
        stack.enter_context(patch.object(self.service, "_knowledge", self._no_knowledge))
        profile = self.before.profile.model_copy(update={"budget_vnd": BudgetVnd(total=8_000_000)})
        preview = StagedPlanPreview(
            user_id=OWNER,
            trip_id=self.trip_id,
            destination_id="da-lat",
            response=_sample_itinerary(self.trip_id, version=2),
            state=self.before.model_copy(update={"profile": profile}),
            expected_version=1,
            is_new=False,
            previous_state=self.before,
        )
        stack.enter_context(
            patch.object(
                TripPlanningService, "preview_replan_for_chat", AsyncMock(return_value=preview)
            )
        )
        config = stack.enter_context(patch(f"{MODULE}.agent_model_config"))
        config.return_value = SimpleNamespace(context_window_tokens=None, max_output_tokens=100)

    @staticmethod
    @asynccontextmanager
    async def _no_knowledge():
        yield None

    async def _send(self, *answers):
        model = _ScriptedToolModel(list(answers))
        with patch(f"{MODULE}.create_agent_runtime") as runtime:
            runtime.side_effect = lambda **kwargs: SimpleNamespace(
                context=kwargs["context"],
                trace=TraceRecorder(kwargs["context"], kwargs["trace_sink"]),
                model=model,
                model_provider="fake",
                model_name="scripted-tool-model",
            )
            return await self.service.send_message(
                self.session_id, SendAssistantChatMessageRequest(content="Đổi ngân sách"), self.user
            )

    def _adjust_call(self):
        return _tool_call(
            "adjust_itinerary",
            {"trip_id": str(self.trip_id), "budget_total_vnd": 8_000_000},
            "adjust",
        )

    async def _stage_adjustment(self):
        result = await self._send(
            self._adjust_call(), AIMessage(content="Bản điều chỉnh đã sẵn sàng.")
        )
        (approval,) = result.assistant_message.approval_requests
        return approval

    async def test_failed_followup_model_call_leaves_previous_approval_confirmable(self) -> None:
        older = await self._stage_adjustment()
        stored = self.db.messages[-1]

        def fail_after_tool(messages, _tool_choice):
            self.assertIsInstance(messages[-1], ToolMessage)
            self.assertIn("approval_id", messages[-1].content)
            raise ToolError("unavailable", "model")

        with self.assertRaises(HTTPException) as error:
            await self._send(self._adjust_call(), fail_after_tool)
        self.assertEqual(error.exception.status_code, 503)
        self.assertEqual(len(self.db.messages), 2)
        self.assertEqual(stored.metadata_json["approval_requests"][0]["status"], "pending")
        self.assertEqual(
            self.approvals.pending_ids(
                OWNER, self.session_id, ("adjust_itinerary",), datetime.now(UTC)
            ),
            (older.approval_id,),
        )
        decision = await self.service.confirm_approval(
            self.session_id,
            older.approval_id,
            ConfirmAssistantApprovalRequest(idempotency_key="confirm-older"),
            self.user,
        )
        self.assertEqual(decision.approval.status, "approved")

    async def test_metadata_failure_rolls_back_adjustment_and_same_key_retries(self) -> None:
        approval = await self._stage_adjustment()
        stored = self.db.messages[-1]
        request = ConfirmAssistantApprovalRequest(idempotency_key="confirm-retry")
        sync = self.service._sync_message_card_metadata

        async def fail_metadata(*args, **kwargs):
            self.assertEqual(self.trip.version, 2)
            await sync(*args, **kwargs)
            raise RuntimeError("synthetic metadata write failure")

        with patch.object(self.service, "_sync_message_card_metadata", side_effect=fail_metadata):
            with self.assertRaisesRegex(RuntimeError, "synthetic metadata write failure"):
                await self.service.confirm_approval(
                    self.session_id, approval.approval_id, request, self.user
                )

        self.assertEqual(self.trip.version, 1)
        self.assertEqual(self.trip.state_json, self.before.model_dump(mode="json"))
        self.assertEqual(stored.metadata_json["approval_requests"][0]["status"], "pending")
        record = self.approvals.get(approval.approval_id, OWNER, self.session_id, datetime.now(UTC))
        self.assertIsNotNone(record)
        self.assertEqual(record.idempotency_keys, {})

        decision = await self.service.confirm_approval(
            self.session_id, approval.approval_id, request, self.user
        )
        replay = await self.service.confirm_approval(
            self.session_id, approval.approval_id, request, self.user
        )
        self.assertEqual(replay, decision)
        self.assertEqual(decision.approval.status, "approved")
        self.assertEqual(self.trip.version, 2)
        self.assertEqual(stored.metadata_json["approval_requests"][0]["status"], "approved")
        self.assertEqual(stored.metadata_json["created_plan_versions"][0]["version"], 2)

    async def test_single_match_supersedes_prior_picker_without_a_new_card(self) -> None:
        other_trip = TripStateModel(
            trip_id=uuid4(),
            user_id=OWNER,
            destination_id="nha-trang",
            status="draft",
            version=1,
        )
        with patch.object(
            TripService,
            "list_trips",
            side_effect=[([self.trip, other_trip], None), ([self.trip], None)],
        ):
            multi = await self._send(
                _tool_call("list_user_trips", {}, "multi"), AIMessage(content="Chọn chuyến đi.")
            )
            single = await self._send(
                _tool_call("list_user_trips", {"destination_id": "da-lat"}, "single"),
                AIMessage(content="Đã chọn chuyến Đà Lạt."),
            )

        selection = multi.assistant_message.trip_selection
        self.assertIsNotNone(selection)
        self.assertIsNone(single.assistant_message.trip_selection)
        self.assertEqual(
            single.assistant_message.metadata_json["superseded_selection_ids"],
            [str(selection.selection_id)],
        )
        self.assertEqual(
            self.db.messages[1].metadata_json["trip_selection"]["status"], "superseded"
        )
        now = datetime.now(UTC)
        self.assertEqual(
            self.selections.get(selection.selection_id, OWNER, self.session_id, now).status,
            "superseded",
        )
        self.assertEqual(self.selections.active_trip(OWNER, self.session_id, now), self.trip_id)
        with self.assertRaises(HTTPException) as error:
            await self.service.select_trip(
                self.session_id,
                selection.selection_id,
                SelectAssistantTripRequest(trip_id=other_trip.trip_id),
                self.user,
            )
        self.assertEqual(error.exception.status_code, 409)


class _MemoryAssistantSession(_InMemoryAssistantSession):
    def __init__(self, session_row: AgentSessionModel) -> None:
        super().__init__(session_row=session_row, trips=[])
        self.memory = MemorySession()
        self.fail_commit = False
        self.saved_messages: list[tuple[MessageModel, dict[str, Any]]] = []
        self.saved_session_updated_at = session_row.updated_at

    @asynccontextmanager
    async def begin(self):
        try:
            yield self
            await self.commit()
        except (Exception, asyncio.CancelledError):
            await self.rollback()
            raise

    async def commit(self) -> None:
        if self.fail_commit:
            raise RuntimeError("turn commit failed")
        await self.memory.commit()
        self.saved_messages = [(message, message.metadata_json) for message in self.messages]
        self.saved_session_updated_at = self.session_row.updated_at

    async def rollback(self) -> None:
        await self.memory.rollback()
        self.messages = [message for message, _ in self.saved_messages]
        for message, metadata in self.saved_messages:
            message.metadata_json = metadata
        self.session_row.updated_at = self.saved_session_updated_at

    def add(self, row: Any) -> None:
        if isinstance(row, MemoryItemModel):
            self.memory.add(row)
        else:
            super().add(row)

    async def execute(self, statement: Any, *args: Any) -> Any:
        text = str(statement)
        if "memory_items" in text or "pg_advisory_xact_lock" in text:
            return await self.memory.execute(statement, *args)
        if "FROM agent_sessions" in text:
            return _ScalarResult([self.session_row])
        return await super().execute(statement)


class MemoryTurnTransactionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        now = datetime.now(UTC)
        self.session_id = uuid4()
        self.user = AuthenticatedUser(user_id=OWNER, role="user", jti="memory-turn")
        self.db = _MemoryAssistantSession(
            AgentSessionModel(
                agent_session_id=self.session_id,
                user_id=OWNER,
                kind="assistant_chat",
                status="active",
                created_at=now,
                updated_at=now,
            )
        )
        self.approvals = InMemoryApprovalStageStore()
        self.proposals = MemoryProposalStore()
        self.memory_service = MemoryService(self.db)
        self.service = AssistantChatService(
            self.db,
            approval_stage_store=self.approvals,
            trip_selection_store=InMemoryTripSelectionStore(),
            memory_proposals=MemoryProposalService(self.memory_service, store=self.proposals),
            knowledge_factory=TurnCommitTests._no_knowledge,
        )
        self.request = SendAssistantChatMessageRequest(
            content="Tôi thích lịch trình nhẹ nhàng", client_turn_id="memory-turn"
        )
        self.confirm = ConfirmAssistantApprovalRequest(idempotency_key="confirm-memory")
        self.enterContext(patch.object(self.service, "_history", AsyncMock(return_value=[])))
        self.enterContext(patch.object(self.service, "_write_trace", AsyncMock()))
        self.enterContext(
            patch.object(
                self.service, "_capabilities", return_value=SimpleNamespace(skill_prompt_catalog="")
            )
        )
        self.enterContext(patch(f"{MODULE}.create_agent_runtime"))
        graph = self.enterContext(patch(f"{MODULE}.AssistantChatGraph"))
        graph.return_value.run = AsyncMock(return_value="Đã ghi nhận sở thích của bạn.")

    async def _send(self):
        return await self.service.send_message(self.session_id, self.request, self.user)

    async def _stage(self) -> ApprovalRequestDTO:
        (approval,) = (await self._send()).assistant_message.approval_requests
        return approval

    def _assert_pending(self, approval: ApprovalRequestDTO) -> None:
        self.assertEqual(self.db.memory.saved, [])
        self.assertEqual(self.db.saved_messages[-1][1]["approval_requests"][0]["status"], "pending")
        record = self.approvals.find(
            approval.approval_id, OWNER, self.session_id, datetime.now(UTC)
        )
        self.assertEqual(record.status, "pending")
        self.assertEqual(
            self.proposals._items[approval.references.memory_proposal_id].state, "pending"
        )

    async def _fail_metadata(self, approval: ApprovalRequestDTO, failure: Exception) -> None:
        sync = self.service._sync_message_card_metadata

        async def fail_after_sync(*args, **kwargs) -> None:
            await sync(*args, **kwargs)
            raise failure

        with patch.object(self.service, "_sync_message_card_metadata", side_effect=fail_after_sync):
            with self.assertRaises(type(failure)) as raised:
                await self.service.confirm_approval(
                    self.session_id, approval.approval_id, self.confirm, self.user
                )
        self.assertIs(raised.exception, failure)
        self._assert_pending(approval)

    async def test_memory_write_conflict_persists_after_reload(self) -> None:
        approval = await self._stage()
        existing = await self.memory_service.create(
            OWNER,
            CreateMemoryRequest.model_validate(
                {**memory_content(), "value": {"preferred_pace": "packed"}}
            ),
            "existing-memory",
        )

        with self.assertRaises(HTTPException) as raised:
            await self.service.confirm_approval(
                self.session_id, approval.approval_id, self.confirm, self.user
            )

        self.assertEqual(raised.exception.status_code, 409)
        self.assertIn("Conflicting memory exists", raised.exception.detail)
        await self.db.rollback()
        self.assertEqual(await self.memory_service.get(OWNER, existing.memory_id), existing)
        self.assertEqual(len(self.db.memory.saved), 1)
        record = self.approvals.find(
            approval.approval_id, OWNER, self.session_id, datetime.now(UTC)
        )
        assert record is not None
        self.assertEqual(record.status, "conflict")
        self.assertEqual(record.request.status, "conflict")
        self.assertEqual(
            self.proposals._items[approval.references.memory_proposal_id].state, "pending"
        )
        (message,) = (row for row in self.db.messages if row.role == "assistant")
        self.assertEqual(message.metadata_json["approval_requests"][0]["status"], "conflict")
        history = await ConversationService(self.db).list_messages(self.session_id, OWNER)
        (reloaded,) = (card for item in history.items for card in item.approval_requests)
        self.assertEqual(reloaded.approval_id, approval.approval_id)
        self.assertEqual(reloaded.status, "conflict")

    async def test_memory_metadata_failure_rolls_back_and_allows_cancel(self) -> None:
        approval = await self._stage()
        await self._fail_metadata(approval, RuntimeError("card update failed"))

        decision = await self.service.cancel_approval(
            self.session_id, approval.approval_id, CancelAssistantApprovalRequest(), self.user
        )

        self.assertEqual(decision.approval.status, "cancelled")
        self.assertEqual(self.db.memory.saved, [])
        self.assertEqual(self.proposals._items, {})
        self.assertEqual(
            self.db.saved_messages[-1][1]["approval_requests"][0]["status"], "cancelled"
        )

    async def test_memory_metadata_failure_allows_same_key_confirm_and_replay(self) -> None:
        approval = await self._stage()
        await self._fail_metadata(approval, HTTPException(409, "card update failed"))
        proposal = self.proposals._items[approval.references.memory_proposal_id]
        commit = self.db.commit

        async def check_atomic_commit() -> None:
            self.assertEqual(self.db.memory.saved, [])
            self.assertEqual(len(self.db.memory.memories), 1)
            self.assertEqual(
                self.db.messages[-1].metadata_json["approval_requests"][0]["status"], "approved"
            )
            self.assertEqual(proposal.state, "saving")
            self.assertEqual(self.approvals._entries[approval.approval_id].status, "pending")
            await commit()

        with patch.object(self.db, "commit", side_effect=check_atomic_commit) as commit_mock:
            decision = await self.service.confirm_approval(
                self.session_id, approval.approval_id, self.confirm, self.user
            )
            replay = await self.service.confirm_approval(
                self.session_id, approval.approval_id, self.confirm, self.user
            )
        commit_mock.assert_awaited_once()
        self.assertEqual(decision.approval.status, "approved")
        self.assertEqual(decision, replay)
        self.assertEqual(proposal.state, "confirmed")
        self.assertEqual(
            [row.memory_id for row in self.db.memory.saved], [decision.memory_item.memory_id]
        )
        self.assertEqual(
            self.db.saved_messages[-1][1]["approval_requests"][0]["status"], "approved"
        )

    async def test_turn_commit_failure_discards_only_new_memory_proposals(self) -> None:
        existing = await self._stage()
        self.db.fail_commit = True
        with self.assertRaisesRegex(RuntimeError, "turn commit failed"):
            await self._send()

        self.assertEqual(set(self.proposals._items), {existing.references.memory_proposal_id})
        self.assertEqual(set(self.approvals._entries), {existing.approval_id})
        self.assertEqual(len(self.db.messages), 2)
        self._assert_pending(existing)

    async def test_late_replay_discards_only_new_memory_proposals(self) -> None:
        existing = await self._send()
        (approval,) = existing.assistant_message.approval_requests

        async def late_replay(*_args):
            return existing if len(self.proposals._items) == 2 else None

        with patch.object(self.service, "_replay", side_effect=late_replay):
            replay = await self._send()

        self.assertEqual(replay, existing)
        self.assertEqual(set(self.proposals._items), {approval.references.memory_proposal_id})
        self.assertEqual(set(self.approvals._entries), {approval.approval_id})
        self.assertEqual(len(self.db.messages), 2)
        self._assert_pending(approval)


class TripSelectionAndSupersedeStoreTests(unittest.IsolatedAsyncioTestCase):
    def test_bind_active_persists_until_ttl_and_cleans_up_after_expiry(self) -> None:
        store = InMemoryTripSelectionStore(ttl=timedelta(minutes=15))
        session_id = uuid4()
        trip_id = uuid4()
        issued = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)

        store.bind_active(OWNER, session_id, trip_id, issued)

        self.assertEqual(
            store.active_trip(OWNER, session_id, issued + timedelta(minutes=14)), trip_id
        )
        self.assertIsNone(store.active_trip(OWNER, session_id, issued + timedelta(minutes=15)))
        self.assertNotIn((OWNER, session_id), store._active)

    def test_supersede_pending_updates_request_status_when_present(self) -> None:
        store = InMemoryApprovalStageStore()
        session_id = uuid4()
        now = datetime.now(UTC)
        approval_id = uuid4()
        request = ApprovalRequestDTO(
            approval_id=approval_id,
            action_type="create_itinerary",
            status="pending",
            title="Xác nhận lịch trình",
            summary="Chờ xác nhận.",
            references=ApprovalReferenceDTO(destination_id="da-lat"),
            itinerary_preview=ItineraryApprovalPreviewDTO(days=()),
            expires_at=now + timedelta(minutes=15),
        )
        record = StagedApprovalRecord(
            approval_id=approval_id,
            user_id=OWNER,
            session_id=session_id,
            action_type="create_itinerary",
            status="pending",
            expires_at=now + timedelta(minutes=15),
            request=request,
        )
        store.put(record)

        superseded = store.supersede_pending(OWNER, session_id, ("create_itinerary",))
        self.assertEqual(superseded, [approval_id])
        self.assertEqual(record.status, "superseded")
        self.assertEqual(record.request.status, "superseded")

    async def test_single_trip_auto_selection_persists_across_send_message_turns_until_ttl(
        self,
    ) -> None:
        now = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
        session_id = uuid4()
        trip_id = uuid4()
        session_row = AgentSessionModel(
            agent_session_id=session_id,
            user_id=OWNER,
            kind="assistant_chat",
            status="active",
            created_at=now,
            updated_at=now,
        )
        trip_row = TripStateModel(
            trip_id=trip_id,
            user_id=OWNER,
            destination_id="da-lat",
            title="Da Lat solo",
            start_date=START,
            end_date=START,
            status="draft",
            version=1,
            state_json=_sample_state(trip_id).model_dump(mode="json"),
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=1),
        )
        db = _InMemoryAssistantSession(session_row=session_row, trips=[trip_row])
        selection_store = InMemoryTripSelectionStore(ttl=timedelta(minutes=15))
        seen_contexts: list[AuthenticatedRunContext] = []

        class _GraphStub:
            def __init__(self, runtime: Any, capabilities: Any) -> None:
                self._runtime = runtime
                self._capabilities = capabilities

            async def run(self, _messages: list[Any]) -> AssistantChatResult:
                seen_contexts.append(self._runtime.context)
                if len(seen_contexts) == 1:
                    list_tool = self._capabilities.tool_registry.require(
                        "list_user_trips", self._runtime.context
                    )
                    await self._capabilities.tool_registry.invoke_bound(
                        list_tool,
                        {},
                        context=self._runtime.context,
                        trace=self._runtime.trace,
                        node="chatbot_tool",
                        destinations=DestinationRegistry(),
                    )
                return AssistantChatResult(answer="Đã kiểm tra chuyến đi.")

        service = AssistantChatService(
            db,  # type: ignore[arg-type]
            trip_selection_store=selection_store,
            memory_proposals=SimpleNamespace(suggest_for_input=AsyncMock(return_value=None)),  # type: ignore[arg-type]
        )
        user = AuthenticatedUser(user_id=OWNER, role="user", jti="jti-single-trip")
        clock = [now]

        class _ClockDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return clock[0]

        with (
            patch(f"{MODULE}.datetime", _ClockDateTime),
            patch("src.modules.assistant_chat.assistant_chat_service.create_agent_runtime") as rt,
            patch(f"{MODULE}.AssistantChatGraph", _GraphStub),
            patch(f"{MODULE}.agent_model_config") as cfg,
            patch.object(service, "_history", AsyncMock(return_value=[])),
            patch.object(service, "_write_trace", AsyncMock()),
        ):
            cfg.return_value = SimpleNamespace(context_window_tokens=None, max_output_tokens=100)
            rt.side_effect = lambda **kwargs: SimpleNamespace(
                context=kwargs["context"],
                trace=TraceRecorder(kwargs["context"], kwargs["trace_sink"]),
                model=MagicMock(),
            )

            await service.send_message(
                session_id, SendAssistantChatMessageRequest(content="Xem chuyến đi"), user
            )
            clock[0] = now + timedelta(minutes=5)
            await service.send_message(
                session_id, SendAssistantChatMessageRequest(content="Chi tiết hơn"), user
            )
            clock[0] = now + timedelta(minutes=16)
            await service.send_message(
                session_id, SendAssistantChatMessageRequest(content="Sau TTL"), user
            )

        self.assertIsNone(seen_contexts[0].trip_id)
        self.assertEqual(seen_contexts[1].trip_id, trip_id)
        self.assertEqual(seen_contexts[1].destination_id, "da-lat")
        self.assertIsNone(seen_contexts[2].trip_id)


class PreviewSkillRunnerTraceTests(unittest.IsolatedAsyncioTestCase):
    async def test_preview_mode_create_and_adjust_record_skill_call_traces(self) -> None:
        destinations = DestinationRegistry()
        trip_id = uuid4()
        context = AuthenticatedRunContext(
            user_id=OWNER,
            trip_id=trip_id,
            destination_id="da-lat",
            actor="chatbot",
        )
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        trace = TraceRecorder(context, sink)
        skills = SkillRunner(context, SkillRegistry(), trace)
        draft_response = _sample_itinerary(trip_id, version=1)
        draft_state = _sample_state(trip_id)
        create_preview = StagedPlanPreview(
            user_id=OWNER,
            trip_id=trip_id,
            destination_id="da-lat",
            response=draft_response,
            state=draft_state,
            expected_version=1,
            is_new=True,
        )
        adjust_response = _sample_itinerary(trip_id, version=2)
        adjust_preview = StagedPlanPreview(
            user_id=OWNER,
            trip_id=trip_id,
            destination_id="da-lat",
            response=adjust_response,
            state=draft_state,
            expected_version=1,
            is_new=False,
            previous_state=draft_state,
        )

        async def stager(_args: object, _preview: StagedPlanPreview) -> ApprovalStageOutcome:
            return ApprovalStageOutcome(
                approval_id=uuid4(), expires_at=datetime.now(UTC) + timedelta(minutes=15)
            )

        create_tool = CreateItineraryTool(
            destinations,
            runner=AsyncMock(return_value=create_preview),
            skills=skills,
            preview_stager=stager,
        )
        create_out = await create_tool.execute(
            context,
            CreateItineraryToolInput(
                start_date=START,
                end_date=START,
                adults=2,
                children=0,
                budget_total_vnd=5_000_000,
                lodging_mode="none",
            ),
        )
        self.assertEqual(create_out.status, "preview_ready")

        adjust_tool = AdjustItineraryTool(
            destinations,
            runner=AsyncMock(return_value=adjust_preview),
            skills=skills,
            version_resolver=AsyncMock(return_value=1),
            preview_stager=stager,
        )
        adjust_out = await adjust_tool.execute(
            context,
            AdjustItineraryToolInput(budget_total_vnd=8_000_000),
        )
        self.assertEqual(adjust_out.status, "preview_ready")

        skill_events = [event for event in events if event.event_type == "skill_call"]
        self.assertEqual(
            [event.payload.skill_name for event in skill_events],
            ["itinerary-planning", "itinerary-adjustment"],
        )
        self.assertTrue(all(event.payload.status == "success" for event in skill_events))

    async def test_preview_mode_enforces_skill_registry_guardrail_on_disallowed_skill(self) -> None:
        destinations = DestinationRegistry()
        context = AuthenticatedRunContext(
            user_id=OWNER,
            trip_id=None,
            destination_id="da-lat",
            actor="chatbot",
        )
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        registry = MagicMock(spec=SkillRegistry)
        registry.load.side_effect = ToolError("permission_denied", "skill_registry")
        skills = SkillRunner(context, registry, TraceRecorder(context, sink))

        async def stager(_args: object, _preview: StagedPlanPreview) -> ApprovalStageOutcome:
            return ApprovalStageOutcome(
                approval_id=uuid4(), expires_at=datetime.now(UTC) + timedelta(minutes=15)
            )

        create_tool = CreateItineraryTool(
            destinations,
            runner=AsyncMock(),
            skills=skills,
            preview_stager=stager,
        )
        with self.assertRaises(ToolError) as exc:
            await create_tool.execute(
                context,
                CreateItineraryToolInput(
                    start_date=START,
                    end_date=START,
                    adults=2,
                    children=0,
                    budget_total_vnd=5_000_000,
                    lodging_mode="none",
                ),
            )
        self.assertEqual(exc.exception.code, "permission_denied")
        guardrails = [event for event in events if event.event_type == "guardrail"]
        self.assertEqual(len(guardrails), 1)
        self.assertEqual(guardrails[0].payload.rule, "skill_allowlist")


class ConfirmedBookingProtectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_prepare_replan_context_blocks_excluding_confirmed_booking_slot(self) -> None:
        trip_id = uuid4()
        state = _sample_state(
            trip_id,
            bookings=[
                {
                    "status": "confirmed",
                    "slot_id": "day-1-slot-1",
                    "poi_id": "da-lat:poi:001",
                }
            ],
        )
        service = TripPlanningService(AsyncMock(spec=AsyncSession))
        with self.assertRaises(HTTPException) as exc:
            await service._prepare_replan_context(
                "da-lat",
                state,
                ReplanItineraryRequest(
                    expected_version=1,
                    must_exclude_poi_ids=("da-lat:poi:001",),
                ),
            )
        self.assertEqual(exc.exception.status_code, 409)
        self.assertEqual(exc.exception.detail, "Cannot exclude a confirmed booking slot POI")

    async def test_prepare_replan_context_blocks_dropping_confirmed_stay_booking(self) -> None:
        trip_id = uuid4()
        state = _sample_state(
            trip_id,
            include_lodging=True,
            bookings=[{"status": "confirmed"}],
        )
        service = TripPlanningService(AsyncMock(spec=AsyncSession))
        with self.assertRaises(HTTPException) as exc:
            await service._prepare_replan_context(
                "da-lat",
                state,
                ReplanItineraryRequest(
                    expected_version=1,
                    lodging_mode="none",
                ),
            )
        self.assertEqual(exc.exception.status_code, 409)
        self.assertIn("confirmed bookings", str(exc.exception.detail))

    async def test_adjust_itinerary_tool_maps_confirmed_booking_409_to_conflict_issue(self) -> None:
        trip_id = uuid4()
        state = _sample_state(
            trip_id,
            bookings=[{"status": "confirmed", "slot_id": "day-1-slot-1"}],
        )
        now = datetime.now(UTC)
        trip_row = TripStateModel(
            trip_id=trip_id,
            user_id=OWNER,
            destination_id="da-lat",
            title="Booked Da Lat trip",
            start_date=START,
            end_date=START,
            status="draft",
            version=1,
            state_json=state.model_dump(mode="json"),
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=1),
        )
        session_row = AgentSessionModel(
            agent_session_id=uuid4(),
            user_id=OWNER,
            kind="assistant_chat",
            status="active",
            created_at=now,
            updated_at=now,
        )
        db = _InMemoryAssistantSession(session_row=session_row, trips=[trip_row])
        context = AuthenticatedRunContext(
            user_id=OWNER, trip_id=trip_id, destination_id="da-lat", actor="chatbot"
        )
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        async def stager(_args: object, _preview: StagedPlanPreview) -> ApprovalStageOutcome:
            return ApprovalStageOutcome(approval_id=uuid4(), expires_at=now + timedelta(minutes=15))

        tool = AdjustItineraryTool(
            DestinationRegistry(),
            session=db,  # type: ignore[arg-type]
            skills=SkillRunner(context, SkillRegistry(), TraceRecorder(context, sink)),
            preview_stager=stager,
        )
        with patch("src.modules.trip.trip_planning_service.create_agent_runtime") as rt:
            rt.return_value = MagicMock()
            output = await tool.execute(
                context,
                AdjustItineraryToolInput(must_exclude_poi_ids=("da-lat:poi:001",)),
            )

        self.assertEqual(output.status, "conflict")
        self.assertIn("confirmed_booking_conflict", output.issues)


class ReloadHydrationAndServiceNitsTests(unittest.IsolatedAsyncioTestCase):
    async def test_reload_hydration_persists_confirm_cancel_conflict_supersede_and_select_trip(
        self,
    ) -> None:
        now = datetime.now(UTC)
        session_id = uuid4()
        trip_create_id = uuid4()
        trip_sel_1 = uuid4()
        trip_sel_2 = uuid4()
        session_row = AgentSessionModel(
            agent_session_id=session_id,
            user_id=OWNER,
            kind="assistant_chat",
            status="active",
            created_at=now,
            updated_at=now,
        )
        trip_1_row = TripStateModel(
            trip_id=trip_sel_1,
            user_id=OWNER,
            destination_id="da-lat",
            title="Trip 1",
            start_date=START,
            end_date=START,
            status="draft",
            version=1,
            state_json=_sample_state(trip_sel_1).model_dump(mode="json"),
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=1),
        )
        db = _InMemoryAssistantSession(session_row=session_row, trips=[trip_1_row])
        approval_store = InMemoryApprovalStageStore()
        selection_store = InMemoryTripSelectionStore()
        user = AuthenticatedUser(user_id=OWNER, role="user", jti="jti-reload")

        # 1. Seed initial assistant message with create_itinerary, memory_save, and trip_selection
        superseded_approval_id = uuid4()
        confirmed_approval_id = uuid4()
        cancelled_approval_id = uuid4()
        conflict_approval_id = uuid4()
        selection_id = uuid4()
        secret_statement = "Tôi bị dị ứng đậu phộng nặng."

        create_preview = StagedPlanPreview(
            user_id=OWNER,
            trip_id=trip_create_id,
            destination_id="da-lat",
            response=_sample_itinerary(trip_create_id),
            state=_sample_state(trip_create_id),
            expected_version=1,
            is_new=True,
            title="Staged Da Lat",
            start_date=START,
            end_date=START,
        )
        create_req = ApprovalRequestDTO(
            approval_id=confirmed_approval_id,
            action_type="create_itinerary",
            status="pending",
            title="Xác nhận lịch trình",
            summary="Chờ xác nhận.",
            references=ApprovalReferenceDTO(destination_id="da-lat"),
            itinerary_preview=ItineraryApprovalPreviewDTO(days=()),
            expires_at=now + timedelta(minutes=15),
        )
        old_req = create_req.model_copy(update={"approval_id": superseded_approval_id})
        conflict_req = create_req.model_copy(update={"approval_id": conflict_approval_id})
        mem_proposal_id = uuid4()
        mem_req = ApprovalRequestDTO(
            approval_id=cancelled_approval_id,
            action_type="memory_save",
            status="pending",
            title="Lưu ghi nhớ",
            summary=secret_statement,
            references=ApprovalReferenceDTO(
                destination_id="da-lat", memory_proposal_id=mem_proposal_id
            ),
            memory_preview={
                "statement": secret_statement,
                "requires_sensitive_consent": True,
            },
            expires_at=now + timedelta(minutes=15),
        )

        approval_store.put(
            StagedApprovalRecord(
                approval_id=superseded_approval_id,
                user_id=OWNER,
                session_id=session_id,
                action_type="create_itinerary",
                status="pending",
                expires_at=now + timedelta(minutes=15),
                request=old_req,
                payload=create_preview,
            )
        )
        approval_store.put(
            StagedApprovalRecord(
                approval_id=confirmed_approval_id,
                user_id=OWNER,
                session_id=session_id,
                action_type="create_itinerary",
                status="pending",
                expires_at=now + timedelta(minutes=15),
                request=create_req,
                payload=create_preview,
            )
        )
        approval_store.put(
            StagedApprovalRecord(
                approval_id=cancelled_approval_id,
                user_id=OWNER,
                session_id=session_id,
                action_type="memory_save",
                status="pending",
                expires_at=now + timedelta(minutes=15),
                request=mem_req,
                payload=mem_proposal_id,
            )
        )
        approval_store.put(
            StagedApprovalRecord(
                approval_id=conflict_approval_id,
                user_id=OWNER,
                session_id=session_id,
                action_type="create_itinerary",
                status="pending",
                expires_at=now + timedelta(minutes=15),
                request=conflict_req,
                payload=create_preview,
            )
        )
        sel_record = selection_store.put(
            selection_id,
            OWNER,
            session_id,
            (
                TripSelectionItemDTO(
                    trip_id=trip_sel_1,
                    title="Trip 1",
                    destination_id="da-lat",
                    start_date=START,
                    end_date=START,
                    status="draft",
                ),
                TripSelectionItemDTO(
                    trip_id=trip_sel_2,
                    title="Trip 2",
                    destination_id="nha-trang",
                    start_date=START,
                    end_date=START,
                    status="draft",
                ),
            ),
            now=now,
        )

        from src.modules.assistant_chat.assistant_chat_service import _persisted_approval

        msg_1 = MessageModel(
            message_id=uuid4(),
            agent_session_id=session_id,
            user_id=OWNER,
            role="assistant",
            content="Đây là các đề xuất.",
            citations_json=[],
            metadata_json={
                "approval_requests": [
                    old_req.model_dump(mode="json"),
                    create_req.model_dump(mode="json"),
                    _persisted_approval(mem_req).model_dump(mode="json"),
                    conflict_req.model_dump(mode="json"),
                ],
                "trip_selection": sel_record.dto().model_dump(mode="json"),
            },
            run_id=str(uuid4()),
            created_at=now,
        )
        db.add(msg_1)

        memory_service = SimpleNamespace(
            suggest_for_input=AsyncMock(return_value=None),
            decline=MagicMock(),
        )
        service = AssistantChatService(
            db,  # type: ignore[arg-type]
            approval_stage_store=approval_store,
            trip_selection_store=selection_store,
            memory_proposals=memory_service,  # type: ignore[arg-type]
        )

        # Simulate confirm (approved + created_plans), confirm 409 (conflict), cancel, select_trip, and supersede
        committed_row = TripStateModel(
            trip_id=trip_create_id,
            user_id=OWNER,
            destination_id="da-lat",
            title="Staged Da Lat",
            start_date=START,
            end_date=START,
            status="draft",
            version=1,
            state_json=_sample_state(trip_create_id).model_dump(mode="json"),
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=1),
        )

        async def fake_commit_create(
            _subject: str, preview: StagedPlanPreview
        ) -> ItineraryResponse:
            db.trips[preview.trip_id] = committed_row
            return preview.response

        with patch("src.modules.assistant_chat.assistant_chat_service.TripPlanningService") as tps:
            tps.return_value.commit_staged_create = AsyncMock(side_effect=fake_commit_create)
            decision = await service.confirm_approval(
                session_id,
                confirmed_approval_id,
                ConfirmAssistantApprovalRequest(idempotency_key="confirm-0001"),
                user,
            )
            self.assertEqual(decision.approval.status, "approved")

            tps.return_value.commit_staged_create = AsyncMock(
                side_effect=HTTPException(409, "Trip version conflict")
            )
            with self.assertRaises(HTTPException) as conflict_err:
                await service.confirm_approval(
                    session_id,
                    conflict_approval_id,
                    ConfirmAssistantApprovalRequest(idempotency_key="confirm-0002"),
                    user,
                )
            self.assertEqual(conflict_err.exception.status_code, 409)

        cancel_res = await service.cancel_approval(
            session_id, cancelled_approval_id, CancelAssistantApprovalRequest(), user
        )
        self.assertEqual(cancel_res.approval.status, "cancelled")

        select_res = await service.select_trip(
            session_id, selection_id, SelectAssistantTripRequest(trip_id=trip_sel_1), user
        )
        self.assertEqual(select_res.status, "selected")
        self.assertEqual(select_res.selected_trip_id, trip_sel_1)

        # Simulate supersede_pending synced during a later send_message
        superseded_ids = approval_store.supersede_pending(OWNER, session_id, ("create_itinerary",))
        async with db.begin():
            await service._sync_message_card_metadata(
                session_id,
                OWNER,
                approval_updates={str(aid): "superseded" for aid in superseded_ids},
            )

        # Verify lock pruning NIT
        self.assertEqual(_SESSION_LOCKS, {})

        # Hydrate via ConversationService._to_message_response (same path as GET /messages)
        hydrated = ConversationService._to_message_response(msg_1)
        by_id = {item.approval_id: item for item in hydrated.approval_requests}
        self.assertEqual(by_id[confirmed_approval_id].status, "approved")
        self.assertEqual(by_id[conflict_approval_id].status, "conflict")
        self.assertEqual(by_id[cancelled_approval_id].status, "cancelled")
        self.assertEqual(by_id[superseded_approval_id].status, "superseded")
        # Sensitive statement stayed redacted on reload
        self.assertNotIn(secret_statement, str(msg_1.metadata_json))
        self.assertEqual(
            by_id[cancelled_approval_id].memory_preview.statement,  # type: ignore[union-attr]
            "Nội dung ghi nhớ đang chờ xác nhận.",
        )
        # Committed created_plans hydrated
        self.assertEqual([card.trip_id for card in hydrated.created_plans], [trip_create_id])
        self.assertEqual(
            msg_1.metadata_json.get("created_plan_versions"),
            [{"trip_id": str(trip_create_id), "version": 1}],
        )
        # Trip selection hydrated
        self.assertIsNotNone(hydrated.trip_selection)
        assert hydrated.trip_selection is not None
        self.assertEqual(hydrated.trip_selection.status, "selected")
        self.assertEqual(hydrated.trip_selection.selected_trip_id, trip_sel_1)

    async def test_memory_approvals_logs_exception_without_private_text(self) -> None:
        session_id = uuid4()
        secret_text = "Tôi bị dị ứng thuốc kháng sinh penicillin."
        memory_proposals = SimpleNamespace(
            suggest_for_input=AsyncMock(side_effect=RuntimeError(f"boom: {secret_text}"))
        )
        service = AssistantChatService(
            AsyncMock(spec=AsyncSession),
            memory_proposals=memory_proposals,  # type: ignore[arg-type]
        )
        user = AuthenticatedUser(user_id=OWNER, role="user", jti="jti-log")

        with self.assertLogs(MODULE, level="WARNING") as captured:
            async with AsyncExitStack() as unpublished:
                approvals = await service._memory_approvals(
                    user, secret_text, session_id, None, unpublished
                )

        self.assertEqual(approvals, [])
        joined = "\n".join(captured.output)
        self.assertIn("RuntimeError", joined)
        self.assertIn(str(session_id), joined)
        self.assertNotIn("penicillin", joined)
        self.assertNotIn(secret_text, joined)


if __name__ == "__main__":
    unittest.main()
