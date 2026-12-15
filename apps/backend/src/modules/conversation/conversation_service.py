"""Deterministic agent session and message service backed by AsyncSession."""

import base64
import binascii
import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import and_, or_, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.workflows.plan_chat.contract import (
    LegacyPlanState,
    PlanIntakeState,
    read_plan_state,
)
from src.agentic.workflows.trip_assistant.contract import TripAssistantOutput
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.models.trip_alerts import TripAlertModel
from src.models.trip_states import TripStateModel
from src.modules.conversation.conversation_dto import (
    AgentSessionPageResponse,
    AgentSessionResponse,
    AgentSessionStatus,
    CreateAgentSessionRequest,
    CreateMessageRequest,
    CreateTripAssistantSessionRequest,
    MessagePageResponse,
    MessageResponse,
    MessageRole,
    SessionCreatedPlansItem,
    SessionPlanStateResponse,
    SessionProposalStateItem,
    TripAssistantMessageRequest,
    TripAssistantMessageResponse,
    UpdateAgentSessionRequest,
)
from src.modules.conversation.trip_assistant_dependency import (
    TripAssistantConfigurationError,
    trip_assistant_graph,
)
from src.modules.itinerary_proposal.itinerary_proposal_dto import (
    ITINERARY_PROPOSAL_STORAGE_KEY,
    project_public_proposal,
)
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import (
    PRIVATE_INPUT_PLACEHOLDER,
    MemoryProposalService,
    prepare_memory_input,
)
from src.modules.narration.narration_dto import (
    PlanBoardCardDTO,
    PlanProposalDTO,
    plan_board_preview,
)
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import ItineraryDTO
from src.shared.trip_profile_dto import get_enabled_destination_ids
from src.shared.trip_state_dto import TripState

_REDACTED = "[REDACTED]"
_SENSITIVE_KEY_EXACT = frozenset({"lat", "lon", "lng", "auth"})
_SENSITIVE_KEY_FRAGMENTS = (
    "authorization",
    "auth_header",
    "token",
    "secret",
    "password",
    "passwd",
    "api_key",
    "apikey",
    "credential",
    "approval_id",
    "email",
    "phone",
    "mobile",
    "latitude",
    "longitude",
    "coordinates",
    "exact_location",
)
_TEXT_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"(?i)(authorization\s*[:=]\s*)(?:bearer\s+)?['\"]?[^\s'\",;]+['\"]?"),
        rf"\1{_REDACTED}",
    ),
    (re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{6,}"), rf"\1{_REDACTED}"),
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
        _REDACTED,
    ),
    (
        re.compile(
            r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|"
            r"jwt[_-]?secret|password|passwd|secret|token|approval_id)(\s*[:=]\s*)"
            r"(['\"]?)([^\s'\",;&]+)\3"
        ),
        rf"\1\2{_REDACTED}",
    ),
    (
        re.compile(
            r"\b(?:sk-[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{20,}|"
            r"ghp_[A-Za-z0-9]{20,}|sb_secret_[A-Za-z0-9_-]{10,})\b"
        ),
        _REDACTED,
    ),
    (re.compile(r"://([^/\s@]+)@"), rf"://{_REDACTED}@"),
    (re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE), _REDACTED),
    (re.compile(r"(?<!\d)(?:\+?84|0)(?:[ .-]?\d){9}(?!\d)"), _REDACTED),
    (re.compile(r"(?<!\d)0\d{11}(?!\d)"), _REDACTED),
    (
        re.compile(r"(?<!\d)[+-]?\d{1,2}\.\d{4,}\s*,\s*[+-]?\d{1,3}\.\d{4,}(?!\d)"),
        _REDACTED,
    ),
)

CursorKind = Literal["sessions", "messages"]


def _is_sensitive_key(key: str) -> bool:
    normalized = key.strip().lower()
    if normalized in _SENSITIVE_KEY_EXACT:
        return True
    return any(fragment in normalized for fragment in _SENSITIVE_KEY_FRAGMENTS)


