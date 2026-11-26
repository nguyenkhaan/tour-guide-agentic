"""Trip companion runs: start, poll, cancel and persist (D-27).

Ownership comes only from the JWT subject. Every read filters user, trip, destination and
kind. Model and tool calls run in a background task with its own database session; no
transaction stays open across them.
"""

import asyncio
import hashlib
import logging
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime
from time import monotonic
from typing import Any, Literal, Protocol
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime, create_agent_runtime
from src.agentic.tools.get_trip_context.contract import TripContextOutput
from src.agentic.tools.get_trip_context.tool import GetTripContextTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.trip_companion.compaction import (
    CompanionTurn,
    dump_summary,
    load_summary,
)
from src.agentic.workflows.trip_companion.context import build_companion_context
from src.agentic.workflows.trip_companion.contract import CompanionStage
from src.agentic.workflows.trip_companion.graph import CompanionInput, CompanionOutput
from src.db import get_sessionmaker
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.models.trip_states import TripStateModel
from src.modules.conversation.conversation_service import (
    ConversationService,
    _decode_cursor,
    _encode_cursor,
    redact_sensitive_text,
)
from src.modules.conversation.message_dto import MessagePageResponse
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import (
    PRIVATE_INPUT_PLACEHOLDER,
    MemoryProposalService,
    prepare_memory_input,
)
from src.modules.trip_companion import companion_runs as runs
from src.modules.trip_companion.companion_dependency import companion_graph
from src.modules.trip_companion.companion_dto import (
    CompanionErrorCode,
    CompanionRunError,
    CompanionRunRequest,
    CompanionRunResponse,
    CompanionStepResponse,
    TripCompanionResponse,
)
from src.services.destination_registry import DestinationRegistry

logger = logging.getLogger(__name__)

COMPANION_TITLE = "Trợ lý hành trình"
# Turns after the compaction watermark sent to the agent; compaction folds anything older.
MAX_HISTORY_TURNS = 40
RUN_TIMEOUT_SECONDS = 150.0
_VI_CHARS = re.compile(
    r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]",
    re.IGNORECASE,
)


class CompanionGraphLike(Protocol):
    async def run(self, data: CompanionInput, on_stage: Any) -> CompanionOutput: ...


SessionFactory = Callable[[], AbstractAsyncContextManager[AsyncSession]]
GraphFactory = Callable[
    [AgentRuntime, DestinationRegistry, AsyncSession],
    AbstractAsyncContextManager[CompanionGraphLike],
]
RuntimeFactory = Callable[..., AgentRuntime]
ContextLoader = Callable[[AsyncSession, AuthenticatedRunContext], Awaitable[TripContextOutput]]
TraceSinkFactory = Callable[[AsyncSession, str], Callable[[TraceEvent], Awaitable[None]]]


def detect_language(text: str) -> Literal["vi", "en"]:
    if _VI_CHARS.search(text):
        return "vi"
    if len(re.findall(r"[A-Za-z]+", text)) >= 2:
        return "en"
    return "vi"


@asynccontextmanager
async def _default_session() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


async def _load_trip_context(
    session: AsyncSession, context: AuthenticatedRunContext
) -> TripContextOutput:
    return await GetTripContextTool(session)(context)


