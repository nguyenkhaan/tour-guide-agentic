import asyncio
import json
import logging
import os
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
from fastapi import HTTPException
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.messages.utils import count_tokens_approximately
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.model.token_counter import ESTIMATED_CHARS_PER_TOKEN
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.context_budget import EFFECTIVE_PROMPT_BUDGET_CAP, PROMPT_BUDGET_PERCENT
from src.agentic.runtime.dependencies import (
    AgentRuntime,
    agent_model_config,
    create_agent_runtime,
)
from src.agentic.tools.chatbot_bundle import ChatbotCapabilities, build_chatbot_capabilities
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.list_user_trips.contract import UserTripSummary
from src.agentic.tools.retrieve_knowledge.tool import (
    COLLECTION_NAME,
    COLLECTION_VERSION,
    RetrieveKnowledgeTool,
)
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ApprovalStageOutcome, ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.trace.database_sink import DatabaseTraceSink, write_trace_events
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.assistant_chat.contract import (
    ASSISTANT_CHAT_SYSTEM_PROMPT,
    MAX_HISTORY_MESSAGES,
    AssistantChatResult,
    build_assistant_chat_system_prompt,
)
from src.agentic.workflows.assistant_chat.graph import AssistantChatGraph
from src.core.qdrant import get_qdrant_client
from src.core.setting import get_settings
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.modules.assistant_chat.approval_dto import (
    ApprovalReferenceDTO,
    ApprovalRequestDTO,
    AssistantApprovalDecisionResponse,
    MemoryApprovalPreviewDTO,
    TripSelectionDTO,
    TripSelectionItemDTO,
)
from src.modules.assistant_chat.approval_preview import (
    adjustment_approval_preview,
    itinerary_approval_preview,
)
from src.modules.assistant_chat.approval_stage_store import (
    ASSISTANT_APPROVALS,
    ASSISTANT_TRIP_SELECTIONS,
    ApprovalStageStore,
    StagedApprovalRecord,
    TripSelectionStore,
)
from src.modules.assistant_chat.assistant_chat_dto import (
    AssistantChatTurnResponse,
    CancelAssistantApprovalRequest,
    ConfirmAssistantApprovalRequest,
    CreateAssistantChatSessionRequest,
    SelectAssistantTripRequest,
    SendAssistantChatMessageRequest,
)
from src.modules.conversation.agent_session_dto import AgentSessionResponse
from src.modules.conversation.conversation_service import ConversationService, redact_sensitive_text
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import (
    MemoryProposalConflict,
    MemoryProposalService,
    prepare_memory_input,
)
from src.modules.narration.narration_dto import PlanBoardCardDTO, plan_board_preview
from src.modules.trip.trip_planning_service import TripPlanningService
from src.modules.trip.trip_service import TripService
from src.services.destination_registry import DestinationRegistry
from src.services.rag_embedding import GeminiEmbedder
from src.shared.itinerary_dto import ItineraryDTO
from src.shared.memory_dto import ConfirmMemoryProposalRequest
from src.shared.planning_preview import StagedPlanPreview
from src.shared.trip_state_dto import TripState

CapabilitiesFactory = Callable[[AgentRuntime, RetrieveKnowledgeTool | None], ChatbotCapabilities]
KnowledgeFactory = Callable[[], AbstractAsyncContextManager[RetrieveKnowledgeTool | None]]
logger = logging.getLogger(__name__)
_SESSION_LOCKS: dict[UUID, tuple[asyncio.Lock, int]] = {}
_ITINERARY_ACTIONS = ("create_itinerary", "adjust_itinerary")


@dataclass(slots=True)
class _TurnStages:
    approvals: list[StagedApprovalRecord] = field(default_factory=list)
    selection: TripSelectionDTO | UUID | None = None


@asynccontextmanager
async def _session_lock(session_id: UUID) -> AsyncIterator[None]:
    lock, refs = _SESSION_LOCKS.get(session_id, (asyncio.Lock(), 0))
    _SESSION_LOCKS[session_id] = (lock, refs + 1)
    try:
        async with lock:
            yield
    finally:
        current = _SESSION_LOCKS.get(session_id)
        if current is not None:
            cur_lock, cur_refs = current
            if cur_refs <= 1:
                _SESSION_LOCKS.pop(session_id, None)
            else:
                _SESSION_LOCKS[session_id] = (cur_lock, cur_refs - 1)


def _authenticated(user: AuthenticatedUser) -> AuthenticatedUser:
    if isinstance(user, AuthenticatedUser):
        return user
    return AuthenticatedUser(user_id=str(user), role="user", jti="synthetic-chat-session")