def redact_sensitive_text(text: str) -> str:
    redacted = text
    for pattern, replacement in _TEXT_REDACTION_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def _sanitize_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_sensitive_text(value)
    if isinstance(value, dict):
        return sanitize_metadata(value)
    if isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    return value


def sanitize_metadata(mapping: dict[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for key, value in mapping.items():
        key_str = str(key)
        if _is_sensitive_key(key_str):
            sanitized[key_str] = _REDACTED
        else:
            sanitized[key_str] = _sanitize_value(value)
    return sanitized


def _encode_cursor(kind: CursorKind, created_at: datetime, record_id: UUID) -> str:
    ts = created_at if created_at.tzinfo is not None else created_at.replace(tzinfo=UTC)
    payload = {
        "k": kind,
        "ts": ts.astimezone(UTC).isoformat(),
        "id": str(record_id),
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(token: str, expected_kind: CursorKind) -> tuple[datetime, UUID]:
    if not token or not token.isascii() or len(token) % 4 == 1:
        raise HTTPException(status_code=422, detail="Invalid pagination cursor")
    padded = token + ("=" * ((4 - (len(token) % 4)) % 4))
    try:
        raw = base64.b64decode(padded.encode("ascii"), altchars=b"-_", validate=True)
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Cursor payload must be an object")
        if payload.get("k") != expected_kind:
            raise ValueError("Cursor kind mismatch")
        ts_raw = payload.get("ts")
        id_raw = payload.get("id")
        if not isinstance(ts_raw, str) or not isinstance(id_raw, str):
            raise ValueError("Missing cursor fields")
        parsed_ts = datetime.fromisoformat(ts_raw)
        if parsed_ts.tzinfo is None:
            raise ValueError("Cursor timestamp must include timezone")
        parsed_id = UUID(id_raw)
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        raise HTTPException(status_code=422, detail="Invalid pagination cursor") from None
    return parsed_ts.astimezone(UTC), parsed_id


_SAFE_MESSAGE_METADATA_KEYS: frozenset[str] = frozenset(
    {
        "redacted",
        "language",
        "status",
        "outcome",
        "run_id",
        "client_turn_id",
        "run_status",
        "demo",
        "steps",
        "duration_ms",
        "actions",
        "poi_ids",
        "resolved_poi_ids",
        "active_poi_ids",
        "intent",
        "request_intent",
        "mode",
        "memory_only",
        "topic",
        "destination_id",
        "clarification_reason",
        "background_plan_delivery",
        "plan_job_id",
        "trip_choices",
        "selected_trip",
    }
)


def _companion_active_conflict() -> HTTPException:
    return HTTPException(
        status_code=409,
        detail="This trip already has an active trip companion conversation",
    )


class ConversationService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        user: AuthenticatedUser | None = None,
        memory_proposals: MemoryProposalService | None = None,
    ) -> None:
        self.db = db
        self._memory_user = user
        self._memory_proposals = memory_proposals or (
            MemoryProposalService(MemoryService(db)) if user else None
        )

    def _check_memory_subject(self, subject: str) -> None:
        if self._memory_user and self._memory_user.user_id != subject:
            raise HTTPException(404, "Agent session not found")

    async def create_session(
        self, body: CreateAgentSessionRequest, subject: str
    ) -> AgentSessionResponse:
        self._validate_destination(body.destination_id)
        now = datetime.now(UTC)
        title = redact_sensitive_text(body.title) if body.title is not None else None
        row = AgentSessionModel(
            agent_session_id=uuid4(),
            user_id=subject,
            destination_id=body.destination_id,
            kind="place_qa",
            title=title,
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
        return self._to_session_response(row)

    async def create_trip_session(
        self, trip_id: UUID, subject: str, body: CreateTripAssistantSessionRequest
    ) -> AgentSessionResponse:
        trip = await self._get_owned_trip(trip_id, subject)
        destination_id = trip.destination_id
        if destination_id is None:
            raise HTTPException(status_code=409, detail="Trip has no destination")
        if body.destination_id is not None and body.destination_id != destination_id:
            raise HTTPException(status_code=409, detail="Trip assistant destination conflict")
        now = datetime.now(UTC)
        row = AgentSessionModel(
            agent_session_id=uuid4(),
            user_id=subject,
            trip_id=trip_id,
            destination_id=destination_id,
            kind="place_qa",
            title=redact_sensitive_text(body.title) if body.title is not None else None,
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
        return self._to_session_response(row)

    async def list_trip_sessions(
        self, trip_id: UUID, subject: str, *, limit: int = 20
    ) -> AgentSessionPageResponse:
        trip = await self._get_owned_trip(trip_id, subject)
        destination_id = trip.destination_id
        if destination_id is None:
            raise HTTPException(status_code=409, detail="Trip has no destination")
        result = await self.db.execute(
            select(AgentSessionModel)
            .where(
                AgentSessionModel.user_id == subject,
                AgentSessionModel.trip_id == trip_id,
                AgentSessionModel.destination_id == destination_id,
                AgentSessionModel.kind == "place_qa",
            )
            .order_by(
                AgentSessionModel.updated_at.desc(),
                AgentSessionModel.agent_session_id.desc(),
            )
            .limit(limit + 1)
        )
        rows = list(result.scalars().all())
        return AgentSessionPageResponse(
            items=[self._to_session_response(row) for row in rows[:limit]],
            next_cursor=None,
            has_more=len(rows) > limit,
        )

    async def list_sessions(
        self,
        subject: str,
        *,
        destination_id: str | None = None,
        status_filter: AgentSessionStatus | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> AgentSessionPageResponse:
        self._validate_destination(destination_id)
        stmt = select(AgentSessionModel).where(AgentSessionModel.user_id == subject)
        if destination_id is not None:
            stmt = stmt.where(AgentSessionModel.destination_id == destination_id)
        if status_filter is not None:
            stmt = stmt.where(AgentSessionModel.status == status_filter)
        if cursor is not None:
            cursor_ts, cursor_id = _decode_cursor(cursor, "sessions")
            stmt = stmt.where(
                or_(
                    AgentSessionModel.created_at < cursor_ts,
                    and_(
                        AgentSessionModel.created_at == cursor_ts,
                        AgentSessionModel.agent_session_id < cursor_id,
                    ),
                )
            )
        stmt = stmt.order_by(
            AgentSessionModel.created_at.desc(),
            AgentSessionModel.agent_session_id.desc(),
        ).limit(limit + 1)

        result = await self.db.execute(stmt)
        rows = list(result.scalars().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        legacy_ids = await self._legacy_general_chat_session_ids(subject, page_rows)
        next_cursor = (
            _encode_cursor("sessions", page_rows[-1].created_at, page_rows[-1].agent_session_id)
            if has_more and page_rows
            else None
        )
        return AgentSessionPageResponse(
            items=[
                self._to_session_response(
                    row, legacy_general_chat=row.agent_session_id in legacy_ids
                )
                for row in page_rows
            ],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def get_session(self, agent_session_id: UUID, subject: str) -> AgentSessionResponse:
        row = await self._get_owned_session(agent_session_id, subject)
        legacy_ids = await self._legacy_general_chat_session_ids(subject, [row])
        return self._to_session_response(
            row, legacy_general_chat=row.agent_session_id in legacy_ids
        )

    async def update_session(
        self,
        agent_session_id: UUID,
        body: UpdateAgentSessionRequest,
        subject: str,
    ) -> AgentSessionResponse:
        row = await self._get_owned_session(agent_session_id, subject)
        now = datetime.now(UTC)

        if "title" in body.model_fields_set:
            row.title = redact_sensitive_text(body.title) if body.title is not None else None
        if "summary" in body.model_fields_set:
            if row.kind == "trip_companion":
                # The companion summary is server-owned compaction state (D-27).
                raise HTTPException(
                    status_code=422,
                    detail="Trip companion summary is managed by the server",
                )
            if row.kind == "assistant_chat":
                # The general assistant summary is server-owned compaction state (D-29).
                raise HTTPException(
                    status_code=422,
                    detail="Assistant chat summary is managed by the server",
                )
            row.summary = redact_sensitive_text(body.summary) if body.summary is not None else None
        if body.status is not None:
            if body.status == "archived":
                row.status = "archived"
                if row.archived_at is None:
                    row.archived_at = now
            else:
                if row.kind == "trip_companion" and row.status != "active":
                    await self._ensure_no_active_companion(row, subject)
                row.status = "active"
                row.archived_at = None
        row.updated_at = now

        try:
            await self.db.flush()
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise _companion_active_conflict() from None
        except Exception:
            await self.db.rollback()
            raise
        legacy_ids = await self._legacy_general_chat_session_ids(subject, [row])
        return self._to_session_response(
            row, legacy_general_chat=row.agent_session_id in legacy_ids
        )

    async def _ensure_no_active_companion(self, row: AgentSessionModel, subject: str) -> None:
        active = await self.db.execute(
            select(AgentSessionModel.agent_session_id).where(
                AgentSessionModel.user_id == subject,
                AgentSessionModel.trip_id == row.trip_id,
                AgentSessionModel.kind == "trip_companion",
                AgentSessionModel.status == "active",
                AgentSessionModel.agent_session_id != row.agent_session_id,
            )
        )
        if active.scalar_one_or_none() is not None:
            raise _companion_active_conflict()

    async def delete_session(self, agent_session_id: UUID, subject: str) -> None:
        row = await self._get_owned_session(agent_session_id, subject)
        try:
            await self.db.delete(row)
            await self.db.flush()
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise

    async def create_message(
        self,
        agent_session_id: UUID,
        body: CreateMessageRequest,
        subject: str,
    ) -> MessageResponse:
        self._check_memory_subject(subject)
        # Companion turns go through the companion run API, never the generic writer.
        session = await self._get_owned_session(agent_session_id, subject, kind="place_qa")
        if session.status != "active":
            raise HTTPException(
                status_code=409,
                detail="Archived agent session cannot accept new messages",
            )

        now = datetime.now(UTC)
        prepared = prepare_memory_input(
            body.content, session.destination_id, redact=redact_sensitive_text
        )
        trip_id = session.trip_id
        redacted_content = prepared.safe_text or PRIVATE_INPUT_PLACEHOLDER
        metadata_json = sanitize_metadata(
            {"redacted": True} if redacted_content != body.content else {}
        )

        row = MessageModel(
            message_id=uuid4(),
            agent_session_id=agent_session_id,
            user_id=subject,
            role=body.role,
            content=redacted_content,
            citations_json=[],
            metadata_json=metadata_json,
            run_id=None,
            created_at=now,
        )
        session.updated_at = now
        self.db.add(row)
        try:
            await self.db.flush()
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        response = self._to_message_response(row)
        if self._memory_user and self._memory_proposals:
            suggestion = await self._memory_proposals.suggest_for_input(
                self._memory_user, prepared, trip_id=trip_id
            )
            response = response.model_copy(update={"memory_suggestion": suggestion})
        return response

    async def send_trip_message(
        self,
        trip_id: UUID,
        agent_session_id: UUID,
        body: TripAssistantMessageRequest,
        subject: str,
        assistant: Any | None = None,
    ) -> TripAssistantMessageResponse:
        self._check_memory_subject(subject)
        trip = await self._get_owned_trip(trip_id, subject)
        destination_id = trip.destination_id
        if destination_id is None:
            raise HTTPException(status_code=409, detail="Trip has no destination")
        session = await self._get_owned_trip_session(
            trip_id, agent_session_id, subject, destination_id
        )
        if session.status != "active":
            raise HTTPException(
                status_code=409,
                detail="Archived agent session cannot accept new messages",
            )

        now = datetime.now(UTC)
        prepared = prepare_memory_input(body.content, destination_id, redact=redact_sensitive_text)
        redacted_content = prepared.safe_text or PRIVATE_INPUT_PLACEHOLDER
        user_row = MessageModel(
            message_id=uuid4(),
            agent_session_id=agent_session_id,
            user_id=subject,
            role="user",
            content=redacted_content,
            citations_json=[],
            metadata_json=({"redacted": True} if redacted_content != body.content else {}),
            run_id=None,
            created_at=now,
        )
        alerts = await self._get_trip_alerts(trip_id, subject, destination_id)
        suggestion = None
        if self._memory_user and self._memory_proposals:
            suggestion = await self._memory_proposals.suggest_for_input(
                self._memory_user, prepared, trip_id=trip_id
            )

        if prepared.only_preferences:
            result = TripAssistantOutput(
                run_id=uuid4(),
                answer=(
                    suggestion.message
                    if suggestion
                    else "Lưu ý riêng chưa được lưu. Hãy chọn cách sử dụng hoặc nêu rõ thông tin cần hỗ trợ."
                ),
                status="completed",
                citations=(),
                retryable=False,
                progress=(),
            )
        elif assistant is not None:
            result = await assistant.run(redacted_content, language=body.language)
        else:
            context = AuthenticatedRunContext(
                user_id=subject,
                agent_session_id=agent_session_id,
                trip_id=trip_id,
                destination_id=destination_id,
                actor="planner",
            )
            try:
                runtime = create_agent_runtime(context=context, session=self.db)
                async with trip_assistant_graph(runtime, DestinationRegistry(), self.db) as graph:
                    result = await graph.run(
                        redacted_content,
                        language=body.language,
                        alerts=alerts,
                    )
            except (TripAssistantConfigurationError, ValueError):
                result = TripAssistantOutput(
                    run_id=context.run_id,
                    answer=None,
                    status="provider_unavailable",
                    citations=(),
                    retryable=False,
                    progress=(),
                )

        # Do not alter the conversation when the provider is unavailable. The client
        # receives the redacted question and can retry without a fabricated answer.
        if result.status == "provider_unavailable":
            return TripAssistantMessageResponse(
                user_message=self._to_message_response(user_row),
                assistant_message=None,
                status=result.status,
                citations=[citation.model_dump(mode="json") for citation in result.citations],
                retryable=result.retryable,
                progress=[item.stage for item in result.progress],
                memory_suggestion=suggestion,
            )

        self.db.add(user_row)
        assistant_row: MessageModel | None = None
        if result.answer is not None:
            assistant_row = MessageModel(
                message_id=uuid4(),
                agent_session_id=agent_session_id,
                user_id=subject,
                role="assistant",
                content=result.answer,
                citations_json=[citation.model_dump(mode="json") for citation in result.citations],
                metadata_json={
                    "status": result.status,
                    "progress": [item.stage for item in result.progress],
                },
                run_id=str(result.run_id),
                created_at=now,
            )
            self.db.add(assistant_row)
        session.updated_at = now
        try:
            await self.db.flush()
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return TripAssistantMessageResponse(
            user_message=self._to_message_response(user_row),
            assistant_message=(
                self._to_message_response(assistant_row) if assistant_row is not None else None
            ),
            status=result.status,
            citations=[citation.model_dump(mode="json") for citation in result.citations],
            retryable=result.retryable,
            progress=[item.stage for item in result.progress],
            memory_suggestion=suggestion,
        )

    async def list_trip_messages(
        self, trip_id: UUID, agent_session_id: UUID, subject: str, *, limit: int = 20
    ) -> MessagePageResponse:
        trip = await self._get_owned_trip(trip_id, subject)
        destination_id = trip.destination_id
        if destination_id is None:
            raise HTTPException(status_code=409, detail="Trip has no destination")
        await self._get_owned_trip_session(trip_id, agent_session_id, subject, destination_id)
        result = await self.db.execute(
            select(MessageModel)
            .where(
                MessageModel.agent_session_id == agent_session_id,
                MessageModel.user_id == subject,
            )
            .order_by(MessageModel.created_at.asc(), MessageModel.message_id.asc())
            .limit(limit)
        )
        return MessagePageResponse(
            items=[self._to_message_response(row) for row in result.scalars().all()],
            next_cursor=None,
            has_more=False,
        )

    async def list_messages(
        self,
        agent_session_id: UUID,
        subject: str,
        *,
        limit: int = 20,
        cursor: str | None = None,
    ) -> MessagePageResponse:
        await self._get_owned_session(agent_session_id, subject)
        stmt = select(MessageModel).where(
            MessageModel.agent_session_id == agent_session_id,
            MessageModel.user_id == subject,
        )
        if cursor is not None:
            cursor_ts, cursor_id = _decode_cursor(cursor, "messages")
            stmt = stmt.where(
                or_(
                    MessageModel.created_at > cursor_ts,
                    and_(
                        MessageModel.created_at == cursor_ts,
                        MessageModel.message_id > cursor_id,
                    ),
                )
            )
        stmt = stmt.order_by(
            MessageModel.created_at.asc(),
            MessageModel.message_id.asc(),
        ).limit(limit + 1)

        result = await self.db.execute(stmt)
        rows = list(result.scalars().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        tail_cursor = (
            _encode_cursor("messages", page_rows[-1].created_at, page_rows[-1].message_id)
            if page_rows
            else cursor
        )
        next_cursor = tail_cursor if has_more and page_rows else None
        messages = [self._to_message_response(row) for row in page_rows]
        await self._hydrate_created_plans(messages, subject)
        return MessagePageResponse(
            items=messages,
            next_cursor=next_cursor,
            last_cursor=tail_cursor,
            has_more=has_more,
        )

    async def get_session_plan_state(
        self,
        agent_session_id: UUID,
        subject: str,
    ) -> SessionPlanStateResponse:
        await self._get_owned_session(agent_session_id, subject)
        stmt = (
            select(MessageModel)
            .where(
                MessageModel.agent_session_id == agent_session_id,
                MessageModel.user_id == subject,
                MessageModel.role == "assistant",
                or_(
                    MessageModel.metadata_json.has_key("plan_proposal"),
                    MessageModel.metadata_json.has_key("created_plans"),
                ),
            )
            .order_by(MessageModel.created_at.asc(), MessageModel.message_id.asc())
        )
        result = await self.db.execute(stmt)
        messages = [self._to_message_response(row) for row in result.scalars().all()]
        await self._hydrate_created_plans(messages, subject)
        proposals = [
            SessionProposalStateItem(
                message_id=message.message_id,
                plan_proposal=message.plan_proposal,
            )
            for message in messages
            if message.plan_proposal is not None
        ]
        created_plans = [
            SessionCreatedPlansItem(
                message_id=message.message_id,
                created_plans=message.created_plans,
            )
            for message in messages
            if message.created_plans
        ]
        return SessionPlanStateResponse(
            proposals=proposals,
            created_plans=created_plans,
        )

    async def _hydrate_created_plans(self, messages: list[MessageResponse], subject: str) -> None:
        keys = {
            (card.trip_id, card.destination_id)
            for message in messages
            for card in message.created_plans
        }
        if not keys:
            return
        rows = await self.db.scalars(
            select(TripStateModel).where(
                TripStateModel.user_id == subject,
                TripStateModel.deleted_at.is_(None),
                tuple_(TripStateModel.trip_id, TripStateModel.destination_id).in_(keys),
            )
        )
        trips = {(row.trip_id, row.destination_id): row for row in rows}
        for index, message in enumerate(messages):
            if not message.created_plans:
                continue
            cards = []
            for card in message.created_plans:
                trip = trips.get((card.trip_id, card.destination_id))
                if trip is None:
                    cards.append(
                        card.model_copy(
                            update={
                                "is_deleted": True,
                                "title": None,
                                "budget_total_vnd": None,
                                "start_date": None,
                                "end_date": None,
                                **plan_board_preview(None),
                            }
                        )
                    )
                    continue
                try:
                    state = TripState.model_validate(trip.state_json)
                except ValidationError:
                    state = TripState()
                itinerary = None
                if state.itinerary is not None:
                    try:
                        itinerary = ItineraryDTO.model_validate(
                            state.itinerary.get("itinerary", state.itinerary)
                        )
                    except ValidationError:
                        pass
                cards.append(
                    PlanBoardCardDTO.model_validate(
                        {
                            **card.model_dump(),
                            "title": trip.title,
                            "status": trip.status,
                            "requested_destination": trip.requested_destination,
                            "start_date": trip.start_date,
                            "end_date": trip.end_date,
                            "created_at": trip.created_at,
                            "is_deleted": False,
                            "budget_total_vnd": state.profile.budget_vnd.total
                            if state.profile
                            else None,
                            "itinerary_confirmation": state.itinerary_confirmation,
                            **plan_board_preview(itinerary, state.completed_slot_ids),
                        }
                    )
                )
            messages[index] = message.model_copy(
                update={
                    "created_plans": tuple(cards),
                    "metadata_json": {
                        **message.metadata_json,
                        "created_plans": [card.model_dump(mode="json") for card in cards],
                    },
                }
            )

    async def _get_owned_session(
        self, agent_session_id: UUID, subject: str, *, kind: str | None = None
    ) -> AgentSessionModel:
        stmt = select(AgentSessionModel).where(
            AgentSessionModel.agent_session_id == agent_session_id,
            AgentSessionModel.user_id == subject,
        )
        if kind is not None:
            stmt = stmt.where(AgentSessionModel.kind == kind)
        result = await self.db.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail="Agent session not found")
        return row

    async def _get_owned_trip(self, trip_id: UUID, subject: str) -> TripStateModel:
        result = await self.db.execute(
            select(TripStateModel).where(
                TripStateModel.trip_id == trip_id,
                TripStateModel.user_id == subject,
                TripStateModel.deleted_at.is_(None),
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail="Trip not found")
        return row

    async def _get_owned_trip_session(
        self,
        trip_id: UUID,
        agent_session_id: UUID,
        subject: str,
        destination_id: str,
    ) -> AgentSessionModel:
        result = await self.db.execute(
            select(AgentSessionModel).where(
                AgentSessionModel.agent_session_id == agent_session_id,
                AgentSessionModel.user_id == subject,
                AgentSessionModel.trip_id == trip_id,
                AgentSessionModel.destination_id == destination_id,
                AgentSessionModel.kind == "place_qa",
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail="Trip assistant session not found")
        return row

    async def _get_trip_alerts(
        self, trip_id: UUID, subject: str, destination_id: str
    ) -> tuple[dict[str, Any], ...]:
        result = await self.db.execute(
            select(TripAlertModel)
            .where(
                TripAlertModel.trip_id == trip_id,
                TripAlertModel.user_id == subject,
                TripAlertModel.destination_id == destination_id,
                TripAlertModel.status == "open",
            )
            .order_by(TripAlertModel.created_at.desc())
            .limit(20)
        )
        return tuple(
            {
                "alert_type": row.alert_type,
                "severity": row.severity,
                "message": redact_sensitive_text(row.message),
                "source_ref": row.source_ref,
                "created_at": row.created_at.isoformat(),
            }
            for row in result.scalars().all()
        )

    @staticmethod
    def _validate_destination(destination_id: str | None) -> None:
        if destination_id is not None and destination_id not in get_enabled_destination_ids():
            raise HTTPException(
                status_code=422,
                detail=f"Unsupported or disabled destination_id: {destination_id}",
            )

    async def _legacy_general_chat_session_ids(
        self, subject: str, rows: list[AgentSessionModel]
    ) -> set[UUID]:
        """Project legacy_general_chat strictly from verified message metadata, never from title."""
        candidate_ids = [
            row.agent_session_id
            for row in rows
            if (row.kind or "place_qa") == "place_qa" and row.trip_id is None
        ]
        if not candidate_ids:
            return set()
        metadata = MessageModel.metadata_json
        stmt = select(MessageModel).where(
            MessageModel.user_id == subject,
            MessageModel.agent_session_id.in_(candidate_ids),
            or_(
                metadata["request_intent"].astext == "auto",
                metadata["intent"].astext == "trip",
                metadata["plan_chat_state"].astext.is_not(None),
            ),
        )
        result = await self.db.execute(stmt)
        return {row.agent_session_id for row in result.scalars().all()}

    @staticmethod
    def _to_session_response(
        row: AgentSessionModel, *, legacy_general_chat: bool = False
    ) -> AgentSessionResponse:
        return AgentSessionResponse.model_validate(
            {
                "agent_session_id": row.agent_session_id,
                "trip_id": row.trip_id,
                "destination_id": row.destination_id,
                "kind": row.kind or "place_qa",
                "legacy_general_chat": legacy_general_chat
                and (row.kind or "place_qa") == "place_qa"
                and row.trip_id is None,
                "title": row.title,
                # Companion and assistant_chat summaries are server-owned compaction state.
                "summary": None
                if row.kind in ("trip_companion", "assistant_chat")
                else row.summary,
                "status": row.status,
                "created_at": row.created_at,
                "updated_at": row.updated_at,
                "archived_at": row.archived_at,
            }
        )

    @staticmethod
    def _to_message_response(row: MessageModel) -> MessageResponse:
        role: MessageRole = row.role  # type: ignore[assignment]
        raw_metadata = row.metadata_json if isinstance(row.metadata_json, Mapping) else {}
        # Strict public projection allowlist: never copy raw metadata_json and drop one key.
        metadata: dict[str, Any] = {
            key: raw_metadata[key] for key in _SAFE_MESSAGE_METADATA_KEYS if key in raw_metadata
        }
        raw_state = raw_metadata.get("plan_chat_state")
        raw_cards = raw_metadata.get("created_plans", ())
        raw_proposal = raw_metadata.get("plan_proposal")
        raw_itinerary_proposal = raw_metadata.get(ITINERARY_PROPOSAL_STORAGE_KEY)
        proposal = None
        itinerary_proposal = None
        cards: tuple[PlanBoardCardDTO, ...] = ()
        if role == "assistant":
            try:
                cards = TypeAdapter(tuple[PlanBoardCardDTO, ...]).validate_python(raw_cards)
            except ValidationError:
                pass
            try:
                if raw_proposal is not None:
                    proposal = PlanProposalDTO.model_validate(raw_proposal)
                    if proposal.status == "awaiting_approval":
                        expired = False
                        if raw_state is not None:
                            state = read_plan_state(raw_state)
                            now = datetime.now(UTC)
                            expired = (
                                isinstance(state, PlanIntakeState)
                                and (
                                    state.proposal_expires_at is None
                                    or state.proposal_expires_at <= now
                                )
                            ) or (isinstance(state, LegacyPlanState) and state.expires_at <= now)
                        if expired:
                            proposal = proposal.model_copy(update={"status": "expired"})
                        else:
                            from src.modules.narration import narration_service

                            if narration_service.LEGACY_CHAT_PLAN_CUTOVER:
                                proposal = proposal.model_copy(update={"status": "superseded"})
            except ValidationError:
                proposal = None
            itinerary_proposal = project_public_proposal(raw_itinerary_proposal)
        if proposal:
            metadata["plan_proposal"] = proposal.model_dump(mode="json")
        return MessageResponse(
            message_id=row.message_id,
            agent_session_id=row.agent_session_id,
            role=role,
            content=row.content,
            citations_json=list(row.citations_json or []),
            metadata_json=metadata,
            plan_proposal=proposal,
            itinerary_proposal=itinerary_proposal,
            created_plans=cards,
            run_id=row.run_id,
            created_at=row.created_at,
        )
