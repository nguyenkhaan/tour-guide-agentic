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
from src.agentic.trace.database_sink import DatabaseTraceSink, write_trace_events
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.trip_companion.compaction import (
    CompanionTurn,
    dump_summary,
    load_summary,
)
from src.agentic.workflows.trip_companion.context import build_companion_context
from src.agentic.workflows.trip_companion.contract import CompanionCitation, CompanionStage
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
from src.modules.itinerary_proposal.itinerary_proposal_service import ItineraryProposalService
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
# Recent user turns searched for a client_turn_id once the in-memory run record is gone.
STORED_TURN_LOOKBACK = 20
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
        self._custom_memory_proposals = memory_proposals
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
                self._view(record)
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
        await self._require_run_session(record)
        return self._view(record)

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
        if previous is not None and await self._run_session(self.db, previous) is None:
            # Its conversation was deleted: the cached turn no longer exists anywhere.
            runs.COMPANION_RUNS.pop(previous.response.run_id, None)
            previous = None
        if previous is not None:
            if previous.fingerprint != fingerprint:
                raise HTTPException(409, "Turn identifier already used for another message")
            return self._view(previous)
        key = (owner, trip_id)
        if runs.RESERVED.get(key) == body.client_turn_id:
            raise HTTPException(409, "A reply is already running in this conversation")
        # Restarted worker or pruned record: the stored user message is the idempotency key.
        stored = await self._stored_turn(trip_id, destination_id, body)
        if stored is not None:
            # The same turn may have been registered, or still be starting, during that await.
            live = runs.find_turn(owner, trip_id, body.client_turn_id)
            if live is not None:
                return self._view(live)
            if runs.RESERVED.get(key) == body.client_turn_id:
                raise HTTPException(409, "A reply is already running in this conversation")
            return stored
        # No await from here to the reservation below: the checks and the reservation are atomic.
        active = runs.active_for(owner)
        if key in runs.RESERVED or any(record.trip_id == trip_id for record in active):
            raise HTTPException(409, "A reply is already running in this conversation")
        if (
            len(active) + runs.reserved_for(owner) + runs.draining_for(owner)
            >= runs.MAX_ACTIVE_RUNS_PER_USER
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
                metadata_json={
                    "client_turn_id": body.client_turn_id,
                    **({"redacted": True} if safe_text != body.content else {}),
                },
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
        response = CompanionRunResponse(
            run_id=run_id,
            trip_id=trip_id,
            destination_id=destination_id,
            agent_session_id=session.agent_session_id,
            status="running",
            steps=[CompanionStepResponse(stage="queued", started_at=now)],
            user_message=ConversationService._to_message_response(user_row),
            memory_suggestion=None,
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
            proposer_jti=self._user.jti,
            prepared_memory=prepared,
        )
        runs.COMPANION_RUNS[run_id] = record
        language = body.language if body.language != "auto" else detect_language(safe_text)
        record.task = asyncio.create_task(self._execute(record, safe_text, language))
        return response

    async def cancel_run(self, trip_id: UUID, run_id: UUID) -> CompanionRunResponse:
        record = self._owned_run(trip_id, run_id)
        await self._owned_trip(trip_id)
        await self._require_run_session(record)
        if record.response.status != "running":
            return self._view(record)
        if record.persisting and record.task is not None and not record.task.done():
            # The answer is being committed; cancelling now could store it next to "stopped".
            await asyncio.wait({record.task}, timeout=5)
            return self._view(record)
        if record.task is not None and not record.task.done():
            record.task.cancel()
            await asyncio.wait({record.task}, timeout=3)
        if record.response.status != "running":
            return self._view(record)
        await self._mark_user_message(self.db, record, "cancelled")
        self._settle(record, status="cancelled")
        return self._view(record)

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
        session = await self._run_session(db, record)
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

        if output.update_intent is not None:
            await on_stage("preparing_preview", None)
            answer, proposal = await ItineraryProposalService(db).prepare_chat_update(
                self._user,
                record.session_id,
                trip_id=record.trip_id,
                base_version=trip.version,
                destination_id=record.destination_id,
                content=text,
                intent=output.update_intent,
                language=language,
            )
            output = output.model_copy(update={"answer": answer, "itinerary_proposal": proposal})

        duration_ms = int((monotonic() - started) * 1000)
        steps = [step.model_dump(mode="json") for step in record.response.steps]
        assistant_row: MessageModel | None = None
        record.persisting = True
        try:
            # The run's own session, not "the active one": an archive/restore during the run
            # must not split the answer and the summary across two conversations.
            session = await self._run_session(db, record, lock=True)
            if session is None:
                # Deleted mid-run: its messages are gone, so there is nothing to attach to.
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
                        "steps": steps,
                        "duration_ms": duration_ms,
                        "status": "completed",
                        "actions": [item.model_dump(mode="json") for item in output.actions],
                    },
                    run_id=str(record.response.run_id),
                    created_at=datetime.now(UTC),
                )
                if output.itinerary_proposal is not None:
                    issued = await db.get(MessageModel, output.itinerary_proposal.proposal_id)
                    if issued is None:
                        raise ValueError("Issued proposal message missing")
                    issued.run_id = str(record.response.run_id)
                    issued.metadata_json = {**issued.metadata_json, **assistant_row.metadata_json}
                    assistant_row = issued
                else:
                    db.add(assistant_row)
            else:
                await self._set_user_metadata(db, record, "failed")
            if output.new_summary is not None:
                session.summary = dump_summary(output.new_summary)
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
            assistant_msg_dto = ConversationService._to_message_response(assistant_row)
            suggestion = await self._suggest_memory_after_answer(db, record)
            self._settle(
                record,
                status="completed",
                assistant=assistant_msg_dto,
                actions=list(output.actions),
                memory_suggestion=suggestion,
            )
        else:
            code: CompanionErrorCode = output.error_code or "generation_failed"
            self._settle(record, status="failed", error=(code, True))

    async def _suggest_memory_after_answer(
        self, db: AsyncSession, record: runs.CompanionRun
    ) -> Any:
        prepared = record.prepared_memory
        record.prepared_memory = None
        if prepared is None:
            return None
        try:
            service = self._custom_memory_proposals or MemoryProposalService(MemoryService(db))
            return await service.suggest_for_input(self._user, prepared, trip_id=record.trip_id)
        except Exception:
            logger.warning("memory suggestion failed after companion answer", exc_info=True)
            return None

    # ---- helpers -----------------------------------------------------------------------

    async def _owned_trip(self, trip_id: UUID) -> TripStateModel:
        trip = await self._conversation._get_owned_trip(trip_id, self._user.user_id)
        if trip.expires_at is not None and trip.expires_at <= datetime.now(UTC):
            # Past retention the trip is gone for every API, the companion included.
            raise HTTPException(404, "Trip not found")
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

    def _view(self, record: runs.CompanionRun) -> CompanionRunResponse:
        """The cached response, minus a memory suggestion the caller can no longer act on.

        Proposals are created only after the answer completes, bound to the login session (jti)
        that created them, and expire or disappear once confirmed/declined.
        """
        response = record.response
        suggestion = response.memory_suggestion
        if response.status != "completed":
            if suggestion is not None:
                return response.model_copy(update={"memory_suggestion": None})
            return response
        if suggestion is None or suggestion.status != "proposed":
            return response
        now = (
            self._memory_proposals.clock()
            if callable(getattr(self._memory_proposals, "clock", None))
            else datetime.now(UTC)
        )
        if record.proposer_jti != self._user.jti or any(
            item.confirmation_expires_at <= now for item in suggestion.proposals
        ):
            return response.model_copy(update={"memory_suggestion": None})
        if hasattr(self._memory_proposals, "filter_active_suggestion") and all(
            isinstance(getattr(item, "proposal_id", None), UUID) for item in suggestion.proposals
        ):
            filtered = self._memory_proposals.filter_active_suggestion(self._user, suggestion)
            if filtered is not suggestion:
                return response.model_copy(update={"memory_suggestion": filtered})
        return response

    async def _require_run_session(self, record: runs.CompanionRun) -> None:
        if await self._run_session(self.db, record) is None:
            raise HTTPException(404, "Companion run not found or expired")

    async def _stored_turn(
        self, trip_id: UUID, destination_id: str, body: CompanionRunRequest
    ) -> CompanionRunResponse | None:
        """Rebuild the outcome of a turn already stored under this client_turn_id."""
        session = await self._find_session(self.db, trip_id, destination_id)
        if session is None:
            return None
        recent = (
            (
                await self.db.execute(
                    select(MessageModel)
                    .where(
                        MessageModel.agent_session_id == session.agent_session_id,
                        MessageModel.user_id == self._user.user_id,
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
        prepared = prepare_memory_input(body.content, destination_id, redact=redact_sensitive_text)
        if user_row.content != (prepared.safe_text or PRIVATE_INPUT_PLACEHOLDER):
            raise HTTPException(409, "Turn identifier already used for another message")
        assistant_row = (
            await self.db.execute(
                select(MessageModel).where(
                    MessageModel.agent_session_id == session.agent_session_id,
                    MessageModel.user_id == self._user.user_id,
                    MessageModel.role == "assistant",
                    MessageModel.run_id == user_row.run_id,
                )
            )
        ).scalar_one_or_none()
        run_status = (user_row.metadata_json or {}).get("run_status")
        status: Literal["completed", "cancelled", "failed"]
        error: CompanionRunError | None = None
        if assistant_row is not None:
            status = "completed"
        elif run_status == "cancelled":
            status = "cancelled"
        else:
            # Failed, or lost with a restarted worker before it settled.
            status = "failed"
            code: CompanionErrorCode = (
                "provider_unavailable" if run_status == "failed" else "interrupted"
            )
            error = CompanionRunError(code=code, retryable=True)
        steps = (assistant_row.metadata_json or {}).get("steps", []) if assistant_row else []
        return CompanionRunResponse(
            run_id=UUID(user_row.run_id),
            trip_id=trip_id,
            destination_id=destination_id,
            agent_session_id=session.agent_session_id,
            status=status,
            steps=steps,
            citations=[
                CompanionCitation.model_validate(item) for item in assistant_row.citations_json
            ]
            if assistant_row is not None
            else [],
            user_message=ConversationService._to_message_response(user_row),
            assistant_message=ConversationService._to_message_response(assistant_row)
            if assistant_row is not None
            else None,
            error=error,
        )

    async def _run_session(
        self, db: AsyncSession, record: runs.CompanionRun, *, lock: bool = False
    ) -> AgentSessionModel | None:
        stmt = select(AgentSessionModel).where(
            AgentSessionModel.agent_session_id == record.session_id,
            AgentSessionModel.user_id == record.owner,
            AgentSessionModel.trip_id == record.trip_id,
            AgentSessionModel.destination_id == record.destination_id,
            AgentSessionModel.kind == "trip_companion",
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
        """Every turn after the compaction watermark, oldest first, without the current turn.

        Nothing is dropped here: the graph folds turns beyond MAX_UNSUMMARISED_TURNS into the
        summary, so an unsummarised turn never silently leaves the agent's context.
        """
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
                    stmt.order_by(MessageModel.created_at.asc(), MessageModel.message_id.asc())
                )
            )
            .scalars()
            .all()
        )
        current = record.response.user_message.message_id
        return tuple(
            CompanionTurn(row.message_id, row.role, row.content)  # type: ignore[arg-type]
            for row in rows
            if row.role in ("user", "assistant") and row.message_id != current
        )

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
        memory_suggestion: Any = None,
        error: tuple[CompanionErrorCode, bool] | None = None,
    ) -> None:
        record.prepared_memory = None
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
                "citations": [
                    CompanionCitation.model_validate(item) for item in assistant.citations_json
                ]
                if assistant is not None
                else [],
                "user_message": user_message,
                "memory_suggestion": memory_suggestion if status == "completed" else None,
                "error": CompanionRunError(code=error[0], retryable=error[1]) if error else None,
            }
        )
        record.touched = monotonic()
