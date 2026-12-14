import asyncio
import json
import os
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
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
from src.agentic.tools.retrieve_knowledge.tool import (
    COLLECTION_NAME,
    COLLECTION_VERSION,
    RetrieveKnowledgeTool,
)
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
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
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.modules.assistant_chat.assistant_chat_dto import (
    AssistantChatTurnResponse,
    CreateAssistantChatSessionRequest,
    SendAssistantChatMessageRequest,
)
from src.modules.conversation.agent_session_dto import AgentSessionResponse
from src.modules.conversation.conversation_service import ConversationService, redact_sensitive_text
from src.modules.narration.narration_dto import PlanBoardCardDTO, plan_board_preview
from src.modules.trip.trip_service import TripService
from src.services.destination_registry import DestinationRegistry
from src.services.rag_embedding import GeminiEmbedder
from src.shared.itinerary_dto import ItineraryDTO
from src.shared.trip_state_dto import TripState

CapabilitiesFactory = Callable[[AgentRuntime, RetrieveKnowledgeTool | None], ChatbotCapabilities]
KnowledgeFactory = Callable[[], AbstractAsyncContextManager[RetrieveKnowledgeTool | None]]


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
    ) -> None:
        self._db = db
        self._destinations = destinations or DestinationRegistry()
        self._capabilities_factory = capabilities_factory
        self._knowledge_factory = knowledge_factory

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
        self, runtime: AgentRuntime, knowledge: RetrieveKnowledgeTool | None
    ) -> ChatbotCapabilities:
        if self._capabilities_factory is not None:
            return self._capabilities_factory(runtime, knowledge)
        http = ProviderHttpClient()
        return build_chatbot_capabilities(
            runtime,
            destinations=self._destinations,
            poi=PoiSearchTool(self._destinations),
            weather=WeatherForecastTool(self._destinations, http),
            travel=TravelTimeTool(self._destinations, http),
            knowledge=knowledge,
            session=self._db,
        )

    async def send_message(
        self, session_id: UUID, body: SendAssistantChatMessageRequest, subject: str
    ) -> AssistantChatTurnResponse:
        content = redact_sensitive_text(body.content)
        try:
            await self._active_session(session_id, subject)
            replay = await self._replay(session_id, subject, body.client_turn_id, content)
            if replay is not None:
                return replay
            history = await self._history(session_id, subject)
        finally:
            await self._db.rollback()

        context = AuthenticatedRunContext(
            user_id=subject,
            agent_session_id=session_id,
            trip_id=None,
            destination_id=None,
            actor="chatbot",
        )
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        result: AssistantChatResult | str
        try:
            runtime = create_agent_runtime(context=context, session=self._db, trace_sink=buffer)
            async with self._knowledge() as knowledge:
                capabilities = self._capabilities(runtime, knowledge)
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

        metadata_json: dict[str, object] = {}
        if cards:
            metadata_json["created_plans"] = [card.model_dump(mode="json") for card, _ in cards]
            metadata_json["created_plan_versions"] = [
                {"trip_id": str(card.trip_id), "version": version} for card, version in cards
            ]

        async with self._db.begin():
            session = await self._active_session(session_id, subject, lock=True)
            replay = await self._replay(session_id, subject, body.client_turn_id, content)
            if replay is not None:
                return replay

            now = max(datetime.now(UTC), session.updated_at + timedelta(microseconds=1))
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
            return self._turn_response(context.run_id, user_message, assistant_message)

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
