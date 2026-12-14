"""Server-controlled session and async run service for general travel assistant chat (D-29).

Ownership comes strictly from the validated JWT subject. Privacy redaction runs via
`prepare_memory_input` + `redact_sensitive_text` before any model call, history persistence,
or trace recording. Background runs use their own AsyncSession via `session_factory` so no
request transaction stays open across model/tool execution.
"""

import asyncio
import hashlib
import logging
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from time import monotonic
from typing import Any, Literal, Protocol
from uuid import UUID, uuid4

from fastapi import HTTPException
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime, create_agent_runtime
from src.agentic.trace.database_sink import DatabaseTraceSink, write_trace_events
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.assistant_chat.contract import (
    AssistantCitation,
    AssistantOutcome,
    AssistantRunRequest,
    AssistantStage,
    AssistantTurnResult,
)
from src.db import get_sessionmaker
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.modules.assistant_chat.assistant_chat_dto import (
    AssistantErrorCode,
    AssistantRunError,
    AssistantRunResponse,
    AssistantStepResponse,
)
from src.modules.conversation.agent_session_dto import AgentSessionResponse
from src.modules.conversation.conversation_service import (
    ConversationService,
    redact_sensitive_text,
)
from src.modules.memory_proposal.memory_proposal_service import (
    PRIVATE_INPUT_PLACEHOLDER,
    prepare_memory_input,
)
from src.services.destination_registry import DestinationRegistry

logger = logging.getLogger(__name__)

# In-process run registry limits aligned with trip companion (D-27 / D-29).
RUN_TTL_SECONDS = 900
MAX_RUN_RECORDS = 256
MAX_ACTIVE_RUNS_PER_USER = 2
MAX_ACTIVE_RUNS_TOTAL = 32
MAX_STEPS = 12
STORED_TURN_LOOKBACK = 20
RUN_TIMEOUT_SECONDS = 150.0
HISTORY_MESSAGE_LIMIT = 12

_VI_CHARS = re.compile(
    r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]",
    re.IGNORECASE,
)
_ONLY_REDACTED = re.compile(r"^(?:\[REDACTED\]|[\s.,;:!?\-_()\"'])*$")

_SAFE_PRIVACY_ACK_VI = (
    "Tôi đã ẩn thông tin cá nhân hoặc sức khỏe nhạy cảm để bảo vệ quyền riêng tư của bạn. "
    "Bạn có thể đặt câu hỏi du lịch khác không chứa thông tin riêng tư nhé."
)
_SAFE_PRIVACY_ACK_EN = (
    "I hid sensitive personal or health information to protect your privacy. "
    "Feel free to ask another travel question without private details."
)
_CITATION_LIST_ADAPTER: TypeAdapter[list[AssistantCitation]] = TypeAdapter(list[AssistantCitation])


@dataclass
class AssistantRunRecord:
    owner: str
    session_id: UUID
    client_turn_id: str
    fingerprint: str
    response: AssistantRunResponse
    touched: float
    task: asyncio.Task[None] | None = None
    persisting: bool = False


ASSISTANT_RUNS: dict[UUID, AssistantRunRecord] = {}
RESERVED: dict[tuple[str, UUID], str] = {}


def _prune(now: float) -> None:
    for key, record in list(ASSISTANT_RUNS.items()):
        if record.response.status != "running" and now - record.touched > RUN_TTL_SECONDS:
            del ASSISTANT_RUNS[key]
    finished = sorted(
        (record.touched, key)
        for key, record in ASSISTANT_RUNS.items()
        if record.response.status != "running"
    )
    while len(ASSISTANT_RUNS) >= MAX_RUN_RECORDS and finished:
        del ASSISTANT_RUNS[finished.pop(0)[1]]


def _active_for(owner: str) -> list[AssistantRunRecord]:
    return [
        record
        for record in ASSISTANT_RUNS.values()
        if record.owner == owner and record.response.status == "running"
    ]


def _reserved_for(owner: str) -> int:
    return sum(key[0] == owner for key in RESERVED)


def _active_total() -> int:
    running = sum(record.response.status == "running" for record in ASSISTANT_RUNS.values())
    return running + len(RESERVED)


def _find_turn(owner: str, session_id: UUID, client_turn_id: str) -> AssistantRunRecord | None:
    for record in ASSISTANT_RUNS.values():
        if (
            record.owner == owner
            and record.session_id == session_id
            and record.client_turn_id == client_turn_id
        ):
            return record
    return None