class TripCompanionService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        user: AuthenticatedUser,
        memory_proposals: MemoryProposalService | None = None,
        session_factory: SessionFactory | None = None,
        graph_factory: GraphFactory | None = None,
        runtime_factory: RuntimeFactory | None = None,
        context_loader: ContextLoader | None = None,
        trace_sink_factory: TraceSinkFactory | None = None,
        run_timeout_seconds: float = RUN_TIMEOUT_SECONDS,
    ) -> None:
        self.db = db
        self._user = user
        self._conversation = ConversationService(db)
        self._memory_proposals = memory_proposals or MemoryProposalService(MemoryService(db))
        self._session_factory = session_factory or _default_session
        self._graph_factory: GraphFactory = graph_factory or companion_graph  # type: ignore[assignment]
        self._runtime_factory = runtime_factory or create_agent_runtime
        self._context_loader = context_loader or _load_trip_context
        self._trace_sink_factory: TraceSinkFactory = trace_sink_factory or DatabaseTraceSink
        self._run_timeout = run_timeout_seconds

    # ---- reads -------------------------------------------------------------------------

    async def get_companion(self, trip_id: UUID, *, limit: int = 30) -> TripCompanionResponse:
        trip = await self._owned_trip(trip_id)
        session = await self._find_session(self.db, trip_id, trip.destination_id or "")
        if session is None:
            return TripCompanionResponse(session=None, messages=MessagePageResponse())
        messages = await self._page(session.agent_session_id, None, limit)
        active = next(
            (
                record.response
                for record in runs.active_for(self._user.user_id)
                if record.trip_id == trip_id and record.session_id == session.agent_session_id
            ),
            None,
        )
        return TripCompanionResponse(
            session=ConversationService._to_session_response(session),
            messages=messages,
            active_run=active,
        )

    async def list_messages(
        self, trip_id: UUID, *, cursor: str | None = None, limit: int = 30
    ) -> MessagePageResponse:
        trip = await self._owned_trip(trip_id)
        session = await self._find_session(self.db, trip_id, trip.destination_id or "")
        if session is None:
            return MessagePageResponse()
        return await self._page(session.agent_session_id, cursor, limit)

    async def get_run(self, trip_id: UUID, run_id: UUID) -> CompanionRunResponse:
        record = self._owned_run(trip_id, run_id)
        await self._owned_trip(trip_id)  # a deleted or foreign trip hides its runs
        return record.response

    # ---- writes ------------------------------------------------------------------------

    async def start_run(self, trip_id: UUID, body: CompanionRunRequest) -> CompanionRunResponse:
        owner = self._user.user_id
        trip = await self._owned_trip(trip_id)
        destination_id = trip.destination_id or ""
        runs.prune(monotonic())
        fingerprint = hashlib.sha256(
            f"{trip_id}|{body.language}|{body.content}".encode()
        ).hexdigest()
        previous = runs.find_turn(owner, trip_id, body.client_turn_id)
        if previous is not None:
            if previous.fingerprint != fingerprint:
                raise HTTPException(409, "Turn identifier already used for another message")
            return previous.response
        active = runs.active_for(owner)
        key = (owner, trip_id)
        if key in runs.RESERVED or any(record.trip_id == trip_id for record in active):
            raise HTTPException(409, "A reply is already running in this conversation")
        if (
            len(active) + runs.reserved_for(owner) >= runs.MAX_ACTIVE_RUNS_PER_USER
            or runs.active_total() >= runs.MAX_ACTIVE_RUNS_TOTAL
        ):
            raise HTTPException(503, "Trip companion capacity is temporarily unavailable")
        # No await between the checks above and this line: the reservation is atomic.
        runs.RESERVED[key] = body.client_turn_id
        try:
            return await self._start_reserved(trip_id, destination_id, body, fingerprint)
        finally:
            runs.RESERVED.pop(key, None)

    async def _start_reserved(
        self,
        trip_id: UUID,
        destination_id: str,
        body: CompanionRunRequest,
        fingerprint: str,
    ) -> CompanionRunResponse:
        owner = self._user.user_id

        prepared = prepare_memory_input(body.content, destination_id, redact=redact_sensitive_text)
        safe_text = prepared.safe_text or PRIVATE_INPUT_PLACEHOLDER
        run_id = uuid4()
        now = datetime.now(UTC)
        try:
            await self.db.execute(
                select(TripStateModel)
                .where(TripStateModel.trip_id == trip_id, TripStateModel.user_id == owner)
                .with_for_update()
            )
            session = await self._find_session(self.db, trip_id, destination_id, lock=True)
            if session is None:
                session = AgentSessionModel(
                    agent_session_id=uuid4(),
                    user_id=owner,
                    trip_id=trip_id,
                    destination_id=destination_id,
                    kind="trip_companion",
                    title=COMPANION_TITLE,
                    summary=None,
                    status="active",
                    created_at=now,
                    updated_at=now,
                    archived_at=None,
                )
                self.db.add(session)
            session.updated_at = now
            user_row = MessageModel(
                message_id=uuid4(),
                agent_session_id=session.agent_session_id,
                user_id=owner,
                role="user",
                content=safe_text,
                citations_json=[],
                metadata_json={"redacted": True} if safe_text != body.content else {},
                run_id=str(run_id),
                created_at=now,
            )
            self.db.add(user_row)
            await self.db.flush()
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise HTTPException(409, "A reply is already running in this conversation") from None
        except Exception:
            await self.db.rollback()
            raise
        suggestion = await self._memory_proposals.suggest_for_input(
            self._user, prepared, trip_id=trip_id
        )
        response = CompanionRunResponse(
            run_id=run_id,
            trip_id=trip_id,
            destination_id=destination_id,
            agent_session_id=session.agent_session_id,
            status="running",
            steps=[CompanionStepResponse(stage="queued", started_at=now)],
            user_message=ConversationService._to_message_response(user_row),
            memory_suggestion=suggestion,
        )
        record = runs.CompanionRun(
            owner=owner,
            trip_id=trip_id,
            destination_id=destination_id,
            session_id=session.agent_session_id,
            client_turn_id=body.client_turn_id,
            fingerprint=fingerprint,
            response=response,
            touched=monotonic(),
        )
        runs.COMPANION_RUNS[run_id] = record
        language = body.language if body.language != "auto" else detect_language(safe_text)
        record.task = asyncio.create_task(self._execute(record, safe_text, language))
        return response

    async def cancel_run(self, trip_id: UUID, run_id: UUID) -> CompanionRunResponse:
        record = self._owned_run(trip_id, run_id)
        await self._owned_trip(trip_id)
        if record.response.status != "running":
            return record.response
        if record.persisting and record.task is not None and not record.task.done():
            # The answer is being committed; cancelling now could store it next to "stopped".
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

    # ---- background run ----------------------------------------------------------------

    async def _execute(
        self, record: runs.CompanionRun, text: str, language: Literal["vi", "en"]
    ) -> None:
        started = monotonic()

        async def on_stage(stage: CompanionStage, label: str | None) -> None:
            steps = list(record.response.steps)
            last = steps[-1] if steps else None
            if last is not None and (last.stage, last.label) == (stage, label):
                return
            if len(steps) >= runs.MAX_STEPS:
                return
            steps.append(
                CompanionStepResponse(stage=stage, label=label, started_at=datetime.now(UTC))
            )
            record.response = record.response.model_copy(update={"steps": steps})
            record.touched = monotonic()

        events: list[TraceEvent] = []
        try:
            async with asyncio.timeout(self._run_timeout):
                async with self._session_factory() as db:
                    await self._run_turn(db, record, text, language, on_stage, started, events)
        except TimeoutError:
            # A hung provider must not hold the trip (409) and a capacity slot forever.
            await self._flush_trace(record, events)
            await self._fail_turn(record)
        except asyncio.CancelledError:
            await self._flush_trace(record, events)
            raise
        except Exception:
            logger.exception(
                "trip companion run failed", extra={"run_id": str(record.response.run_id)}
            )
            await self._flush_trace(record, events)
            await self._fail_turn(record)

    async def _fail_turn(self, record: runs.CompanionRun) -> None:
        if record.response.status != "running":
            return
        try:
            async with self._session_factory() as db:
                await self._mark_user_message(db, record, "failed")
        except Exception:
            logger.warning("could not mark failed companion turn", exc_info=True)
        self._settle(record, status="failed", error=("provider_unavailable", True))

    async def _flush_trace(self, record: runs.CompanionRun, events: list[TraceEvent]) -> None:
        """Persist buffered trace events even when the run was cancelled or crashed."""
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
            logger.warning("could not persist companion trace events", exc_info=True)

    async def _run_turn(
        self,
        db: AsyncSession,
        record: runs.CompanionRun,
        text: str,
        language: Literal["vi", "en"],
        on_stage: Callable[[CompanionStage, str | None], Awaitable[None]],
        started: float,
        events: list[TraceEvent],
    ) -> None:
        context = AuthenticatedRunContext(
            user_id=record.owner,
            trip_id=record.trip_id,
            destination_id=record.destination_id,
            agent_session_id=record.session_id,
            run_id=record.response.run_id,
            actor="trip_companion",
        )
        await on_stage("reading_trip", None)
        try:
            trip = await self._context_loader(db, context)
        except ToolError:
            await db.rollback()
            await self._mark_user_message(db, record, "failed")
            self._settle(record, status="failed", error=("insufficient_context", False))
            return
        alerts = await ConversationService(db)._get_trip_alerts(
            record.trip_id, record.owner, record.destination_id
        )
        registry = DestinationRegistry()
        timezone = registry.get(record.destination_id).timezone
        poi_names = {
            str(item["poi_id"]): str(item.get("name_vi") or item["poi_id"])
            for item in registry.list_pois(record.destination_id)
        }
        companion_context = build_companion_context(
            trip, now_local=datetime.now(ZoneInfo(timezone)), alerts=alerts, poi_names=poi_names
        )
        session = await self._find_session(db, record.trip_id, record.destination_id)
        summary = load_summary(session.summary if session else None)
        history = await self._history(db, record, summary.through_message_id if summary else None)
        await db.rollback()

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        try:
            runtime = self._runtime_factory(context=context, session=db, trace_sink=buffer)
        except ValueError:
            await self._mark_user_message(db, record, "failed")
            self._settle(record, status="failed", error=("provider_unavailable", False))
            return
        async with self._graph_factory(runtime, registry, db) as graph:
            output = await graph.run(
                CompanionInput(
                    question=text,
                    language=language,
                    context=companion_context,
                    summary=summary,
                    history=history,
                ),
                on_stage,
            )

        duration_ms = int((monotonic() - started) * 1000)
        steps = [step.model_dump(mode="json") for step in record.response.steps]
        assistant_row: MessageModel | None = None
        record.persisting = True
        try:
            session = await self._find_session(db, record.trip_id, record.destination_id, lock=True)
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
                        "steps": steps,
                        "duration_ms": duration_ms,
                        "status": "completed",
                        "actions": [item.model_dump(mode="json") for item in output.actions],
                    },
                    run_id=str(record.response.run_id),
                    created_at=datetime.now(UTC),
                )
                db.add(assistant_row)
            else:
                await self._set_user_metadata(db, record, "failed")
            if session is not None:
                if output.new_summary is not None:
                    session.summary = dump_summary(output.new_summary)
                session.updated_at = datetime.now(UTC)
            sink = self._trace_sink_factory(db, record.owner)
            for event in events:
                await sink(event)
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
                assistant=ConversationService._to_message_response(assistant_row),
                actions=list(output.actions),
            )
        else:
            code: CompanionErrorCode = output.error_code or "generation_failed"
            self._settle(record, status="failed", error=(code, True))

    # ---- helpers -----------------------------------------------------------------------

    async def _owned_trip(self, trip_id: UUID) -> TripStateModel:
        trip = await self._conversation._get_owned_trip(trip_id, self._user.user_id)
        if trip.destination_id is None:
            raise HTTPException(409, "Trip has no destination")
        return trip

    def _owned_run(self, trip_id: UUID, run_id: UUID) -> runs.CompanionRun:
        record = runs.COMPANION_RUNS.get(run_id)
        if (
            record is None
            or record.owner != self._user.user_id
            or record.trip_id != trip_id
            or (
                record.response.status != "running"
                and monotonic() - record.touched > runs.RUN_TTL_SECONDS
            )
        ):
            raise HTTPException(404, "Companion run not found or expired")
        return record

    async def _find_session(
        self, db: AsyncSession, trip_id: UUID, destination_id: str, *, lock: bool = False
    ) -> AgentSessionModel | None:
        stmt = select(AgentSessionModel).where(
            AgentSessionModel.user_id == self._user.user_id,
            AgentSessionModel.trip_id == trip_id,
            AgentSessionModel.destination_id == destination_id,
            AgentSessionModel.kind == "trip_companion",
            AgentSessionModel.status == "active",
        )
        if lock:
            stmt = stmt.with_for_update()
        return (await db.execute(stmt)).scalar_one_or_none()

    async def _page(self, session_id: UUID, cursor: str | None, limit: int) -> MessagePageResponse:
        stmt = select(MessageModel).where(
            MessageModel.agent_session_id == session_id,
            MessageModel.user_id == self._user.user_id,
        )
        if cursor is not None:
            cursor_ts, cursor_id = _decode_cursor(cursor, "messages")
            stmt = stmt.where(
                or_(
                    MessageModel.created_at < cursor_ts,
                    and_(MessageModel.created_at == cursor_ts, MessageModel.message_id < cursor_id),
                )
            )
        stmt = stmt.order_by(MessageModel.created_at.desc(), MessageModel.message_id.desc()).limit(
            limit + 1
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        page = rows[:limit]
        return MessagePageResponse(
            items=[ConversationService._to_message_response(row) for row in page],
            next_cursor=_encode_cursor("messages", page[-1].created_at, page[-1].message_id)
            if len(rows) > limit and page
            else None,
            has_more=len(rows) > limit,
        )

    async def _history(
        self, db: AsyncSession, record: runs.CompanionRun, after_message_id: UUID | None
    ) -> tuple[CompanionTurn, ...]:
        """Recent turns after the compaction watermark, oldest first, without the current turn."""
        stmt = select(MessageModel).where(
            MessageModel.agent_session_id == record.session_id,
            MessageModel.user_id == record.owner,
        )
        if after_message_id is not None:
            watermark = (
                await db.execute(
                    select(MessageModel).where(
                        MessageModel.message_id == after_message_id,
                        MessageModel.user_id == record.owner,
                    )
                )
            ).scalar_one_or_none()
            if watermark is not None:
                stmt = stmt.where(
                    or_(
                        MessageModel.created_at > watermark.created_at,
                        and_(
                            MessageModel.created_at == watermark.created_at,
                            MessageModel.message_id > watermark.message_id,
                        ),
                    )
                )
        rows = list(
            (
                await db.execute(
                    stmt.order_by(
                        MessageModel.created_at.desc(), MessageModel.message_id.desc()
                    ).limit(MAX_HISTORY_TURNS + 1)
                )
            )
            .scalars()
            .all()
        )
        current = record.response.user_message.message_id
        turns = [
            CompanionTurn(row.message_id, row.role, row.content)  # type: ignore[arg-type]
            for row in reversed(rows)
            if row.role in ("user", "assistant") and row.message_id != current
        ]
        return tuple(turns[-MAX_HISTORY_TURNS:])

    async def _set_user_metadata(
        self, db: AsyncSession, record: runs.CompanionRun, run_status: str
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
        self, db: AsyncSession, record: runs.CompanionRun, run_status: str
    ) -> None:
        try:
            await self._set_user_metadata(db, record, run_status)
            await db.commit()
        except Exception:
            await db.rollback()
            logger.warning("could not mark companion user message", exc_info=True)

    @staticmethod
    def _settle(
        record: runs.CompanionRun,
        *,
        status: Literal["completed", "cancelled", "failed"],
        assistant: Any = None,
        actions: list[Any] | None = None,
        error: tuple[CompanionErrorCode, bool] | None = None,
    ) -> None:
        user_message = record.response.user_message
        if status != "completed":
            user_message = user_message.model_copy(
                update={"metadata_json": {**user_message.metadata_json, "run_status": status}}
            )
        record.response = record.response.model_copy(
            update={
                "status": status,
                "assistant_message": assistant,
                "actions": actions or [],
                "user_message": user_message,
                "error": CompanionRunError(code=error[0], retryable=error[1]) if error else None,
            }
        )
        record.touched = monotonic()