def _persisted_approval(request: ApprovalRequestDTO) -> ApprovalRequestDTO:
    """Persist only non-secret card state; pending memory statements stay in RAM."""
    if request.action_type != "memory_save" or request.memory_preview is None:
        return request
    return request.model_copy(
        update={
            "summary": "Một thông tin ghi nhớ đang chờ bạn xác nhận; nội dung chỉ lưu sau khi đồng ý.",
            "memory_preview": MemoryApprovalPreviewDTO(
                statement="Nội dung ghi nhớ đang chờ xác nhận.",
                requires_sensitive_consent=request.memory_preview.requires_sensitive_consent,
            ),
        }
    )


def _with_turn_context(
    response: AssistantChatTurnResponse,
    *,
    approvals: tuple[ApprovalRequestDTO, ...],
    selection: TripSelectionDTO | None,
) -> AssistantChatTurnResponse:
    assistant = response.assistant_message.model_copy(
        update={
            "approval_requests": approvals,
            "trip_selection": selection,
        }
    )
    return response.model_copy(update={"assistant_message": assistant})


def _prompt(
    history: list[BaseMessage],
    content: str,
    *,
    system_prompt: str = ASSISTANT_CHAT_SYSTEM_PROMPT,
) -> list[BaseMessage]:
    config = agent_model_config()
    window = config.context_window_tokens
    budget = EFFECTIVE_PROMPT_BUDGET_CAP
    if window is not None:
        budget = min(
            EFFECTIVE_PROMPT_BUDGET_CAP,
            window * PROMPT_BUDGET_PERCENT // 100,
            window - config.max_output_tokens,
        )
    conversation = list(history)
    injected = None
    if conversation and isinstance(conversation[0], SystemMessage):
        injected = str(conversation.pop(0).content)
    system_content = system_prompt if injected is None else f"{system_prompt}\n\n{injected}"
    system = SystemMessage(content=system_content)
    current = HumanMessage(content=content)
    while True:
        messages = [system, *conversation, current]
        if (
            count_tokens_approximately(messages, chars_per_token=ESTIMATED_CHARS_PER_TOKEN)
            <= budget
        ):
            return messages
        if not conversation:
            raise ToolError("invalid_data", "model")
        conversation = conversation[1:]