def _detect_language(text: str) -> Literal["vi", "en"]:
    if _VI_CHARS.search(text):
        return "vi"
    if len(re.findall(r"[A-Za-z]+", text)) >= 2:
        return "en"
    return "vi"


def _is_fully_redacted(safe_text: str) -> bool:
    stripped = safe_text.strip()
    return not stripped or bool(_ONLY_REDACTED.fullmatch(stripped))


class AssistantGraphLike(Protocol):
    async def run(
        self,
        body: AssistantRunRequest,
        *,
        history: tuple[BaseMessage, ...] = (),
        on_stage: Any = None,
        language: Literal["vi", "en"] | None = None,
    ) -> AssistantTurnResult: ...


SessionFactory = Callable[[], AbstractAsyncContextManager[AsyncSession]]
GraphFactory = Callable[
    [AgentRuntime, DestinationRegistry, AsyncSession],
    AbstractAsyncContextManager[AssistantGraphLike],
]
RuntimeFactory = Callable[..., AgentRuntime]
TraceSinkFactory = Callable[[AsyncSession, str], Callable[[TraceEvent], Awaitable[None]]]


@asynccontextmanager
async def _default_session() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


class AssistantChatService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        session_factory: SessionFactory | None = None,
        graph_factory: GraphFactory | None = None,
        runtime_factory: RuntimeFactory | None = None,
        trace_sink_factory: TraceSinkFactory | None = None,
        run_timeout_seconds: float = RUN_TIMEOUT_SECONDS,
    ) -> None:
        self.db = db
        self._session_factory = session_factory or _default_session
        self._graph_factory = graph_factory
        self._runtime_factory = runtime_factory or create_agent_runtime
        self._trace_sink_factory: TraceSinkFactory = trace_sink_factory or DatabaseTraceSink
        self._run_timeout = run_timeout_seconds

    async def create_session(
        self,
        user: AuthenticatedUser,
        title: str | None = None,
    ) -> AgentSessionResponse:
        if title is not None:
            stripped = title.strip()
            if not stripped:
                raise HTTPException(status_code=422, detail="title must not be blank")
            if len(stripped) > 255:
                raise HTTPException(status_code=422, detail="title exceeds 255 characters")
            safe_title: str | None = redact_sensitive_text(title)
        else:
            safe_title = None

        now = datetime.now(UTC)
        row = AgentSessionModel(
            agent_session_id=uuid4(),
            user_id=user.user_id,
            destination_id=None,
            trip_id=None,
            kind="assistant_chat",
            title=safe_title,
            summary=None,
            status="active",
            created_at=now,
            updated_at=now,
            archived_at=None,
        )
        self.db.add(row)
        try:
            await self.db.flush()
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return ConversationService._to_session_response(row)

    async def get_run(
        self, user: AuthenticatedUser, session_id: UUID, run_id: UUID
    ) -> AssistantRunResponse:
        record = self._owned_run(user.user_id, session_id, run_id)
        await self._require_session(self.db, user.user_id, session_id)
        return record.response

    async def start_run(
        self,
        user: AuthenticatedUser,
        session_id: UUID,
        body: AssistantRunRequest,
    ) -> AssistantRunResponse:
        owner = user.user_id
        await self._require_session(self.db, owner, session_id)
        _prune(monotonic())

        fingerprint = hashlib.sha256(
            f"{session_id}|{body.language}|{body.content}".encode()
        ).hexdigest()

        previous = _find_turn(owner, session_id, body.client_turn_id)
        if previous is not None:
            if previous.fingerprint != fingerprint:
                raise HTTPException(409, "Turn identifier already used for another message")
            return previous.response

        key = (owner, session_id)
        if RESERVED.get(key) == body.client_turn_id:
            raise HTTPException(409, "A reply is already running in this conversation")

        # Worker restart or TTL eviction: deduplicate against persisted user messages.
        stored = await self._stored_turn(owner, session_id, body, fingerprint)
        if stored is not None:
            live = _find_turn(owner, session_id, body.client_turn_id)
            if live is not None:
                return live.response
            if RESERVED.get(key) == body.client_turn_id:
                raise HTTPException(409, "A reply is already running in this conversation")
            return stored

        # Synchronous reservation checks (no await between checks and RESERVED[key]).
        active = _active_for(owner)
        if key in RESERVED or any(record.session_id == session_id for record in active):
            raise HTTPException(409, "A reply is already running in this conversation")
        if (
            len(active) + _reserved_for(owner) >= MAX_ACTIVE_RUNS_PER_USER
            or _active_total() >= MAX_ACTIVE_RUNS_TOTAL
        ):
            raise HTTPException(503, "Assistant chat capacity is temporarily unavailable")

        RESERVED[key] = body.client_turn_id
        try:
            return await self._start_reserved(owner, session_id, body, fingerprint)
        finally:
            RESERVED.pop(key, None)

    async def _start_reserved(
        self,
        owner: str,
        session_id: UUID,
        body: AssistantRunRequest,
        fingerprint: str,
    ) -> AssistantRunResponse:
        prepared = prepare_memory_input(body.content, None, redact=redact_sensitive_text)
        fully_redacted = _is_fully_redacted(prepared.safe_text)
        safe_text = PRIVATE_INPUT_PLACEHOLDER if fully_redacted else prepared.safe_text.strip()
        redacted_flag = prepared.redacted or safe_text != body.content
        language: Literal["vi", "en"] = (
            body.language
            if body.language != "auto"
            else _detect_language(body.content if fully_redacted else safe_text)
        )

        run_id = uuid4()
        now = datetime.now(UTC)
        user_metadata: dict[str, Any] = {
            "client_turn_id": body.client_turn_id,
            "language": body.language,
            "turn_fingerprint": fingerprint,
            **({"redacted": True} if redacted_flag else {}),
        }

        try:
            session = await self._require_session(self.db, owner, session_id, lock=True)
            session.updated_at = now
            user_row = MessageModel(
                message_id=uuid4(),
                agent_session_id=session.agent_session_id,
                user_id=owner,
                role="user",
                content=safe_text,
                citations_json=[],
                metadata_json=user_metadata,
                run_id=str(run_id),
                created_at=now,
            )
            self.db.add(user_row)

            # Entire input redacted (pure health/private data): return safe acknowledgement
            # immediately without invoking any model or storing raw text.
            if fully_redacted:
                ack_text = _SAFE_PRIVACY_ACK_EN if language == "en" else _SAFE_PRIVACY_ACK_VI
                ack_steps = [
                    AssistantStepResponse(stage="queued", started_at=now),
                    AssistantStepResponse(stage="writing", started_at=now),
                ]
                assistant_row = MessageModel(
                    message_id=uuid4(),
                    agent_session_id=session.agent_session_id,
                    user_id=owner,
                    role="assistant",
                    content=ack_text,
                    citations_json=[],
                    metadata_json={
                        "run_id": str(run_id),
                        "outcome": "clarification",
                        "status": "completed",
                        "redacted": True,
                        "steps": [step.model_dump(mode="json") for step in ack_steps],
                    },
                    run_id=str(run_id),
                    created_at=datetime.now(UTC),
                )
                self.db.add(assistant_row)
                await self.db.flush()
                await self.db.commit()
                response = AssistantRunResponse(
                    run_id=run_id,
                    agent_session_id=session.agent_session_id,
                    status="completed",
                    outcome="clarification",
                    destination_id=None,
                    steps=ack_steps,
                    user_message=ConversationService._to_message_response(user_row),
                    assistant_message=ConversationService._to_message_response(assistant_row),
                    citations=[],
                    memory_suggestion=None,
                )
                ASSISTANT_RUNS[run_id] = AssistantRunRecord(
                    owner=owner,
                    session_id=session.agent_session_id,
                    client_turn_id=body.client_turn_id,
                    fingerprint=fingerprint,
                    response=response,
                    touched=monotonic(),
                )
                return response

            await self.db.flush()
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise HTTPException(409, "A reply is already running in this conversation") from None
        except Exception:
            await self.db.rollback()
            raise

        response = AssistantRunResponse(
            run_id=run_id,
            agent_session_id=session_id,
            status="running",
            outcome=None,
            destination_id=None,
            steps=[AssistantStepResponse(stage="queued", started_at=now)],
            user_message=ConversationService._to_message_response(user_row),
            memory_suggestion=None,
        )
        record = AssistantRunRecord(
            owner=owner,
            session_id=session_id,
            client_turn_id=body.client_turn_id,
            fingerprint=fingerprint,
            response=response,
            touched=monotonic(),
        )
        ASSISTANT_RUNS[run_id] = record
        safe_request = AssistantRunRequest(
            content=safe_text,
            language=language,
            client_turn_id=body.client_turn_id,
        )
        record.task = asyncio.create_task(self._execute(record, safe_request, language))
        return response

    async def cancel_run(
        self, user: AuthenticatedUser, session_id: UUID, run_id: UUID
    ) -> AssistantRunResponse:
        record = self._owned_run(user.user_id, session_id, run_id)
        await self._require_session(self.db, user.user_id, session_id)
        if record.response.status != "running":
            return record.response
        if record.persisting and record.task is not None and not record.task.done():
            await asyncio.wait({record.task}, timeout=5)
            return record.response
        if record.task is not None and not record.task.done():
            record.task.cancel()
            await asyncio.wait({record.task}, timeout=3)
        if record.response.status != "running":
            return record.response
        await self._mark_user_message(self.db, record, "cancelled")
        self._settle(record, status="cancelled")
        return record.response

    # ---- background execution ----------------------------------------------------------

    async def _execute(
        self,
        record: AssistantRunRecord,
        safe_request: AssistantRunRequest,
        language: Literal["vi", "en"],
    ) -> None:
        started = monotonic()

        async def on_stage(stage: AssistantStage, label: str | None) -> None:
            steps = list(record.response.steps)
            last = steps[-1] if steps else None
            if last is not None and (last.stage, last.label) == (stage, label):
                return
            if len(steps) >= MAX_STEPS:
                return
            steps.append(
                AssistantStepResponse(stage=stage, label=label, started_at=datetime.now(UTC))
            )
            record.response = record.response.model_copy(update={"steps": steps})
            record.touched = monotonic()

        events: list[TraceEvent] = []
        try:
            async with asyncio.timeout(self._run_timeout):
                async with self._session_factory() as db:
                    await self._run_turn(
                        db, record, safe_request, language, on_stage, started, events
                    )
        except TimeoutError:
            await self._flush_trace(record, events)
            await self._fail_turn(record)
        except asyncio.CancelledError:
            await self._flush_trace(record, events)
            raise
        except Exception:
            logger.exception(
                "assistant chat run failed", extra={"run_id": str(record.response.run_id)}
            )
            await self._flush_trace(record, events)
            await self._fail_turn(record)

    async def _run_turn(
        self,
        db: AsyncSession,
        record: AssistantRunRecord,
        safe_request: AssistantRunRequest,
        language: Literal["vi", "en"],
        on_stage: Callable[[AssistantStage, str | None], Awaitable[None]],
        started: float,
        events: list[TraceEvent],
    ) -> None:
        if self._graph_factory is None:
            await self._mark_user_message(db, record, "failed")
            self._settle(record, status="failed", error=("provider_unavailable", False))
            return

        history = await self._history(db, record)
        await db.rollback()

        context = AuthenticatedRunContext(
            user_id=record.owner,
            trip_id=None,
            destination_id=None,
            agent_session_id=record.session_id,
            run_id=record.response.run_id,
            actor="assistant_chat",
        )

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        try:
            runtime = self._runtime_factory(context=context, session=db, trace_sink=buffer)
        except ValueError:
            await self._mark_user_message(db, record, "failed")
            self._settle(record, status="failed", error=("provider_unavailable", False))
            return

        registry = DestinationRegistry()
        async with self._graph_factory(runtime, registry, db) as graph:
            output = await graph.run(
                safe_request,
                history=history,
                on_stage=on_stage,
                language=language,
            )

        duration_ms = int((monotonic() - started) * 1000)
        steps = [step.model_dump(mode="json") for step in record.response.steps]
        assistant_row: MessageModel | None = None
        record.persisting = True
        try:
            session = await self._find_session(db, record.owner, record.session_id, lock=True)
            if session is None:
                await db.rollback()
                await self._flush_trace(record, events)
                self._settle(record, status="failed", error=("interrupted", False))
                return
            if output.status == "completed" and output.answer:
                assistant_row = MessageModel(
                    message_id=uuid4(),
                    agent_session_id=record.session_id,
                    user_id=record.owner,
                    role="assistant",
                    content=output.answer,
                    citations_json=[item.model_dump(mode="json") for item in output.citations],
                    metadata_json={
                        "run_id": str(record.response.run_id),
                        "outcome": output.outcome,
                        "destination_id": output.destination_id,
                        "steps": steps,
                        "duration_ms": duration_ms,
                        "status": "completed",
                    },
                    run_id=str(record.response.run_id),
                    created_at=datetime.now(UTC),
                )
                db.add(assistant_row)
            else:
                await self._set_user_metadata(db, record, "failed")
            session.updated_at = datetime.now(UTC)
            sink = self._trace_sink_factory(db, record.owner)
            await write_trace_events(sink, events)
            await db.flush()
            await db.commit()
            events.clear()
        except Exception:
            await db.rollback()
            raise

        if assistant_row is not None:
            self._settle(
                record,
                status="completed",
                outcome=output.outcome,
                destination_id=output.destination_id,
                assistant=ConversationService._to_message_response(assistant_row),
                citations=list(output.citations),
            )
        else:
            code: AssistantErrorCode = output.error_code or "generation_failed"
            self._settle(record, status="failed", error=(code, True))

    async def _fail_turn(self, record: AssistantRunRecord) -> None:
        if record.response.status != "running":
            return
        try:
            async with self._session_factory() as db:
                await self._mark_user_message(db, record, "failed")
        except Exception:
            logger.warning("could not mark failed assistant chat turn", exc_info=True)
        self._settle(record, status="failed", error=("provider_unavailable", True))

    async def _flush_trace(self, record: AssistantRunRecord, events: list[TraceEvent]) -> None:
        if not events:
            return
        pending = list(events)
        events.clear()
        try:
            async with self._session_factory() as db:
                sink = self._trace_sink_factory(db, record.owner)
                for event in pending:
                    await sink(event)
                await db.commit()
        except Exception:
            logger.warning("could not persist assistant chat trace events", exc_info=True)

    # ---- helpers -----------------------------------------------------------------------

    def _owned_run(self, owner: str, session_id: UUID, run_id: UUID) -> AssistantRunRecord:
        record = ASSISTANT_RUNS.get(run_id)
        if (
            record is None
            or record.owner != owner
            or record.session_id != session_id
            or (
                record.response.status != "running"
                and monotonic() - record.touched > RUN_TTL_SECONDS
            )
        ):
            raise HTTPException(404, "Assistant chat run not found or expired")
        return record

    async def _find_session(
        self, db: AsyncSession, owner: str, session_id: UUID, *, lock: bool = False
    ) -> AgentSessionModel | None:
        stmt = select(AgentSessionModel).where(
            AgentSessionModel.agent_session_id == session_id,
            AgentSessionModel.user_id == owner,
            AgentSessionModel.kind == "assistant_chat",
            AgentSessionModel.status == "active",
        )
        if lock:
            stmt = stmt.with_for_update()
        return (await db.execute(stmt)).scalar_one_or_none()

    async def _require_session(
        self, db: AsyncSession, owner: str, session_id: UUID, *, lock: bool = False
    ) -> AgentSessionModel:
        session = await self._find_session(db, owner, session_id, lock=lock)
        if session is None:
            raise HTTPException(404, "Assistant chat session not found")
        return session

    async def _stored_turn(
        self,
        owner: str,
        session_id: UUID,
        body: AssistantRunRequest,
        fingerprint: str,
    ) -> AssistantRunResponse | None:
        recent = (
            (
                await self.db.execute(
                    select(MessageModel)
                    .where(
                        MessageModel.agent_session_id == session_id,
                        MessageModel.user_id == owner,
                        MessageModel.role == "user",
                    )
                    .order_by(MessageModel.created_at.desc(), MessageModel.message_id.desc())
                    .limit(STORED_TURN_LOOKBACK)
                )
            )
            .scalars()
            .all()
        )
        user_row = next(
            (
                row
                for row in recent
                if (row.metadata_json or {}).get("client_turn_id") == body.client_turn_id
            ),
            None,
        )
        if user_row is None or user_row.run_id is None:
            return None

        meta = user_row.metadata_json or {}
        stored_fp = meta.get("turn_fingerprint")
        if isinstance(stored_fp, str):
            if stored_fp != fingerprint:
                raise HTTPException(409, "Turn identifier already used for another message")
        else:
            prepared = prepare_memory_input(body.content, None, redact=redact_sensitive_text)
            expected = (
                PRIVATE_INPUT_PLACEHOLDER
                if _is_fully_redacted(prepared.safe_text)
                else prepared.safe_text.strip()
            )
            if user_row.content != expected:
                raise HTTPException(409, "Turn identifier already used for another message")

        assistant_row = (
            await self.db.execute(
                select(MessageModel).where(
                    MessageModel.agent_session_id == session_id,
                    MessageModel.user_id == owner,
                    MessageModel.role == "assistant",
                    MessageModel.run_id == user_row.run_id,
                )
            )
        ).scalar_one_or_none()
        run_status = meta.get("run_status")
        status: Literal["completed", "cancelled", "failed"]
        error: AssistantRunError | None = None
        if assistant_row is not None:
            status = "completed"
        elif run_status == "cancelled":
            status = "cancelled"
        else:
            status = "failed"
            code: AssistantErrorCode = (
                "provider_unavailable" if run_status == "failed" else "interrupted"
            )
            error = AssistantRunError(code=code, retryable=True)

        assistant_meta = (assistant_row.metadata_json or {}) if assistant_row else {}
        steps = assistant_meta.get("steps", []) if assistant_row else []
        outcome: AssistantOutcome | None = assistant_meta.get("outcome")
        destination_id: str | None = assistant_meta.get("destination_id")
        citations: list[AssistantCitation] = []
        if assistant_row and assistant_row.citations_json:
            try:
                citations = _CITATION_LIST_ADAPTER.validate_python(assistant_row.citations_json)
            except ValidationError:
                citations = []

        return AssistantRunResponse(
            run_id=UUID(user_row.run_id),
            agent_session_id=session_id,
            status=status,
            outcome=outcome,
            destination_id=destination_id,
            steps=steps,
            user_message=ConversationService._to_message_response(user_row),
            assistant_message=ConversationService._to_message_response(assistant_row)
            if assistant_row is not None
            else None,
            citations=citations,
            error=error,
            memory_suggestion=None,
        )

    async def _history(
        self, db: AsyncSession, record: AssistantRunRecord
    ) -> tuple[BaseMessage, ...]:
        rows = list(
            (
                await db.execute(
                    select(MessageModel)
                    .where(
                        MessageModel.agent_session_id == record.session_id,
                        MessageModel.user_id == record.owner,
                    )
                    .order_by(MessageModel.created_at.asc(), MessageModel.message_id.asc())
                )
            )
            .scalars()
            .all()
        )
        current_id = record.response.user_message.message_id
        messages: list[BaseMessage] = []
        for row in rows:
            if row.message_id == current_id:
                continue
            safe_content = redact_sensitive_text(row.content)
            if row.role == "user":
                messages.append(HumanMessage(content=safe_content))
            elif row.role == "assistant":
                messages.append(AIMessage(content=safe_content))
        return tuple(messages[-HISTORY_MESSAGE_LIMIT:])

    async def _set_user_metadata(
        self, db: AsyncSession, record: AssistantRunRecord, run_status: str
    ) -> None:
        row = (
            await db.execute(
                select(MessageModel).where(
                    MessageModel.message_id == record.response.user_message.message_id,
                    MessageModel.user_id == record.owner,
                )
            )
        ).scalar_one_or_none()
        if row is not None:
            row.metadata_json = {**(row.metadata_json or {}), "run_status": run_status}

    async def _mark_user_message(
        self, db: AsyncSession, record: AssistantRunRecord, run_status: str
    ) -> None:
        try:
            await self._set_user_metadata(db, record, run_status)
            await db.commit()
        except Exception:
            await db.rollback()
            logger.warning("could not mark assistant chat user message", exc_info=True)

    @staticmethod
    def _settle(
        record: AssistantRunRecord,
        *,
        status: Literal["completed", "cancelled", "failed"],
        outcome: AssistantOutcome | None = None,
        destination_id: str | None = None,
        assistant: Any = None,
        citations: list[AssistantCitation] | None = None,
        error: tuple[AssistantErrorCode, bool] | None = None,
    ) -> None:
        user_message = record.response.user_message
        if status != "completed":
            user_message = user_message.model_copy(
                update={"metadata_json": {**user_message.metadata_json, "run_status": status}}
            )
        record.response = record.response.model_copy(
            update={
                "status": status,
                "outcome": outcome,
                "destination_id": destination_id,
                "assistant_message": assistant,
                "citations": citations or [],
                "user_message": user_message,
                "error": AssistantRunError(code=error[0], retryable=error[1]) if error else None,
                "memory_suggestion": None,
            }
        )
        record.touched = monotonic()
