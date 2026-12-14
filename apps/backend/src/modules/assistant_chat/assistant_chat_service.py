from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.messages.utils import count_tokens_approximately
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.model.token_counter import ESTIMATED_CHARS_PER_TOKEN
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.context_budget import EFFECTIVE_PROMPT_BUDGET_CAP, PROMPT_BUDGET_PERCENT
from src.agentic.runtime.dependencies import agent_model_config, create_agent_runtime
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.database_sink import DatabaseTraceSink, write_trace_events
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.assistant_chat.contract import (
    ASSISTANT_CHAT_SYSTEM_PROMPT,
    MAX_HISTORY_MESSAGES,
)
from src.agentic.workflows.assistant_chat.graph import AssistantChatGraph
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.modules.assistant_chat.assistant_chat_dto import (
    AssistantChatTurnResponse,
    CreateAssistantChatSessionRequest,
    SendAssistantChatMessageRequest,
)
from src.modules.conversation.agent_session_dto import AgentSessionResponse
from src.modules.conversation.conversation_service import ConversationService, redact_sensitive_text


def _prompt(history: list[BaseMessage], content: str) -> list[BaseMessage]:
    config = agent_model_config()
    window = config.context_window_tokens
    if window is None:
        raise ValueError("AGENT_CONTEXT_WINDOW_TOKENS is required for assistant chat")
    budget = min(
        EFFECTIVE_PROMPT_BUDGET_CAP,
        window * PROMPT_BUDGET_PERCENT // 100,
        window - config.max_output_tokens,
    )
    system = SystemMessage(content=ASSISTANT_CHAT_SYSTEM_PROMPT)
    current = HumanMessage(content=content)
    while True:
        messages = [system, *history, current]
        if (
            count_tokens_approximately(messages, chars_per_token=ESTIMATED_CHARS_PER_TOKEN)
            <= budget
        ):
            return messages
        if not history:
            raise ToolError("invalid_data", "model")
        history = history[1:]


class AssistantChatService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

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
            user_id=subject, agent_session_id=session_id, trip_id=None, actor="assistant_chat"
        )
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        try:
            runtime = create_agent_runtime(context=context, session=self._db, trace_sink=buffer)
            answer = await AssistantChatGraph(runtime).run(_prompt(history, content))
        except (ToolError, ValueError):
            await self._write_trace(subject, events)
            await self._db.commit()
            raise HTTPException(503, "Assistant chat is temporarily unavailable") from None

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
                content=redact_sensitive_text(answer),
                citations_json=[],
                metadata_json={},
                run_id=str(context.run_id),
                created_at=now + timedelta(microseconds=1),
            )
            self._db.add_all([user_message, assistant_message])
            session.updated_at = assistant_message.created_at
            await self._write_trace(subject, events)
            return self._turn_response(context.run_id, user_message, assistant_message)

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
            select(MessageModel.role, MessageModel.content)
            .where(
                MessageModel.agent_session_id == session_id,
                MessageModel.user_id == subject,
                MessageModel.role.in_(("user", "assistant")),
            )
            .order_by(MessageModel.created_at.desc(), MessageModel.message_id.desc())
            .limit(MAX_HISTORY_MESSAGES)
        )
        history: list[BaseMessage] = []
        for role, content in reversed(rows.all()):
            message_type = HumanMessage if role == "user" else AIMessage
            history.append(message_type(content=redact_sensitive_text(content)))
        return history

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
