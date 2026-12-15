"""Server-controlled session, trip selection, and async run service for general travel chat (D-29).

Ownership comes strictly from the validated JWT subject. Privacy redaction runs via
`prepare_memory_input` + `redact_sensitive_text` before any model call, history persistence,
or trace recording. Background runs use their own AsyncSession via `session_factory` so no
request transaction stays open across model/tool execution.
"""

import asyncio
import hashlib
import inspect
import json
import logging
import re
import unicodedata
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import monotonic
from typing import Any, Literal, Protocol
from uuid import UUID, uuid4

from fastapi import HTTPException
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime, create_agent_runtime
from src.agentic.tools.get_trip_context.tool import GetTripContextTool
from src.agentic.tools.get_user_preferences.tool import GetUserPreferencesTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.database_sink import DatabaseTraceSink, write_trace_events
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.assistant_chat.contract import (
    AssistantCitation,
    AssistantOutcome,
    AssistantRunRequest,
    AssistantStage,
    AssistantTurnResult,
    TripChoice,
    TripChoicePage,
)
from src.agentic.workflows.narration.graph import NO_ANSWER
from src.agentic.workflows.plan_chat.contract import PlanIntakeState
from src.agentic.workflows.plan_chat.graph import run_plan_intake
from src.agentic.workflows.plan_chat.merge import draft_is_active
from src.agentic.workflows.plan_chat.nodes import pending_question_for, proposal_profile
from src.db import get_sessionmaker
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.models.trip_states import TripStateModel
from src.modules.assistant_chat.assistant_chat_dto import (
    AssistantErrorCode,
    AssistantRunError,
    AssistantRunResponse,
    AssistantSessionStateResponse,
    AssistantStepResponse,
)
from src.modules.conversation.agent_session_dto import AgentSessionResponse
from src.modules.conversation.conversation_service import (
    ConversationService,
    redact_sensitive_text,
)
from src.modules.itinerary_proposal.itinerary_proposal_service import ItineraryProposalService
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import (
    PRIVATE_INPUT_PLACEHOLDER,
    MemoryProposalService,
    PreparedMemoryInput,
    prepare_memory_input,
)
from src.modules.trip.trip_dto import PrepareItineraryRequest
from src.modules.trip.trip_planning_service import TripPlanningService
from src.modules.trip.trip_service import TripChoiceSummary, TripService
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
HISTORY_SCAN_LIMIT = HISTORY_MESSAGE_LIMIT * 4
# Earlier answers only give conversational context; long ones slow every later model call.
HISTORY_ANSWER_CHARS = 600
PENDING_SELECTION_TTL = timedelta(minutes=30)
DEFAULT_TRIP_CHOICE_LIMIT = 5
MAX_TRIP_CHOICE_LIMIT = 20

_VI_CHARS = re.compile(
    r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]",
    re.IGNORECASE,
)
_ONLY_REDACTED = re.compile(r"^(?:\[REDACTED\]|[\s.,;:!?\-_()\"'])*$")