class AssistantChatService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        destinations: DestinationRegistry | None = None,
        capabilities_factory: CapabilitiesFactory | None = None,
        knowledge_factory: KnowledgeFactory | None = None,
        approval_stage_store: ApprovalStageStore | None = None,
        trip_selection_store: TripSelectionStore | None = None,
        memory_proposals: MemoryProposalService | None = None,
    ) -> None:
        self._db = db
        self._destinations = destinations or DestinationRegistry()
        self._capabilities_factory = capabilities_factory
        self._knowledge_factory = knowledge_factory
        self._approval_stage_store = approval_stage_store or ASSISTANT_APPROVALS
        self._trip_selection_store = trip_selection_store or ASSISTANT_TRIP_SELECTIONS
        self._memory_proposals = memory_proposals or MemoryProposalService(
            MemoryService(db, destinations=self._destinations)
        )

    async def create_session(
        self, body: CreateAssistantChatSessionRequest, subject: str
    ) -> AgentSessionResponse:
        now = datetime.now(UTC)
        row = AgentSessionModel(
            agent_session_id=uuid4(),
            user_id=subject,
            kind="assistant_chat",
            title=redact_sensitive_text(body.title)[:255] if body.title is not None else None,
            status="active",
            created_at=now,
            updated_at=now,
        )
        self._db.add(row)
        await self._db.flush()
        response = ConversationService._to_session_response(row)
        await self._db.commit()
        return response

    @asynccontextmanager
    async def _environment_knowledge(self) -> AsyncIterator[RetrieveKnowledgeTool | None]:
        key = os.getenv("GEMINI_API_KEY", "").strip()
        settings = get_settings()
        if not key or not settings.qdrant_url or not settings.qdrant_api_key:
            yield None
            return
        try:
            client = await asyncio.to_thread(get_qdrant_client, settings)
        except ValueError:
            yield None
            return
        try:
            with httpx.Client(timeout=10) as http:
                yield RetrieveKnowledgeTool(
                    self._destinations,
                    GeminiEmbedder(http, key).embed_query,
                    client,
                    collection_name=settings.qdrant_collection_name or COLLECTION_NAME,
                    collection_version=settings.qdrant_collection_version or COLLECTION_VERSION,
                    retrieval_mode=settings.rag_retrieval_mode,
                )
        finally:
            client.close()

    @asynccontextmanager
    async def _knowledge(self) -> AsyncIterator[RetrieveKnowledgeTool | None]:
        if self._knowledge_factory is not None:
            async with self._knowledge_factory() as knowledge:
                yield knowledge
            return
        async with self._environment_knowledge() as knowledge:
            yield knowledge

    def _capabilities(
        self,
        runtime: AgentRuntime,
        knowledge: RetrieveKnowledgeTool | None,
        *,
        session_id: UUID,
        user: AuthenticatedUser,
        stages: _TurnStages,
    ) -> ChatbotCapabilities:
        if self._capabilities_factory is not None:
            return self._capabilities_factory(runtime, knowledge)
        http = ProviderHttpClient()

        async def publish_selection(owner: str, items: tuple[UserTripSummary, ...]) -> None:
            if owner != user.user_id or not items:
                return
            if len(items) == 1:
                stages.selection = items[0].trip_id
                return
            stages.selection = TripSelectionDTO(
                selection_id=uuid4(),
                status="active",
                items=tuple(
                    TripSelectionItemDTO(
                        trip_id=item.trip_id,
                        title=item.title,
                        destination_id=item.destination_id,
                        start_date=item.start_date,
                        end_date=item.end_date,
                        status=item.status,
                    )
                    for item in items
                ),
            )

        async def stage_create(
            _arguments: object, preview: StagedPlanPreview
        ) -> ApprovalStageOutcome:
            return await self._stage_plan(
                user=user,
                session_id=session_id,
                preview=preview,
                action_type="create_itinerary",
                approvals=stages.approvals,
            )

        async def stage_adjust(
            _arguments: object, preview: StagedPlanPreview
        ) -> ApprovalStageOutcome:
            return await self._stage_plan(
                user=user,
                session_id=session_id,
                preview=preview,
                action_type="adjust_itinerary",
                approvals=stages.approvals,
            )

        return build_chatbot_capabilities(
            runtime,
            destinations=self._destinations,
            poi=PoiSearchTool(self._destinations),
            weather=WeatherForecastTool(self._destinations, http),
            travel=TravelTimeTool(self._destinations, http),
            knowledge=knowledge,
            session=self._db,
            trip_selection_publisher=publish_selection,
            create_itinerary_stager=stage_create,
            adjust_itinerary_stager=stage_adjust,
        )

    async def send_message(
        self, session_id: UUID, body: SendAssistantChatMessageRequest, user: AuthenticatedUser
    ) -> AssistantChatTurnResponse:
        authenticated = _authenticated(user)
        subject = authenticated.user_id
        content = redact_sensitive_text(body.content)
        active_trip_id: UUID | None = None
        active_destination: str | None = None
        try:
            await self._active_session(session_id, subject)
            replay = await self._replay(session_id, subject, body.client_turn_id, content)
            if replay is not None:
                return replay
            history = await self._history(session_id, subject)
            active_trip_id = self._trip_selection_store.active_trip(
                subject, session_id, datetime.now(UTC)
            )
            if active_trip_id is not None:
                try:
                    trip = await TripService(self._db).get_trip(subject, active_trip_id)
                    active_destination = trip.destination_id
                except HTTPException:
                    active_trip_id = None
        finally:
            await self._db.rollback()

        context = AuthenticatedRunContext(
            user_id=subject,
            agent_session_id=session_id,
            trip_id=active_trip_id,
            destination_id=active_destination,
            actor="chatbot",
            feature="chatbot",
        )
        events: list[TraceEvent] = []
        stages = _TurnStages()

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        result: AssistantChatResult | str
        try:
            runtime = create_agent_runtime(context=context, session=self._db, trace_sink=buffer)
            async with self._knowledge() as knowledge:
                capabilities = self._capabilities(
                    runtime,
                    knowledge,
                    session_id=session_id,
                    user=authenticated,
                    stages=stages,
                )
                system_prompt = build_assistant_chat_system_prompt(
                    capabilities.skill_prompt_catalog, self._destinations
                )
                result = await AssistantChatGraph(runtime, capabilities).run(
                    _prompt(history, content, system_prompt=system_prompt)
                )
        except (ToolError, ValueError):
            await self._db.rollback()
            await self._write_trace(subject, events)
            await self._db.commit()
            raise HTTPException(503, "Assistant chat is temporarily unavailable") from None

        if isinstance(result, str):
            answer = redact_sensitive_text(result)
            citations: list[dict[str, object]] = []
            cards: tuple[tuple[PlanBoardCardDTO, int], ...] = ()
        else:
            answer = redact_sensitive_text(result.answer)
            citations = [citation.model_dump(mode="json") for citation in result.citations]
            if result.created_trip_ids:
                await self._db.commit()
            else:
                await self._db.rollback()
            cards = await self._created_plan_cards(subject, result.created_trip_ids)
            await self._db.rollback()

        async with _session_lock(session_id), AsyncExitStack() as unpublished:
            if self._capabilities_factory is None:
                stages.approvals.extend(
                    await self._memory_approvals(
                        authenticated, content, session_id, active_trip_id, unpublished
                    )
                )

            approvals = tuple(record.request for record in stages.approvals)
            selection = stages.selection if isinstance(stages.selection, TripSelectionDTO) else None
            metadata_json: dict[str, object] = {}
            if cards:
                metadata_json["created_plans"] = [card.model_dump(mode="json") for card, _ in cards]
                metadata_json["created_plan_versions"] = [
                    {"trip_id": str(card.trip_id), "version": version} for card, version in cards
                ]
            if approvals:
                metadata_json["approval_requests"] = [
                    _persisted_approval(request).model_dump(mode="json") for request in approvals
                ]
            if selection is not None:
                metadata_json["trip_selection"] = selection.model_dump(mode="json")

            async with self._db.begin():
                session = await self._active_session(session_id, subject, lock=True)
                replay = await self._replay(session_id, subject, body.client_turn_id, content)
                if replay is not None:
                    return replay

                issued = datetime.now(UTC)
                superseded_approvals = (
                    self._approval_stage_store.pending_ids(
                        subject, session_id, _ITINERARY_ACTIONS, issued
                    )
                    if any(record.action_type in _ITINERARY_ACTIONS for record in stages.approvals)
                    else ()
                )
                superseded_selections = (
                    self._trip_selection_store.active_selection_ids(subject, session_id, issued)
                    if stages.selection is not None
                    else ()
                )
                if superseded_approvals:
                    metadata_json["superseded_approval_ids"] = [
                        str(approval_id) for approval_id in superseded_approvals
                    ]
                if superseded_selections:
                    metadata_json["superseded_selection_ids"] = [
                        str(selection_id) for selection_id in superseded_selections
                    ]
                await self._sync_message_card_metadata(
                    session_id,
                    subject,
                    approval_updates=(
                        {str(approval_id): "superseded" for approval_id in superseded_approvals}
                        if superseded_approvals
                        else None
                    ),
                    superseded_selection_ids=frozenset(map(str, superseded_selections)),
                )

                now = max(issued, session.updated_at + timedelta(microseconds=1))
                user_message = MessageModel(
                    message_id=uuid4(),
                    agent_session_id=session_id,
                    user_id=subject,
                    role="user",
                    content=content,
                    citations_json=[],
                    metadata_json={"client_turn_id": body.client_turn_id}
                    if body.client_turn_id
                    else {},
                    run_id=str(context.run_id),
                    created_at=now,
                )
                assistant_message = MessageModel(
                    message_id=uuid4(),
                    agent_session_id=session_id,
                    user_id=subject,
                    role="assistant",
                    content=answer,
                    citations_json=citations,
                    metadata_json=metadata_json,
                    run_id=str(context.run_id),
                    created_at=now + timedelta(microseconds=1),
                )
                self._db.add_all([user_message, assistant_message])
                session.updated_at = assistant_message.created_at
                await self._write_trace(subject, events)
                response = self._turn_response(context.run_id, user_message, assistant_message)

            unpublished.pop_all()
            for approval_id in superseded_approvals:
                record = self._approval_stage_store.find(approval_id, subject, session_id, issued)
                if record is not None:
                    self._mark_approval(record, "superseded")
            for record in stages.approvals:
                self._approval_stage_store.put(record)
            if isinstance(stages.selection, UUID):
                self._trip_selection_store.bind_active(
                    subject, session_id, stages.selection, issued
                )
            elif selection is not None:
                self._trip_selection_store.put(
                    selection.selection_id, subject, session_id, selection.items, now=issued
                )
        return _with_turn_context(response, approvals=approvals, selection=selection)

    async def _stage_plan(
        self,
        *,
        user: AuthenticatedUser,
        session_id: UUID,
        preview: StagedPlanPreview,
        action_type: str,
        approvals: list[StagedApprovalRecord],
    ) -> ApprovalStageOutcome:
        now = datetime.now(UTC)
        for record in approvals:
            if record.action_type in _ITINERARY_ACTIONS and record.status == "pending":
                record.status = "superseded"
                record.request = record.request.model_copy(update={"status": "superseded"})
        approval_id = uuid4()
        expires_at = now + timedelta(minutes=15)
        destination_name = preview.destination_id
        try:
            destination_name = self._destinations.get(preview.destination_id).name_vi
        except ValueError:
            pass
        if action_type == "create_itinerary":
            request = ApprovalRequestDTO(
                approval_id=approval_id,
                action_type="create_itinerary",
                status="pending",
                title=f"Xác nhận lịch trình {destination_name}",
                summary="Bản nháp đã được lập và kiểm tra, sẵn sàng để lưu sau khi bạn xác nhận.",
                references=ApprovalReferenceDTO(destination_id=preview.destination_id),
                itinerary_preview=itinerary_approval_preview(preview.response),
                expires_at=expires_at,
            )
        else:
            request = ApprovalRequestDTO(
                approval_id=approval_id,
                action_type="adjust_itinerary",
                status="pending",
                title="Xác nhận điều chỉnh lịch trình",
                summary="Các thay đổi đã được tính toán trên máy chủ và chờ bạn xác nhận.",
                references=ApprovalReferenceDTO(
                    destination_id=preview.destination_id,
                    trip_id=preview.trip_id,
                    expected_version=preview.expected_version,
                ),
                adjustment_preview=adjustment_approval_preview(
                    preview.response, preview.previous_state
                ),
                expires_at=expires_at,
            )
        approvals.append(
            StagedApprovalRecord(
                approval_id=approval_id,
                user_id=user.user_id,
                session_id=session_id,
                action_type=action_type,
                status="pending",
                expires_at=expires_at,
                request=request,
                payload=preview,
            )
        )
        return ApprovalStageOutcome(approval_id=approval_id, expires_at=expires_at)

    async def _memory_approvals(
        self,
        user: AuthenticatedUser,
        content: str,
        session_id: UUID,
        trip_id: UUID | None,
        unpublished: AsyncExitStack,
    ) -> list[StagedApprovalRecord]:
        prepared = prepare_memory_input(content)
        try:
            result = await self._memory_proposals.suggest_for_input(user, prepared, trip_id=trip_id)
        except Exception as exc:
            logger.warning(
                "Memory approval suggestion failed (%s) for session=%s",
                type(exc).__name__,
                session_id,
            )
            return []
        if result is None or result.status != "proposed":
            return []
        unpublished.callback(
            self._memory_proposals.discard_unpublished,
            user.user_id,
            user.jti,
            tuple(proposal.proposal_id for proposal in result.proposals),
        )
        approvals: list[StagedApprovalRecord] = []
        now = datetime.now(UTC)
        for proposal in result.proposals:
            approval_id = uuid4()
            expires_at = min(now + timedelta(minutes=15), proposal.confirmation_expires_at)
            request = ApprovalRequestDTO(
                approval_id=approval_id,
                action_type="memory_save",
                status="pending",
                title="Lưu thông tin cho chuyến đi",
                summary="Một thông tin bạn vừa nêu có thể được ghi nhớ sau khi bạn xác nhận.",
                references=ApprovalReferenceDTO(
                    destination_id=proposal.destination_id,
                    trip_id=proposal.trip_id,
                    memory_proposal_id=proposal.proposal_id,
                ),
                memory_preview=MemoryApprovalPreviewDTO(
                    statement=proposal.source,
                    requires_sensitive_consent=proposal.requires_sensitive_consent,
                ),
                expires_at=expires_at,
            )
            approvals.append(
                StagedApprovalRecord(
                    approval_id=approval_id,
                    user_id=user.user_id,
                    session_id=session_id,
                    action_type="memory_save",
                    status="pending",
                    expires_at=expires_at,
                    request=request,
                    payload=proposal.proposal_id,
                )
            )
        return approvals

    async def confirm_approval(
        self,
        session_id: UUID,
        approval_id: UUID,
        body: ConfirmAssistantApprovalRequest,
        user: AuthenticatedUser,
    ) -> AssistantApprovalDecisionResponse:
        authenticated = _authenticated(user)
        subject = authenticated.user_id
        try:
            await self._active_session(session_id, subject)
        finally:
            await self._db.rollback()
        async with _session_lock(session_id):
            record = self._approval_stage_store.find(
                approval_id, subject, session_id, datetime.now(UTC)
            )
            if record is None:
                raise HTTPException(404, "Approval not found")
            cached = record.idempotency_keys.get(body.idempotency_key)
            if isinstance(cached, AssistantApprovalDecisionResponse):
                return cached
            if record.status != "pending":
                raise HTTPException(409, "Approval is no longer pending")
            cards: tuple[tuple[PlanBoardCardDTO, int], ...] = ()
            memory_item = None
            if record.action_type == "memory_save":
                proposal_id = record.payload
                if not isinstance(proposal_id, UUID):
                    raise HTTPException(409, "Approval payload is invalid")

                async def sync_memory_card() -> None:
                    await self._sync_message_card_metadata(
                        session_id,
                        subject,
                        approval_updates={str(approval_id): "approved"},
                        target_approval_id=approval_id,
                    )

                try:
                    memory_item = await self._memory_proposals.confirm(
                        subject,
                        authenticated.jti,
                        proposal_id,
                        ConfirmMemoryProposalRequest(
                            consent_to_sensitive_storage=body.consent_to_sensitive_storage
                        ),
                        before_commit=sync_memory_card,
                    )
                except MemoryProposalConflict:
                    await self._persist_approval_conflict(record)
                    raise
            else:
                try:
                    async with self._db.begin():
                        if record.action_type not in _ITINERARY_ACTIONS:
                            raise HTTPException(409, "Unsupported approval action")
                        preview = record.payload
                        if not isinstance(preview, StagedPlanPreview):
                            raise HTTPException(409, "Approval payload is invalid")
                        planning = TripPlanningService(self._db)
                        if record.action_type == "create_itinerary":
                            committed = await planning.commit_staged_create(subject, preview)
                        else:
                            committed = await planning.commit_staged_adjust(subject, preview)
                        cards = await self._created_plan_cards(subject, (committed.trip_id,))
                        await self._sync_message_card_metadata(
                            session_id,
                            subject,
                            approval_updates={str(approval_id): "approved"},
                            created_cards=cards,
                            target_approval_id=approval_id,
                        )
                except HTTPException as error:
                    if error.status_code == 409:
                        await self._persist_approval_conflict(record)
                    raise
            approved = record.request.model_copy(update={"status": "approved"})
            self._approval_stage_store.mark(approval_id, "approved", request=approved)
            decision = AssistantApprovalDecisionResponse(
                approval=approved,
                created_plans=tuple(card for card, _version in cards),
                memory_item=memory_item,
            )
            record.idempotency_keys[body.idempotency_key] = decision
            return decision

    async def cancel_approval(
        self,
        session_id: UUID,
        approval_id: UUID,
        body: CancelAssistantApprovalRequest,
        user: AuthenticatedUser,
    ) -> AssistantApprovalDecisionResponse:
        authenticated = _authenticated(user)
        subject = authenticated.user_id
        try:
            await self._active_session(session_id, subject)
        finally:
            await self._db.rollback()
        async with _session_lock(session_id):
            record = self._approval_stage_store.find(
                approval_id, subject, session_id, datetime.now(UTC)
            )
            if record is None:
                raise HTTPException(404, "Approval not found")
            if record.status == "cancelled":
                return AssistantApprovalDecisionResponse(approval=record.request)
            if record.status != "pending":
                raise HTTPException(409, "Approval is no longer pending")
            if record.action_type == "memory_save" and isinstance(record.payload, UUID):
                self._memory_proposals.decline(subject, authenticated.jti, record.payload)
            cancelled = record.request.model_copy(update={"status": "cancelled"})
            await self._db.rollback()
            async with self._db.begin():
                await self._sync_message_card_metadata(
                    session_id,
                    subject,
                    approval_updates={str(approval_id): "cancelled"},
                )
            self._approval_stage_store.mark(approval_id, "cancelled", request=cancelled)
            return AssistantApprovalDecisionResponse(approval=cancelled)

    async def select_trip(
        self,
        session_id: UUID,
        selection_id: UUID,
        body: SelectAssistantTripRequest,
        user: AuthenticatedUser,
    ) -> TripSelectionDTO:
        authenticated = _authenticated(user)
        subject = authenticated.user_id
        async with _session_lock(session_id):
            async with self._db.begin():
                await self._active_session(session_id, subject)
                now = datetime.now(UTC)
                selection = self._trip_selection_store.get(selection_id, subject, session_id, now)
                if selection is None:
                    raise HTTPException(404, "Trip selection not found")
                if selection.status != "active":
                    raise HTTPException(409, "Trip selection is no longer active")
                if body.trip_id not in {item.trip_id for item in selection.items}:
                    raise HTTPException(404, "Trip not found")
                await TripService(self._db).get_trip(subject, body.trip_id)
                dto = selection.dto().model_copy(
                    update={"status": "selected", "selected_trip_id": body.trip_id}
                )
                await self._sync_message_card_metadata(session_id, subject, selection_update=dto)
            self._trip_selection_store.select(selection_id, subject, session_id, body.trip_id, now)
        return dto

    async def _sync_message_card_metadata(
        self,
        session_id: UUID,
        subject: str,
        *,
        approval_updates: dict[str, str] | None = None,
        created_cards: tuple[tuple[PlanBoardCardDTO, int], ...] = (),
        target_approval_id: UUID | None = None,
        selection_update: TripSelectionDTO | None = None,
        superseded_selection_ids: frozenset[str] = frozenset(),
    ) -> None:
        if (
            not approval_updates
            and not created_cards
            and selection_update is None
            and not superseded_selection_ids
        ):
            return
        result = await self._db.execute(
            select(MessageModel)
            .where(
                MessageModel.agent_session_id == session_id,
                MessageModel.user_id == subject,
                MessageModel.role == "assistant",
            )
            .with_for_update()
        )
        rows = result.scalars().all()
        for row in rows:
            if not isinstance(row.metadata_json, dict):
                continue
            metadata = dict(row.metadata_json)
            changed = False
            matched_target = False

            raw_approvals = metadata.get("approval_requests")
            if approval_updates and isinstance(raw_approvals, list):
                updated_approvals: list[object] = []
                approvals_changed = False
                for item in raw_approvals:
                    if not isinstance(item, dict):
                        updated_approvals.append(item)
                        continue
                    item_id = str(item.get("approval_id", ""))
                    if item_id in approval_updates:
                        approvals_changed = True
                        if target_approval_id is not None and item_id == str(target_approval_id):
                            matched_target = True
                        next_item = dict(item)
                        next_item["status"] = approval_updates[item_id]
                        if next_item.get("action_type") == "memory_save":
                            try:
                                parsed = ApprovalRequestDTO.model_validate(next_item)
                                next_item = _persisted_approval(parsed).model_dump(mode="json")
                            except ValidationError:
                                next_item["summary"] = (
                                    "Một thông tin ghi nhớ đang chờ bạn xác nhận; "
                                    "nội dung chỉ lưu sau khi đồng ý."
                                )
                                next_item["memory_preview"] = {
                                    "statement": "Nội dung ghi nhớ đang chờ xác nhận.",
                                    "requires_sensitive_consent": bool(
                                        isinstance(next_item.get("memory_preview"), dict)
                                        and next_item["memory_preview"].get(
                                            "requires_sensitive_consent"
                                        )
                                    ),
                                }
                        updated_approvals.append(next_item)
                    else:
                        updated_approvals.append(item)
                if approvals_changed:
                    metadata["approval_requests"] = updated_approvals
                    changed = True

            if created_cards and matched_target:
                existing_plans = list(metadata.get("created_plans") or [])
                existing_versions = list(metadata.get("created_plan_versions") or [])
                new_cards_by_id = {
                    str(card.trip_id): card.model_dump(mode="json") for card, _ in created_cards
                }
                merged_plans = [
                    item
                    for item in existing_plans
                    if not (isinstance(item, dict) and str(item.get("trip_id")) in new_cards_by_id)
                ]
                merged_plans.extend(card.model_dump(mode="json") for card, _ in created_cards)
                metadata["created_plans"] = merged_plans

                new_versions_by_id = {
                    str(card.trip_id): {"trip_id": str(card.trip_id), "version": version}
                    for card, version in created_cards
                }
                merged_versions = [
                    item
                    for item in existing_versions
                    if not (
                        isinstance(item, dict) and str(item.get("trip_id")) in new_versions_by_id
                    )
                ]
                merged_versions.extend(new_versions_by_id.values())
                metadata["created_plan_versions"] = merged_versions
                changed = True

            raw_selection = metadata.get("trip_selection")
            if isinstance(raw_selection, dict):
                sel_id = str(raw_selection.get("selection_id", ""))
                if selection_update is not None and sel_id == str(selection_update.selection_id):
                    metadata["trip_selection"] = selection_update.model_dump(mode="json")
                    changed = True
                elif sel_id in superseded_selection_ids and raw_selection.get("status") == "active":
                    superseded_sel = dict(raw_selection)
                    superseded_sel["status"] = "superseded"
                    metadata["trip_selection"] = superseded_sel
                    changed = True

            if changed:
                row.metadata_json = metadata

    async def _persist_approval_conflict(self, record: StagedApprovalRecord) -> None:
        async with self._db.begin():
            await self._sync_message_card_metadata(
                record.session_id,
                record.user_id,
                approval_updates={str(record.approval_id): "conflict"},
            )
        self._mark_approval(record, "conflict")

    def _mark_approval(self, record: StagedApprovalRecord, status: str) -> None:
        request = record.request.model_copy(update={"status": status})
        self._approval_stage_store.mark(record.approval_id, status, request=request)

    async def _created_plan_cards(
        self, subject: str, trip_ids: tuple[UUID, ...]
    ) -> tuple[tuple[PlanBoardCardDTO, int], ...]:
        cards: list[tuple[PlanBoardCardDTO, int]] = []
        for trip_id in trip_ids:
            try:
                trip = await TripService(self._db).get_trip(subject, trip_id)
                state = TripState.model_validate(trip.state_json)
            except (HTTPException, ValidationError):
                continue
            if trip.destination_id is None:
                continue
            itinerary = None
            if state.itinerary is not None:
                try:
                    itinerary = ItineraryDTO.model_validate(
                        state.itinerary.get("itinerary", state.itinerary)
                    )
                except ValidationError:
                    pass
            budget = (
                state.profile.budget_vnd.total
                if state.profile is not None and state.profile.budget_vnd is not None
                else None
            )
            card = PlanBoardCardDTO.model_validate(
                {
                    "trip_id": trip.trip_id,
                    "title": trip.title,
                    "destination_id": trip.destination_id,
                    "requested_destination": trip.requested_destination,
                    "start_date": trip.start_date,
                    "end_date": trip.end_date,
                    "status": trip.status,
                    "itinerary_confirmation": state.itinerary_confirmation,
                    "budget_total_vnd": budget,
                    "created_at": trip.created_at,
                    "is_deleted": False,
                    **plan_board_preview(itinerary, state.completed_slot_ids),
                }
            )
            cards.append((card, trip.version))
        return tuple(cards)

    async def _active_session(
        self, session_id: UUID, subject: str, *, lock: bool = False
    ) -> AgentSessionModel:
        query = select(AgentSessionModel).where(
            AgentSessionModel.agent_session_id == session_id,
            AgentSessionModel.user_id == subject,
            AgentSessionModel.kind == "assistant_chat",
            AgentSessionModel.destination_id.is_(None),
            AgentSessionModel.trip_id.is_(None),
        )
        if lock:
            query = query.with_for_update()
        session = await self._db.scalar(query)
        if session is None:
            raise HTTPException(404, "Agent session not found")
        if session.status == "archived":
            raise HTTPException(409, "Agent session is archived")
        return session

    async def _history(self, session_id: UUID, subject: str) -> list[BaseMessage]:
        rows = await self._db.execute(
            select(MessageModel.role, MessageModel.content, MessageModel.metadata_json)
            .where(
                MessageModel.agent_session_id == session_id,
                MessageModel.user_id == subject,
                MessageModel.role.in_(("user", "assistant")),
            )
            .order_by(MessageModel.created_at.desc(), MessageModel.message_id.desc())
            .limit(MAX_HISTORY_MESSAGES)
        )
        drafts: dict[str, dict[str, object]] = {}
        history: list[BaseMessage] = []
        for role, content, metadata in reversed(rows.all()):
            if role == "assistant" and isinstance(metadata, dict):
                versions = {
                    str(item.get("trip_id")): item.get("version")
                    for item in metadata.get("created_plan_versions", ())
                    if isinstance(item, dict)
                }
                for item in metadata.get("created_plans", ()):
                    if not isinstance(item, dict):
                        continue
                    trip_id = item.get("trip_id")
                    destination_id = item.get("destination_id")
                    if not isinstance(trip_id, str) or not isinstance(destination_id, str):
                        continue
                    version = item.get("version", versions.get(trip_id))
                    draft: dict[str, object] = {
                        "trip_id": trip_id,
                        "destination_id": destination_id,
                    }
                    if isinstance(version, int):
                        draft["version"] = version
                    drafts[trip_id] = draft
            message_type = HumanMessage if role == "user" else AIMessage
            history.append(message_type(content=redact_sensitive_text(content)))
        context = json.dumps({"draft_itineraries": list(drafts.values())}, ensure_ascii=False)
        return [SystemMessage(content=context), *history]

    async def _replay(
        self, session_id: UUID, subject: str, client_turn_id: str | None, content: str
    ) -> AssistantChatTurnResponse | None:
        if client_turn_id is None:
            return None
        scope = (MessageModel.agent_session_id == session_id, MessageModel.user_id == subject)
        user_message = await self._db.scalar(
            select(MessageModel).where(
                *scope,
                MessageModel.role == "user",
                MessageModel.metadata_json["client_turn_id"].astext == client_turn_id,
            )
        )
        if user_message is None:
            return None
        if user_message.content != content:
            raise HTTPException(409, "Client turn ID already used for different content")
        assistant_message = await self._db.scalar(
            select(MessageModel).where(
                *scope, MessageModel.role == "assistant", MessageModel.run_id == user_message.run_id
            )
        )
        if assistant_message is None or user_message.run_id is None:
            raise HTTPException(409, "Client turn is incomplete")
        return self._turn_response(UUID(user_message.run_id), user_message, assistant_message)

    async def _write_trace(self, subject: str, events: list[TraceEvent]) -> None:
        sink = DatabaseTraceSink(session=self._db, authenticated_subject=subject)
        await write_trace_events(sink, events)

    @staticmethod
    def _turn_response(
        run_id: UUID, user_message: MessageModel, assistant_message: MessageModel
    ) -> AssistantChatTurnResponse:
        return AssistantChatTurnResponse(
            run_id=run_id,
            user_message=ConversationService._to_message_response(user_message),
            assistant_message=ConversationService._to_message_response(assistant_message),
        )