# One reply replaces the former ack + separate "not used / not saved" suggestion row.
_SAFE_PRIVACY_ACK_VI = (
    "Mình không lưu thông tin sức khỏe hay cá nhân trong tin nhắn này. "
    "Nếu muốn mình lưu ý khi tư vấn, bạn có thể nói ngắn gọn, ví dụ “dị ứng đậu phộng” "
    "hoặc “không leo được cầu thang”."
)
_SAFE_PRIVACY_ACK_EN = (
    "I didn't keep the health or personal details in this message. "
    "If you want me to consider them, say it briefly, e.g. “peanut allergy” or “can't climb stairs”."
)
_SAFE_PRIVACY_CONSENT_VI = "Mình chưa lưu thông tin này. Bạn có thể chọn lưu bên dưới để mình lưu ý trong các lần tư vấn sau."
_SAFE_PRIVACY_CONSENT_EN = (
    "I haven't saved this yet. You can choose to save it below so I can consider it next time."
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
    user: AuthenticatedUser | None = None
    proposer_jti: str | None = None
    prepared_memory: PreparedMemoryInput | None = None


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


def _clip_history(text: str) -> str:
    return text if len(text) <= HISTORY_ANSWER_CHARS else f"{text[:HISTORY_ANSWER_CHARS].rstrip()}…"


def _is_fully_redacted(safe_text: str) -> bool:
    stripped = safe_text.strip()
    return not stripped or bool(_ONLY_REDACTED.fullmatch(stripped))


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn").lower().strip()


def _matching_destination_ids(registry: DestinationRegistry, query: str) -> list[str]:
    needle = _fold(query)
    if not needle:
        return []
    matched: list[str] = []
    for city in registry.catalog():
        candidates = (_fold(city.destination_id), _fold(city.name_vi), _fold(city.name_en))
        if any(needle in cand or cand in needle for cand in candidates if cand):
            matched.append(city.destination_id)
    return matched


def _load_session_state(raw_summary: str | None) -> dict[str, Any]:
    if not raw_summary:
        return {"v": 1}
    try:
        parsed = json.loads(raw_summary)
    except ValueError:
        return {"v": 1}
    if not isinstance(parsed, dict):
        return {"v": 1}
    return dict(parsed)


def _dump_session_state(state: dict[str, Any]) -> str:
    payload = {**state, "v": 1}
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _to_trip_choice(summary: TripChoiceSummary) -> TripChoice:
    return TripChoice(
        trip_id=summary.trip_id,
        title=summary.title,
        destination_id=summary.destination_id,
        start_date=summary.start_date,
        end_date=summary.end_date,
    )


def _trip_choice_from_row(row: TripStateModel) -> TripChoice:
    return TripChoice(
        trip_id=row.trip_id,
        title=row.title,
        destination_id=str(row.destination_id),
        start_date=row.start_date,
        end_date=row.end_date,
    )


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
TripSearcher = Callable[..., Awaitable[tuple[list[TripChoiceSummary], str | None]]]
TripVerifier = Callable[[AsyncSession, str, UUID], Awaitable[TripStateModel | None]]
TripContextLoader = Callable[[AsyncSession, str, UUID, str], Awaitable[dict[str, Any] | None]]


@asynccontextmanager
async def _default_session() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


async def _default_verify_trip(
    db: AsyncSession, user_id: str, trip_id: UUID
) -> TripStateModel | None:
    enabled = tuple(item.destination_id for item in DestinationRegistry().catalog())
    if not enabled:
        return None
    stmt = select(TripStateModel).where(
        TripStateModel.trip_id == trip_id,
        TripStateModel.user_id == user_id,
        TripStateModel.deleted_at.is_(None),
        TripStateModel.expires_at > func.now(),
        TripStateModel.destination_id.in_(enabled),
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def _default_load_trip_context(
    db: AsyncSession, user_id: str, trip_id: UUID, destination_id: str
) -> dict[str, Any] | None:
    context = AuthenticatedRunContext(
        user_id=user_id,
        trip_id=trip_id,
        destination_id=destination_id,
        agent_session_id=None,
        run_id=uuid4(),
        actor="assistant_chat",
    )
    try:
        output = await GetTripContextTool(db)(context)
    except ToolError:
        return None
    return output.model_dump(mode="json")


class AssistantChatService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        memory_proposals: MemoryProposalService | None = None,
        session_factory: SessionFactory | None = None,
        graph_factory: GraphFactory | None = None,
        runtime_factory: RuntimeFactory | None = None,
        trace_sink_factory: TraceSinkFactory | None = None,
        trip_searcher: TripSearcher | None = None,
        trip_verifier: TripVerifier | None = None,
        trip_context_loader: TripContextLoader | None = None,
        run_timeout_seconds: float = RUN_TIMEOUT_SECONDS,
    ) -> None:
        self.db = db
        self._custom_memory_proposals = memory_proposals
        self._memory_proposals = memory_proposals or MemoryProposalService(MemoryService(db))
        self._session_factory = session_factory or _default_session
        self._graph_factory = graph_factory
        self._runtime_factory = runtime_factory or create_agent_runtime
        self._trace_sink_factory: TraceSinkFactory = trace_sink_factory or DatabaseTraceSink
        self._trip_searcher = trip_searcher
        self._trip_verifier = trip_verifier or _default_verify_trip
        self._trip_context_loader = trip_context_loader or _default_load_trip_context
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

    # ---- owner-scoped trip search & selection (Task 8) ---------------------------------

    async def _search_choices(
        self,
        db: AsyncSession,
        user_id: str,
        *,
        query: str,
        cursor: str | None,
        limit: int,
        registry: DestinationRegistry,
    ) -> tuple[list[TripChoiceSummary], str | None]:
        enabled_ids = tuple(item.destination_id for item in registry.catalog())
        if self._trip_searcher is not None:
            return await self._trip_searcher(
                user_id,
                enabled_destination_ids=enabled_ids,
                query=query,
                cursor=cursor,
                limit=limit,
            )
        matched_dests = _matching_destination_ids(registry, query)
        return await TripService(db).search_trip_choices(
            user_id,
            enabled_destination_ids=enabled_ids,
            query=query,
            cursor=cursor,
            limit=limit,
            matching_destination_ids=matched_dests,
        )

    async def find_trip_choices(
        self,
        user: AuthenticatedUser,
        session_id: UUID,
        query: str = "",
        *,
        cursor: str | None = None,
        limit: int = DEFAULT_TRIP_CHOICE_LIMIT,
    ) -> TripChoicePage:
        """Paginated owner + enabled-destination trip summary search (never loads trip details)."""
        bounded_limit = max(1, min(limit, MAX_TRIP_CHOICE_LIMIT))
        registry = DestinationRegistry()
        now = datetime.now(UTC)
        try:
            session = await self._require_session(self.db, user.user_id, session_id, lock=True)
            summaries, next_cursor = await self._search_choices(
                self.db,
                user.user_id,
                query=query,
                cursor=cursor,
                limit=bounded_limit,
                registry=registry,
            )
            enabled_set = frozenset(item.destination_id for item in registry.catalog())
            items = [
                _to_trip_choice(summary)
                for summary in summaries
                if summary.destination_id in enabled_set
            ]

            state = _load_session_state(session.summary)
            existing_pending = state.get("pending_selection")
            reuse_turn_id: UUID | None = None
            accumulated_ids: list[str] = []
            if (
                cursor is not None
                and isinstance(existing_pending, dict)
                and isinstance(existing_pending.get("selection_turn_id"), str)
                and isinstance(existing_pending.get("expires_at"), str)
            ):
                try:
                    expires = datetime.fromisoformat(existing_pending["expires_at"])
                    if expires > now:
                        reuse_turn_id = UUID(existing_pending["selection_turn_id"])
                        accumulated_ids = [
                            str(tid) for tid in existing_pending.get("trip_ids", []) if tid
                        ]
                except ValueError:
                    reuse_turn_id = None

            selection_turn_id = reuse_turn_id or uuid4()
            merged_ids = list(
                dict.fromkeys([*accumulated_ids, *(str(item.trip_id) for item in items)])
            )
            state["pending_selection"] = {
                "selection_turn_id": str(selection_turn_id),
                "query": query.strip()[:120],
                "trip_ids": merged_ids,
                "issued_at": now.isoformat(),
                "expires_at": (now + PENDING_SELECTION_TTL).isoformat(),
            }
            session.summary = _dump_session_state(state)
            session.updated_at = now
            await self.db.flush()
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise

        return TripChoicePage(
            items=items,
            cursor=next_cursor,
            selection_turn_id=selection_turn_id,
        )

    async def select_trip(
        self,
        user: AuthenticatedUser,
        session_id: UUID,
        selection_turn_id: UUID,
        trip_id: UUID,
    ) -> AgentSessionResponse:
        """Bind a server-verified trip selection in session metadata without pinning trip_id."""
        now = datetime.now(UTC)
        enabled_set = frozenset(item.destination_id for item in DestinationRegistry().catalog())
        try:
            session = await self._require_session(self.db, user.user_id, session_id, lock=True)
            state = _load_session_state(session.summary)
            pending = state.get("pending_selection")
            if not isinstance(pending, dict):
                raise HTTPException(
                    409, "Trip selection is stale or expired. Please search and select again."
                )

            pending_turn = pending.get("selection_turn_id")
            pending_expires = pending.get("expires_at")
            pending_ids = pending.get("trip_ids")
            expired = True
            if isinstance(pending_expires, str):
                try:
                    expired = datetime.fromisoformat(pending_expires) <= now
                except ValueError:
                    expired = True
            if (
                expired
                or pending_turn != str(selection_turn_id)
                or not isinstance(pending_ids, list)
                or str(trip_id) not in pending_ids
            ):
                raise HTTPException(
                    409, "Trip selection is stale or invalid. Please search and select again."
                )

            # Re-verify owner, active status, expiry, and enabled destination against DB.
            trip_row = await self._trip_verifier(self.db, user.user_id, trip_id)
            if (
                trip_row is None
                or trip_row.user_id != user.user_id
                or trip_row.deleted_at is not None
                or (trip_row.expires_at is not None and trip_row.expires_at <= now)
                or trip_row.destination_id not in enabled_set
            ):
                state.pop("pending_selection", None)
                session.summary = _dump_session_state(state)
                await self.db.commit()
                raise HTTPException(
                    409, "Selected trip is no longer available. Please choose another trip."
                )

            choice = _trip_choice_from_row(trip_row)
            state["selected_trip"] = {
                **choice.model_dump(mode="json"),
                "version": trip_row.version,
                "selected_at": now.isoformat(),
            }
            state.pop("pending_selection", None)
            session.summary = _dump_session_state(state)
            # Invariant: assistant_chat session row stays unpinned (trip_id=None, destination_id=None).
            session.trip_id = None
            session.destination_id = None
            session.updated_at = now
            await self.db.flush()
            await self.db.commit()
        except HTTPException:
            raise
        except Exception:
            await self.db.rollback()
            raise

        return ConversationService._to_session_response(session)

    # ---- runs --------------------------------------------------------------------------

    async def get_session_state(
        self, user: AuthenticatedUser, session_id: UUID
    ) -> AssistantSessionStateResponse:
        session = await self._require_session(self.db, user.user_id, session_id)
        selected = _load_session_state(session.summary).get("selected_trip")
        choice = None
        if isinstance(selected, dict):
            try:
                trip_id = UUID(str(selected.get("trip_id")))
            except ValueError:
                trip_id = None
            if trip_id is not None:
                trip = await self._trip_verifier(self.db, user.user_id, trip_id)
                if (
                    trip is not None
                    and trip.user_id == user.user_id
                    and trip.deleted_at is None
                    and (trip.expires_at is None or trip.expires_at > datetime.now(UTC))
                    and trip.destination_id
                    in {item.destination_id for item in DestinationRegistry().catalog()}
                ):
                    choice = _trip_choice_from_row(trip)
        active = next(
            (
                record
                for record in ASSISTANT_RUNS.values()
                if record.owner == user.user_id
                and record.session_id == session_id
                and record.response.status == "running"
            ),
            None,
        )
        return AssistantSessionStateResponse(
            agent_session_id=session_id,
            selected_trip=choice,
            active_run=self._view(user, active) if active is not None else None,
        )

    async def get_run(
        self, user: AuthenticatedUser, session_id: UUID, run_id: UUID
    ) -> AssistantRunResponse:
        record = self._owned_run(user.user_id, session_id, run_id)
        await self._require_session(self.db, user.user_id, session_id)
        return self._view(user, record)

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
            return self._view(user, previous)

        key = (owner, session_id)
        if RESERVED.get(key) == body.client_turn_id:
            raise HTTPException(409, "A reply is already running in this conversation")

        stored = await self._stored_turn(owner, session_id, body, fingerprint)
        if stored is not None:
            live = _find_turn(owner, session_id, body.client_turn_id)
            if live is not None:
                return self._view(user, live)
            if RESERVED.get(key) == body.client_turn_id:
                raise HTTPException(409, "A reply is already running in this conversation")
            return stored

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
            return await self._start_reserved(owner, session_id, body, fingerprint, user)
        finally:
            RESERVED.pop(key, None)

    async def _start_reserved(
        self,
        owner: str,
        session_id: UUID,
        body: AssistantRunRequest,
        fingerprint: str,
        user: AuthenticatedUser,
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

        selected_trip_uuid: UUID | None = None
        try:
            session = await self._require_session(self.db, owner, session_id, lock=True)
            session_state = _load_session_state(session.summary)
            selected_meta = session_state.get("selected_trip")
            if isinstance(selected_meta, dict) and isinstance(selected_meta.get("trip_id"), str):
                user_metadata["context_trip_id"] = selected_meta["trip_id"]
                try:
                    selected_trip_uuid = UUID(selected_meta["trip_id"])
                except ValueError:
                    selected_trip_uuid = None
                selected_dest = selected_meta.get("destination_id")
                if isinstance(selected_dest, str) and selected_dest:
                    prepared = prepare_memory_input(
                        body.content, selected_dest, redact=redact_sensitive_text
                    )
                    fully_redacted = _is_fully_redacted(prepared.safe_text)
                    safe_text = (
                        PRIVATE_INPUT_PLACEHOLDER if fully_redacted else prepared.safe_text.strip()
                    )
                    if prepared.redacted or safe_text != body.content:
                        user_metadata["redacted"] = True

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

            if fully_redacted:
                if prepared.candidates:
                    ack_text = (
                        _SAFE_PRIVACY_CONSENT_EN if language == "en" else _SAFE_PRIVACY_CONSENT_VI
                    )
                else:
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
                user_msg_dto = ConversationService._to_message_response(user_row)
                assistant_msg_dto = ConversationService._to_message_response(assistant_row)
                await self.db.commit()
                suggestion = await self._suggest_memory_after_answer(
                    self.db, user, prepared, trip_id=selected_trip_uuid
                )
                if suggestion is not None and not suggestion.proposals:
                    # The ack above already explains this; a second notice only repeats it.
                    suggestion = None
                response = AssistantRunResponse(
                    run_id=run_id,
                    agent_session_id=session_id,
                    status="completed",
                    outcome="clarification",
                    destination_id=None,
                    steps=ack_steps,
                    user_message=user_msg_dto,
                    assistant_message=assistant_msg_dto,
                    citations=[],
                    memory_suggestion=suggestion,
                )
                ASSISTANT_RUNS[run_id] = AssistantRunRecord(
                    owner=owner,
                    session_id=session_id,
                    client_turn_id=body.client_turn_id,
                    fingerprint=fingerprint,
                    response=response,
                    touched=monotonic(),
                    user=user,
                    proposer_jti=user.jti,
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
            user=user,
            owner=owner,
            session_id=session_id,
            client_turn_id=body.client_turn_id,
            fingerprint=fingerprint,
            response=response,
            touched=monotonic(),
            proposer_jti=user.jti,
            prepared_memory=prepared,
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
            return self._view(user, record)
        if record.persisting and record.task is not None and not record.task.done():
            await asyncio.wait({record.task}, timeout=5)
            return self._view(user, record)
        if record.task is not None and not record.task.done():
            record.task.cancel()
            await asyncio.wait({record.task}, timeout=3)
        if record.response.status != "running":
            return self._view(user, record)
        await self._mark_user_message(self.db, record, "cancelled")
        self._settle(record, status="cancelled")
        return self._view(user, record)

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

        registry = DestinationRegistry()
        enabled_set = frozenset(item.destination_id for item in registry.catalog())
        session_row = await self._find_session(db, record.owner, record.session_id)
        session_state = _load_session_state(session_row.summary if session_row else None)

        active_trip_id: str | None = None
        selected_trip_context: dict[str, Any] | None = None
        selected_trip_cleared = False
        selected_meta = session_state.get("selected_trip")
        if isinstance(selected_meta, dict) and isinstance(selected_meta.get("trip_id"), str):
            try:
                candidate_trip_id = UUID(selected_meta["trip_id"])
            except ValueError:
                candidate_trip_id = None
            if candidate_trip_id is not None:
                verified_trip = await self._trip_verifier(db, record.owner, candidate_trip_id)
                now = datetime.now(UTC)
                if (
                    verified_trip is not None
                    and verified_trip.user_id == record.owner
                    and verified_trip.deleted_at is None
                    and (verified_trip.expires_at is None or verified_trip.expires_at > now)
                    and verified_trip.destination_id in enabled_set
                ):
                    active_trip_id = str(verified_trip.trip_id)
                    selected_trip_context = await self._trip_context_loader(
                        db,
                        record.owner,
                        verified_trip.trip_id,
                        str(verified_trip.destination_id),
                    )
                else:
                    selected_trip_cleared = True

        history = await self._history(db, record, current_trip_id=active_trip_id)
        await db.rollback()

        loaded_trip_snapshots: dict[UUID, dict[str, Any]] = {}
        pending_selection_update: dict[str, Any] | None = None

        async def graph_trip_finder(query: str) -> TripChoicePage:
            nonlocal pending_selection_update
            summaries, next_cursor = await self._search_choices(
                db,
                record.owner,
                query=query,
                cursor=None,
                limit=DEFAULT_TRIP_CHOICE_LIMIT,
                registry=registry,
            )
            items = [
                _to_trip_choice(summary)
                for summary in summaries
                if summary.destination_id in enabled_set
            ]
            turn_id = uuid4()
            now = datetime.now(UTC)
            if len(items) > 1 or next_cursor is not None:
                pending_selection_update = {
                    "selection_turn_id": str(turn_id),
                    "query": query.strip()[:120],
                    "trip_ids": [str(item.trip_id) for item in items],
                    "issued_at": now.isoformat(),
                    "expires_at": (now + PENDING_SELECTION_TTL).isoformat(),
                }
            return TripChoicePage(items=items, cursor=next_cursor, selection_turn_id=turn_id)

        async def graph_trip_loader(trip_id: UUID, destination_id: str) -> dict[str, Any] | None:
            if destination_id not in enabled_set:
                return None
            loaded = await self._trip_context_loader(db, record.owner, trip_id, destination_id)
            if loaded is not None:
                loaded_trip_snapshots[trip_id] = loaded
            return loaded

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

        async with self._graph_factory(runtime, registry, db) as graph:
            run_kwargs: dict[str, Any] = {
                "history": history,
                "on_stage": on_stage,
                "language": language,
            }
            params = inspect.signature(graph.run).parameters
            raw_intake = session_state.get("create_intake")
            if raw_intake and "pending_plan_question" in params:
                intake_state = PlanIntakeState.model_validate(raw_intake)
                if draft_is_active(intake_state, datetime.now(UTC)):
                    run_kwargs["pending_plan_question"] = pending_question_for(
                        intake_state, registry, language
                    )
            if "selected_trip_context" in params:
                run_kwargs["selected_trip_context"] = selected_trip_context
            if "trip_finder" in params:
                run_kwargs["trip_finder"] = graph_trip_finder
            if "trip_context_loader" in params:
                run_kwargs["trip_context_loader"] = graph_trip_loader
            output = await graph.run(safe_request, **run_kwargs)

        pending_intake = None
        processed_intake = output.outcome == "planning"
        if processed_intake:
            await on_stage("preparing_preview", None)
            output, pending_intake = await self._prepare_create_preview(
                db,
                runtime,
                record,
                safe_request.content,
                language,
                history,
                session_state.get("create_intake"),
            )

        if output.outcome == "itinerary_update":
            await on_stage("preparing_preview", None)
            target_id = (
                output.selected_trip.trip_id
                if output.selected_trip
                else (UUID(active_trip_id) if active_trip_id else None)
            )
            snapshot = selected_trip_context
            if output.selected_trip is not None:
                snapshot = loaded_trip_snapshots.get(output.selected_trip.trip_id)
            if record.user is None or output.update_intent is None:
                output = output.model_copy(
                    update={
                        "answer": "Vui lòng mô tả rõ phần lịch trình cần sửa.",
                        "itinerary_proposal": None,
                    }
                )
            else:
                answer, proposal = await ItineraryProposalService(db).prepare_chat_update(
                    record.user,
                    record.session_id,
                    trip_id=target_id,
                    base_version=snapshot.get("version") if snapshot else None,
                    destination_id=snapshot.get("destination_id") if snapshot else None,
                    content=safe_request.content,
                    intent=output.update_intent,
                    language=language,
                )
                output = output.model_copy(
                    update={"answer": answer, "itinerary_proposal": proposal}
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

            updated_state = _load_session_state(session.summary)
            state_changed = False
            if processed_intake:
                if pending_intake is None:
                    updated_state.pop("create_intake", None)
                else:
                    updated_state["create_intake"] = pending_intake.model_dump(mode="json")
                state_changed = True
            if selected_trip_cleared:
                updated_state.pop("selected_trip", None)
                state_changed = True
            if pending_selection_update is not None and output.trip_choices is not None:
                updated_state["pending_selection"] = pending_selection_update
                state_changed = True
            if output.selected_trip is not None:
                updated_state["selected_trip"] = {
                    **output.selected_trip.model_dump(mode="json"),
                    "selected_at": datetime.now(UTC).isoformat(),
                }
                updated_state.pop("pending_selection", None)
                active_trip_id = str(output.selected_trip.trip_id)
                state_changed = True
            if state_changed:
                session.summary = _dump_session_state(updated_state)
                session.trip_id = None
                session.destination_id = None

            if output.status == "completed" and output.answer:
                assistant_meta: dict[str, Any] = {
                    "run_id": str(record.response.run_id),
                    "outcome": output.outcome,
                    "destination_id": output.destination_id,
                    "steps": steps,
                    "duration_ms": duration_ms,
                    "status": "completed",
                    "poi_ids": list(output.poi_ids),
                    "insufficient_evidence": output.insufficient_evidence,
                }
                if active_trip_id is not None:
                    assistant_meta["context_trip_id"] = active_trip_id
                if output.trip_choices is not None:
                    assistant_meta["trip_choices"] = output.trip_choices.model_dump(mode="json")
                if output.selected_trip is not None:
                    assistant_meta["selected_trip"] = output.selected_trip.model_dump(mode="json")

                assistant_row = MessageModel(
                    message_id=uuid4(),
                    agent_session_id=record.session_id,
                    user_id=record.owner,
                    role="assistant",
                    content=output.answer,
                    citations_json=[item.model_dump(mode="json") for item in output.citations],
                    metadata_json=assistant_meta,
                    run_id=str(record.response.run_id),
                    created_at=datetime.now(UTC),
                )
                if output.itinerary_proposal is not None:
                    issued = await db.get(MessageModel, output.itinerary_proposal.proposal_id)
                    if issued is None:
                        raise ValueError("Issued proposal message missing")
                    issued.run_id = str(record.response.run_id)
                    issued.metadata_json = {**issued.metadata_json, **assistant_meta}
                    assistant_row = issued
                else:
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
            assistant_msg_dto = ConversationService._to_message_response(assistant_row)
            active_trip_uuid: UUID | None = None
            if active_trip_id is not None:
                try:
                    active_trip_uuid = UUID(active_trip_id)
                except ValueError:
                    active_trip_uuid = None
            prepared = record.prepared_memory
            record.prepared_memory = None
            suggestion = (
                await self._suggest_memory_after_answer(
                    db, record.user, prepared, trip_id=active_trip_uuid
                )
                if record.user is not None
                else None
            )
            self._settle(
                record,
                status="completed",
                outcome=output.outcome,
                destination_id=output.destination_id,
                assistant=assistant_msg_dto,
                citations=list(output.citations),
                trip_choices=output.trip_choices,
                selected_trip=output.selected_trip,
                memory_suggestion=suggestion,
            )
        else:
            code: AssistantErrorCode = output.error_code or "generation_failed"
            self._settle(record, status="failed", error=(code, True))

    async def _suggest_memory_after_answer(
        self,
        db: AsyncSession,
        user: AuthenticatedUser,
        prepared: PreparedMemoryInput | None,
        *,
        trip_id: UUID | None = None,
    ) -> Any:
        if prepared is None:
            return None
        try:
            service = self._custom_memory_proposals or MemoryProposalService(MemoryService(db))
            return await service.suggest_for_input(user, prepared, trip_id=trip_id)
        except Exception:
            logger.warning("memory suggestion failed after assistant answer", exc_info=True)
            return None

    def _view(self, user: AuthenticatedUser, record: AssistantRunRecord) -> AssistantRunResponse:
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
        if record.proposer_jti != user.jti or any(
            item.confirmation_expires_at <= now for item in suggestion.proposals
        ):
            return response.model_copy(update={"memory_suggestion": None})
        if hasattr(self._memory_proposals, "filter_active_suggestion") and all(
            isinstance(getattr(item, "proposal_id", None), UUID) for item in suggestion.proposals
        ):
            filtered = self._memory_proposals.filter_active_suggestion(user, suggestion)
            if filtered is not suggestion:
                return response.model_copy(update={"memory_suggestion": filtered})
        return response

    async def _prepare_create_preview(
        self,
        db: AsyncSession,
        runtime: AgentRuntime,
        record: AssistantRunRecord,
        content: str,
        language: Literal["vi", "en"],
        history: tuple[BaseMessage, ...],
        raw_state: dict[str, Any] | None,
    ) -> tuple[AssistantTurnResult, PlanIntakeState | None]:
        state = PlanIntakeState.model_validate(raw_state) if raw_state else None

        async def preferences(destination: str | None) -> UserPreferenceSnapshot:
            try:
                return await GetUserPreferencesTool(db)(
                    runtime.context.model_copy(update={"destination_id": destination})
                )
            finally:
                await db.rollback()

        recent: list[tuple[Literal["user", "assistant"], str]] = [
            ("user" if isinstance(item, HumanMessage) else "assistant", str(item.content))
            for item in history[-6:]
        ]
        intake = await run_plan_intake(
            runtime,
            DestinationRegistry(),
            content,
            state,
            recent,
            language,
            preferences,
            datetime.now(UTC),
        )
        answer = intake.question or (
            "Use the confirmation button on the preview to save your trip."
            if language == "en"
            else "Hãy dùng nút xác nhận trên bản xem trước để lưu chuyến đi."
        )
        output = AssistantTurnResult(status="completed", outcome="clarification", answer=answer)
        if intake.kind == "cancel":
            if record.user is not None:
                await db.rollback()
                await ItineraryProposalService(db).supersede_pending(record.user, record.session_id)
            return output.model_copy(
                update={
                    "answer": "Planning cancelled."
                    if language == "en"
                    else "Đã dừng lập chuyến. Chưa lưu chuyến đi."
                }
            ), None
        if intake.kind not in {"plan", "answer"}:
            return output, intake.state
        if record.user is not None:
            await db.rollback()
            await ItineraryProposalService(db).supersede_pending(record.user, record.session_id)
        if intake.spec is None:
            return output, intake.state
        if record.user is None:
            raise ValueError("Authenticated identity required for candidate preparation")
        await db.rollback()
        prepared = await TripPlanningService(db, session_jti=record.user.jti).prepare_candidate(
            record.user,
            PrepareItineraryRequest(
                operation="create", profile=proposal_profile(intake.spec, language)
            ),
            session_id=record.session_id,
        )
        if prepared.status != "ready":
            return output.model_copy(update={"answer": prepared.message}), intake.state
        assert prepared.candidate is not None
        proposal = await ItineraryProposalService(db).issue(
            record.user, record.session_id, prepared.candidate
        )
        return AssistantTurnResult(
            status="completed",
            outcome="planning",
            answer=(
                "Here is your preview. The trip is only saved when you confirm."
                if language == "en"
                else "Đây là bản xem trước. Chuyến đi chỉ được lưu khi bạn bấm xác nhận."
            ),
            destination_id=proposal.destination_id,
            itinerary_proposal=proposal,
        ), intake.state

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

        trip_choices: TripChoicePage | None = None
        if assistant_meta.get("trip_choices") is not None:
            try:
                trip_choices = TripChoicePage.model_validate(assistant_meta["trip_choices"])
            except ValidationError:
                trip_choices = None
        selected_trip: TripChoice | None = None
        if assistant_meta.get("selected_trip") is not None:
            try:
                selected_trip = TripChoice.model_validate(assistant_meta["selected_trip"])
            except ValidationError:
                selected_trip = None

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
            trip_choices=trip_choices,
            selected_trip=selected_trip,
            error=error,
            memory_suggestion=None,
        )

    async def _history(
        self,
        db: AsyncSession,
        record: AssistantRunRecord,
        *,
        current_trip_id: str | None = None,
    ) -> tuple[BaseMessage, ...]:
        # Only the newest window can reach the prompt; scan a bounded margin for filtered rows.
        rows = list(
            (
                await db.execute(
                    select(MessageModel)
                    .where(
                        MessageModel.agent_session_id == record.session_id,
                        MessageModel.user_id == record.owner,
                    )
                    .order_by(MessageModel.created_at.desc(), MessageModel.message_id.desc())
                    .limit(HISTORY_SCAN_LIMIT)
                )
            )
            .scalars()
            .all()
        )
        rows.reverse()
        current_id = record.response.user_message.message_id
        messages: list[BaseMessage] = []
        for row in rows:
            if row.message_id == current_id:
                continue
            row_trip_id = (row.metadata_json or {}).get("context_trip_id")
            # Switching or clearing selected trip drops previous trip's messages from active prompt while preserving DB history.
            if isinstance(row_trip_id, str) and row_trip_id != current_trip_id:
                continue
            safe_content = redact_sensitive_text(row.content)
            if row.role == "user":
                messages.append(HumanMessage(content=safe_content))
            elif row.role == "assistant":
                metadata = row.metadata_json or {}
                if (
                    metadata.get("insufficient_evidence")
                    or safe_content.strip() in NO_ANSWER.values()
                ):
                    continue
                messages.append(
                    AIMessage(
                        content=_clip_history(safe_content),
                        additional_kwargs={
                            "poi_ids": metadata.get("poi_ids", []),
                            "destination_id": metadata.get("destination_id"),
                        },
                    )
                )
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
        trip_choices: TripChoicePage | None = None,
        selected_trip: TripChoice | None = None,
        memory_suggestion: Any = None,
        error: tuple[AssistantErrorCode, bool] | None = None,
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
                "outcome": outcome,
                "destination_id": destination_id,
                "assistant_message": assistant,
                "citations": citations or [],
                "trip_choices": trip_choices,
                "selected_trip": selected_trip,
                "user_message": user_message,
                "error": AssistantRunError(code=error[0], retryable=error[1]) if error else None,
                "memory_suggestion": memory_suggestion if status == "completed" else None,
            }
        )
        record.touched = monotonic()
