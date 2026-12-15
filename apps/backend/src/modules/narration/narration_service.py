import asyncio
import hashlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from inspect import Parameter, signature
from time import monotonic, perf_counter
from typing import Literal, cast
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.tools.get_user_preferences.tool import GetUserPreferencesTool
from src.agentic.tools.retrieve_knowledge.tool import public_query
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.database_sink import DatabaseTraceSink, write_trace_events
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.narration.graph import ProgressSink
from src.agentic.workflows.place_qa.contract import (
    PLACE_QA_CLARIFICATION_DEFAULT_EN,
    PLACE_QA_CLARIFICATION_DEFAULT_VI,
    PLACE_QA_OUT_OF_SCOPE_NOTICE,
    PLACE_QA_TRIP_GUIDANCE_EN,
    PLACE_QA_TRIP_GUIDANCE_VI,
    place_qa_notice_for,
)
from src.agentic.workflows.place_qa.graph import PlaceQaGraph
from src.agentic.workflows.plan_chat.contract import (
    PLAN_APPROVAL_INTERRUPTED,
    PROPOSAL_TTL,
    PendingProposalStatus,
    PlanIntakeState,
    read_plan_state,
)
from src.agentic.workflows.plan_chat.graph import run_plan_intake
from src.agentic.workflows.plan_chat.merge import draft_is_active, proposal_is_open
from src.agentic.workflows.plan_chat.nodes import pending_question_for
from src.db import get_sessionmaker
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import (
    PRIVATE_INPUT_PLACEHOLDER,
    MemoryProposalService,
    PreparedMemoryInput,
    combine_memory_inputs,
    prepare_memory_input,
)
from src.modules.narration.chat_plan_job_manager import CHAT_PLAN_JOBS, ChatPlanCapacityError
from src.modules.narration.narration_dependency import NarrationConfigurationError, narration_graph
from src.modules.narration.narration_dto import (
    ChatPlanJobDTO,
    ChatPlanJobListResponse,
    NarrationProgress,
    NarrationRequest,
    NarrationResponse,
    NarrationRunResponse,
    NarrationStage,
    NarrationStatus,
    PlanBoardCardDTO,
    PlanProgressDTO,
    PlanProposalDTO,
)
from src.services.destination_registry import DestinationRegistry
from src.services.narration_context import NarrationTurn, resolve_narration
from src.shared.memory_dto import MemoryProposalResultResponse


@dataclass
class NarrationRun:
    owner: str
    destination: str
    session_id: UUID | None
    response: NarrationRunResponse
    fingerprint: str
    client_turn_id: str | None
    general_chat: bool = False
    ttl: int = 900
    touched: float = field(default_factory=monotonic)
    task: asyncio.Task | None = None
    proposer_jti: str | None = None
    plan_capacity_rejected: bool = False
    prepared: PreparedMemoryInput | None = None
    defer_suggestion: bool = False


NARRATION_RUNS: dict[UUID, NarrationRun] = {}
RECENT_PLAN_TURNS = 6
RECENT_TURN_CHARS = 300


@dataclass(frozen=True)
class RouteToKnowledge:
    """A general-chat turn that the planning intake hands to the RAG path."""

    reminder: str | None


@dataclass
class NarrationTurnInfo:
    """Internal per-turn signal from narrate() to the run executor (not a public DTO)."""

    route: Literal["plan", "knowledge"] = "knowledge"
    proposal_issued: bool = False
    user_message_id: UUID | None = None
    deferred_prepared: PreparedMemoryInput | None = None


def _is_sensitive_input(prepared: PreparedMemoryInput) -> bool:
    return prepared.redacted or prepared.needs_clarification or prepared.unsupported_destination


PlanProgressSink = Callable[[PlanProgressDTO], Awaitable[None]]

_BUDGET_INCLUDE_LABELS: dict[str, tuple[str, str]] = {
    "stay": ("Lưu trú", "Lodging"),
    "food": ("Ăn uống", "Food"),
    "tickets": ("Vé tham quan", "Tickets"),
    "transport": ("Di chuyển", "Transport"),
}
_PACE_LABELS: dict[str, tuple[str, str]] = {
    "relaxed": ("Thong thả", "Relaxed"),
    "moderate": ("Cân bằng", "Moderate"),
    "packed": ("Nhanh · Check-in", "Packed"),
}
_TRANSPORT_LABELS: dict[str, tuple[str, str]] = {
    "motorbike": ("Xe máy", "Motorbike"),
    "car": ("Xe ô tô / Taxi", "Car / Taxi"),
    "bus": ("Xe khách", "Bus"),
    "walking": ("Đi bộ", "Walking"),
}
_INTEREST_LABELS: dict[str, tuple[str, str]] = {
    "history": ("Văn hóa - Lịch sử", "History & Culture"),
    "food": ("Ẩm thực", "Food"),
    "nature": ("Thiên nhiên", "Nature"),
    "craft": ("Thủ công", "Crafts"),
    "nightlife": ("Về đêm", "Nightlife"),
    "beach": ("Biển", "Beach"),
    "photography": ("Nhiếp ảnh", "Photography"),
    "cafe": ("Cà phê", "Cafe"),
    "wellness": ("Nghỉ dưỡng", "Wellness"),
    "family": ("Gia đình", "Family"),
}
_LODGING_LABELS: dict[str, tuple[str, str]] = {
    "auto": ("Tự động chọn", "Choose automatically"),
    "none": ("Không cần lưu trú", "No lodging"),
    "selected": ("Đã chọn chỗ ở", "Selected lodging"),
}


def _general_chat(body: NarrationRequest) -> bool:
    return bool(body.intent == "auto" and body.agent_session_id and not body.poi_id)


def _public_question(body: NarrationRequest) -> tuple[PreparedMemoryInput, str | None]:
    prepared = prepare_memory_input(body.question, body.destination_id)
    if body.question == PRIVATE_INPUT_PLACEHOLDER or (
        prepared.only_preferences and (prepared.candidates or prepared.needs_clarification)
    ):
        return prepared, None
    return prepared, public_query(prepared.safe_text)


def _localize_token(token: str, table: dict[str, tuple[str, str]], english: bool) -> str:
    labels = table.get(token)
    return labels[int(english)] if labels else token


def _proposal_summary(
    proposal: PlanProposalDTO, language: Literal["vi", "en"], destinations: DestinationRegistry
) -> str:
    english = language == "en"
    blocks = []
    for plan in proposal.plans:
        poi_names = {
            row["poi_id"]: row["name_en" if english else "name_vi"]
            for row in destinations.list_pois(plan.destination_id)
        }
        lodging_mode = plan.lodging_mode if plan.lodging_mode is not None else "none"
        lodging = _localize_token(lodging_mode, _LODGING_LABELS, english)
        if lodging_mode == "selected":
            lodging = poi_names.get(plan.accommodation_poi_id) or lodging
        lines = [
            f"{plan.title or plan.destination_name}"
            + (f" ({plan.destination_name})" if plan.title else ""),
            f"{'Dates' if english else 'Ngày'}: {plan.start_date:%d/%m/%Y} - {plan.end_date:%d/%m/%Y}",
            f"{'Adults' if english else 'Người lớn'}: {plan.adults}",
            f"{'Budget' if english else 'Ngân sách'}: {plan.budget_total_vnd:,} VND".replace(
                ",", "." if not english else ","
            ),
            f"{'Lodging' if english else 'Chỗ ở'}: {lodging}",
        ]
        for label, value in (
            (
                ("Children (ages)" if english else "Trẻ em (tuổi)"),
                ", ".join(map(str, plan.children_ages)),
            ),
            (
                ("Heights" if english else "Chiều cao"),
                ", ".join(f"{height} cm" for height in plan.child_heights_cm if height is not None),
            ),
            (
                ("Budget includes" if english else "Ngân sách gồm"),
                ", ".join(
                    _localize_token(token, _BUDGET_INCLUDE_LABELS, english)
                    for token in plan.budget_includes
                ),
            ),
            (
                ("Pace" if english else "Nhịp độ"),
                _localize_token(plan.pace, _PACE_LABELS, english) if plan.pace else None,
            ),
            (
                ("Transport" if english else "Di chuyển"),
                _localize_token(plan.transport, _TRANSPORT_LABELS, english)
                if plan.transport
                else None,
            ),
            (
                ("Interests" if english else "Sở thích"),
                ", ".join(
                    _localize_token(token, _INTEREST_LABELS, english) for token in plan.interests
                ),
            ),
            (
                ("Requested places" if english else "Điểm muốn ghé"),
                ", ".join(
                    poi_names[poi_id] for poi_id in plan.preferred_poi_ids if poi_id in poi_names
                ),
            ),
            (("Notes" if english else "Ghi chú"), plan.notes),
            (("Focus" if english else "Chủ đề"), plan.variation_focus),
        ):
            if value:
                lines.append(f"{label}: {value}")
        blocks.append("\n".join(lines))
    return "\n\n".join(
        [*blocks, "Create this draft?" if english else "Bạn có đồng ý tạo kế hoạch nháp này không?"]
    )


LEGACY_CHAT_PLAN_CUTOVER: bool = True
_LEGACY_CUTOVER_DETAIL_VI = (
    "Luồng trò chuyện chung và xác nhận bản nháp cũ đã được thay thế. "
    "Vui lòng mở cuộc trò chuyện Trợ lý du lịch mới để lập hoặc sửa lịch trình có xem trước."
)
_LEGACY_CUTOVER_DETAIL_EN = (
    "This legacy general chat and draft approval flow has been replaced. "
    "Please open a new Travel Assistant conversation to plan or update trips with a preview."
)


class NarrationService:
    def __init__(self, db: AsyncSession, *, user: AuthenticatedUser | None = None) -> None:
        self._db = db
        self._user = user

    async def _is_legacy_general_session(self, session_id: UUID, subject: str) -> bool:
        metadata = MessageModel.metadata_json
        stmt = select(MessageModel).where(
            MessageModel.agent_session_id == session_id,
            MessageModel.user_id == subject,
            or_(
                metadata["request_intent"].astext == "auto",
                metadata["intent"].astext == "trip",
                metadata["plan_chat_state"].astext.is_not(None),
            ),
        )
        row = await self._db.scalar(stmt.limit(1))
        return isinstance(row, MessageModel)

    async def _supersede_pending_legacy_proposal(
        self, session_id: UUID, subject: str, destination_id: str
    ) -> bool:
        session = await self._session(
            session_id,
            subject,
            destination_id,
            for_update=True,
            general_chat=True,
        )
        if session is None:
            return False
        row, state = await self._latest_plan_state(session_id, subject)
        if (
            row is not None
            and state is not None
            and state.proposal is not None
            and state.proposal.status == "awaiting_approval"
        ):
            superseded = state.proposal.model_copy(update={"status": "superseded"})
            self._resolve_proposal(row, state, superseded)
            await self._db.commit()
            return True
        await self._db.rollback()
        return False

    async def _enforce_legacy_cutover(
        self, body: NarrationRequest, subject: str, *, session: AgentSessionModel | None
    ) -> None:
        if not LEGACY_CHAT_PLAN_CUTOVER:
            return
        explicit_legacy_intent = "intent" in body.model_fields_set and body.intent == "auto"
        is_legacy_action = body.action is not None or explicit_legacy_intent
        is_legacy_session = (
            body.agent_session_id is not None
            and session is not None
            and getattr(session, "trip_id", None) is None
            and (getattr(session, "kind", None) or "place_qa") == "place_qa"
            and await self._is_legacy_general_session(body.agent_session_id, subject)
        )
        if not is_legacy_action and not is_legacy_session:
            return
        if body.agent_session_id is not None:
            await self._supersede_pending_legacy_proposal(
                body.agent_session_id, subject, body.destination_id
            )
        reply_language = body.preferred_language if body.language == "auto" else body.language
        detail = _LEGACY_CUTOVER_DETAIL_EN if reply_language == "en" else _LEGACY_CUTOVER_DETAIL_VI
        raise HTTPException(409, detail)

    async def start_run(self, body: NarrationRequest, subject: str) -> NarrationRunResponse:
        try:
            DestinationRegistry().get(body.destination_id)
            prepared, question = _public_question(body)
        except (ValueError, ToolError):
            raise HTTPException(422, "Invalid narration input") from None
        scope = body.poi_ids or ((body.poi_id,) if body.poi_id else ())
        if any(not poi.startswith(f"{body.destination_id}:poi:") for poi in scope):
            raise HTTPException(422, "POI does not belong to the destination")
        general_chat = _general_chat(body)
        session = await self._session(
            body.agent_session_id, subject, body.destination_id, general_chat=general_chat
        )
        await self._enforce_legacy_cutover(body, subject, session=session)
        if LEGACY_CHAT_PLAN_CUTOVER:
            general_chat = False
        trip_id = session.trip_id if session is not None else None
        if (
            body.action is not None
            and body.agent_session_id is not None
            and (
                trip_id is not None
                or await self._knowledge_only_session(body.agent_session_id, subject)
            )
        ):
            raise HTTPException(409, "Plan actions require a general chat session")
        await self._db.rollback()
        now = monotonic()
        for key, record in list(NARRATION_RUNS.items()):
            if record.response.status != "running" and now - record.touched > record.ttl:
                del NARRATION_RUNS[key]
        fingerprint = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
        for previous in NARRATION_RUNS.values():
            if (
                body.client_turn_id
                and previous.owner == subject
                and previous.session_id == body.agent_session_id
                and previous.client_turn_id == body.client_turn_id
            ):
                if previous.fingerprint != fingerprint:
                    raise HTTPException(409, "Turn identifier already used for another question")
                if previous.plan_capacity_rejected:
                    raise ChatPlanCapacityError()
                return self._run_view(previous)
        active = [
            record for record in NARRATION_RUNS.values() if record.response.status == "running"
        ]
        if any(
            record.owner == subject
            and body.agent_session_id is not None
            and record.session_id == body.agent_session_id
            for record in active
        ):
            raise HTTPException(409, "A reply is already running in this conversation")
        if sum(record.owner == subject for record in active) >= 2 or len(active) >= 32:
            raise HTTPException(503, "Narration capacity is temporarily unavailable")
        while len(NARRATION_RUNS) >= 256:
            completed = [
                (key, record)
                for key, record in NARRATION_RUNS.items()
                if record.response.status != "running"
            ]
            if not completed:
                raise HTTPException(503, "Narration capacity is temporarily unavailable")
            del NARRATION_RUNS[min(completed, key=lambda item: item[1].touched)[0]]
        run_id = uuid4()
        record = NarrationRun(
            subject,
            body.destination_id,
            body.agent_session_id,
            NarrationRunResponse(
                run_id=run_id,
                destination_id=body.destination_id,
                status="running",
                current_stage="resolving",
            ),
            fingerprint,
            body.client_turn_id,
            general_chat=general_chat,
        )
        NARRATION_RUNS[run_id] = record
        safe_body = body.model_copy(
            update={"question": question or prepared.safe_text or PRIVATE_INPUT_PLACEHOLDER}
        )
        if general_chat and trip_id is None:
            record.prepared = prepared
            record.defer_suggestion = True
        if body.action == "approve_plan":
            try:
                await self._execute_run(record, safe_body, self._user, propagate_http_error=True)
            except BaseException:
                del NARRATION_RUNS[run_id]
                raise
        else:
            record.task = asyncio.create_task(self._execute_run(record, safe_body, self._user))
        if (
            body.intent != "knowledge"
            and not record.defer_suggestion
            and self._user
            and self._user.user_id == subject
            and (prepared.candidates or prepared.needs_clarification)
        ):
            suggestions = MemoryProposalService(MemoryService(self._db))
            suggestion = await suggestions.suggest_for_input(self._user, prepared, trip_id=trip_id)
            record.proposer_jti = self._user.jti
            record.response = record.response.model_copy(update={"memory_suggestion": suggestion})
        return self._run_view(record)

    async def list_session_plan_jobs(
        self, session_id: UUID, subject: str
    ) -> ChatPlanJobListResponse:
        session = await self._db.scalar(
            select(AgentSessionModel.agent_session_id).where(
                AgentSessionModel.agent_session_id == session_id,
                AgentSessionModel.user_id == subject,
                AgentSessionModel.kind == "place_qa",
            )
        )
        if session is None:
            raise HTTPException(404, "Agent session not found")
        return ChatPlanJobListResponse(items=CHAT_PLAN_JOBS.list_for_session(subject, session_id))

    async def get_run(self, run_id: UUID, subject: str, destination: str) -> NarrationRunResponse:
        record = NARRATION_RUNS.get(run_id)
        if (
            record is None
            or record.owner != subject
            or record.destination != destination
            or monotonic() - record.touched > record.ttl
        ):
            raise HTTPException(404, "Narration run not found or expired")
        await self._session(
            record.session_id, subject, destination, general_chat=record.general_chat
        )
        if record.plan_capacity_rejected:
            raise ChatPlanCapacityError()
        return self._run_view(record)

    @staticmethod
    async def _deferred_suggestion(
        database: AsyncSession,
        record: NarrationRun,
        user: AuthenticatedUser | None,
        turn_info: NarrationTurnInfo,
    ) -> MemoryProposalResultResponse | None:
        """Choose the UC-07 suggestion for a deferred general-chat run once its route is known."""
        prepared = record.prepared
        if not record.defer_suggestion or user is None or user.user_id != record.owner:
            return None
        if prepared is not None and (
            turn_info.route == "knowledge" or _is_sensitive_input(prepared)
        ):
            target: PreparedMemoryInput | None = (
                prepared if prepared.candidates or prepared.needs_clarification else None
            )
        elif turn_info.proposal_issued and turn_info.deferred_prepared is not None:
            target = turn_info.deferred_prepared if turn_info.deferred_prepared.candidates else None
        else:
            target = None
        if target is None:
            return None
        suggestion = await MemoryProposalService(MemoryService(database)).suggest_for_input(
            user, target, trip_id=None
        )
        if suggestion is not None:
            record.proposer_jti = user.jti
        return suggestion

    def _run_view(self, record: NarrationRun) -> NarrationRunResponse:
        response = record.response
        suggestion = response.memory_suggestion
        if suggestion is not None:
            now = datetime.now(UTC)
            if any(item.confirmation_expires_at <= now for item in suggestion.proposals):
                record.response = response.model_copy(update={"memory_suggestion": None})
                return record.response
            if (
                self._user is None
                or self._user.user_id != record.owner
                or self._user.jti != record.proposer_jti
            ):
                return response.model_copy(update={"memory_suggestion": None})
        return response

    @staticmethod
    async def _execute_run(
        record: NarrationRun,
        body: NarrationRequest,
        user: AuthenticatedUser | None = None,
        *,
        propagate_http_error: bool = False,
    ) -> None:
        deadline = asyncio.timeout(180)

        async def progress(stage: NarrationStage) -> None:
            record.touched = monotonic()
            if record.response.current_stage != stage or not record.response.progress:
                record.response = record.response.model_copy(
                    update={
                        "current_stage": stage,
                        "progress": (*record.response.progress, NarrationProgress(stage=stage)),
                    }
                )

        async def plan_progress(update: PlanProgressDTO) -> None:
            record.touched = monotonic()
            record.response = record.response.model_copy(update={"plan_progress": update})

        turn_info = NarrationTurnInfo()
        suggestion: MemoryProposalResultResponse | None = None
        try:
            async with get_sessionmaker()() as database:
                async with deadline:
                    narrate = NarrationService(database, user=user).narrate
                    parameters = signature(narrate).parameters
                    if "on_plan_progress" in parameters or any(
                        parameter.kind == Parameter.VAR_KEYWORD for parameter in parameters.values()
                    ):
                        result = await narrate(
                            body,
                            record.owner,
                            on_progress=progress,
                            on_plan_progress=plan_progress,
                            turn_info=turn_info,
                        )
                    else:
                        result = await narrate(body, record.owner, on_progress=progress)
                    suggestion = await NarrationService._deferred_suggestion(
                        database, record, user, turn_info
                    )
            record.response = record.response.model_copy(
                update={
                    **({"memory_suggestion": suggestion} if suggestion is not None else {}),
                    "status": "failed"
                    if result.status in {"generation_failed", "provider_unavailable"}
                    else "completed",
                    "result": result,
                    "plan_proposal": result.plan_proposal,
                    "created_plans": result.created_plans,
                    "plan_job": result.plan_job,
                    "current_stage": "responding",
                }
            )
        except asyncio.CancelledError:
            record.response = record.response.model_copy(update={"status": "cancelled"})
            raise
        except ChatPlanCapacityError:
            if propagate_http_error:
                raise
            record.plan_capacity_rejected = True
            record.response = record.response.model_copy(update={"status": "failed"})
        except HTTPException:
            if propagate_http_error:
                raise
            record.response = record.response.model_copy(update={"status": "failed"})
        except Exception:
            record.response = record.response.model_copy(update={"status": "failed"})
        finally:
            record.touched = monotonic()

    async def narrate(
        self,
        body: NarrationRequest,
        subject: str,
        *,
        on_progress: ProgressSink | None = None,
        on_plan_progress: PlanProgressSink | None = None,
        turn_info: NarrationTurnInfo | None = None,
    ) -> NarrationResponse:
        if on_progress is not None:
            await on_progress("resolving")
        destinations = DestinationRegistry()
        try:
            destinations.get(body.destination_id)
            prepared, question = _public_question(body)
        except (ToolError, ValueError):
            raise HTTPException(422, "Invalid or private narration input") from None
        scope = body.poi_ids or ((body.poi_id,) if body.poi_id else ())
        if any(not poi.startswith(f"{body.destination_id}:poi:") for poi in scope):
            raise HTTPException(422, "POI does not belong to the destination")
        general_chat = _general_chat(body)
        if LEGACY_CHAT_PLAN_CUTOVER:
            checked_session = await self._session(
                body.agent_session_id, subject, body.destination_id, general_chat=general_chat
            )
            await self._enforce_legacy_cutover(body, subject, session=checked_session)
            general_chat = False
        reminder: str | None = None
        plan_text = question
        if plan_text is None and prepared.only_preferences and prepared.safe_text:
            plan_text = prepared.safe_text
        if general_chat and (plan_text is not None or body.action is not None):
            session = await self._session(
                body.agent_session_id, subject, body.destination_id, general_chat=True
            )
            if session is not None and session.trip_id is not None:
                general_chat = False
                if body.action is not None:
                    raise HTTPException(409, "Plan actions require a general chat session")
            else:
                planning = await self._plan_turn(
                    body,
                    subject,
                    plan_text or PRIVATE_INPUT_PLACEHOLDER,
                    destinations,
                    on_progress,
                    on_plan_progress,
                    turn_info=turn_info,
                    prepared=prepared,
                )
                if isinstance(planning, NarrationResponse):
                    return planning
                reminder = planning.reminder
        if question is None:
            reply_language = body.preferred_language if body.language == "auto" else body.language
            if body.intent == "knowledge":
                # Place Q&A separates safe redaction from memory proposals: never invoke
                # MemoryProposalService or RAG for pure private/preference input.
                result = NarrationResponse(
                    run_id=uuid4(),
                    destination_id=body.destination_id,
                    language=reply_language,
                    status="completed",
                    outcome="out_of_scope",
                    answer=PLACE_QA_OUT_OF_SCOPE_NOTICE,
                    citations=(),
                    insufficient_evidence=False,
                    retryable=False,
                    progress=(NarrationProgress(stage="responding"),),
                    poi_ids=(),
                )
                session = await self._session(
                    body.agent_session_id,
                    subject,
                    body.destination_id,
                    for_update=True,
                    general_chat=False,
                )
                if session is not None:
                    safe_text = (
                        PRIVATE_INPUT_PLACEHOLDER
                        if prepared.redacted
                        else (prepared.safe_text or PRIVATE_INPUT_PLACEHOLDER)
                    )
                    request_intent = await self._knowledge_request_intent(
                        session, subject, general_chat
                    )
                    self._save_messages(
                        session,
                        subject,
                        safe_text,
                        result,
                        {
                            "intent": "out_of_scope",
                            "outcome": "out_of_scope",
                            "request_intent": request_intent,
                        },
                    )
                    try:
                        await self._db.commit()
                    except Exception:
                        await self._db.rollback()
                        raise
                return result
            result = NarrationResponse(
                run_id=uuid4(),
                destination_id=body.destination_id,
                language=reply_language,
                status="completed",
                answer=None,
                citations=(),
                insufficient_evidence=False,
                retryable=False,
                progress=(),
            )
            session = await self._session(
                body.agent_session_id,
                subject,
                body.destination_id,
                for_update=True,
                general_chat=False,
            )
            if session is not None:
                safe_text = prepared.safe_text or PRIVATE_INPUT_PLACEHOLDER
                request_intent = await self._knowledge_request_intent(
                    session, subject, general_chat
                )
                self._save_messages(
                    session,
                    subject,
                    safe_text,
                    result,
                    {"memory_only": True, "request_intent": request_intent},
                )
                try:
                    await self._db.commit()
                except Exception:
                    await self._db.rollback()
                    raise
            return result
        session = await self._session(
            body.agent_session_id, subject, body.destination_id, general_chat=False
        )
        turns = (
            await self._recent_turns(body.agent_session_id, subject, body.destination_id)
            if session
            else ()
        )
        trip_id = session.trip_id if session else None
        await self._db.rollback()

        context = AuthenticatedRunContext(
            user_id=subject,
            destination_id=body.destination_id,
            agent_session_id=body.agent_session_id,
            trip_id=trip_id,
        )
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        fallback_language = body.preferred_language if body.language == "auto" else body.language

        async def _commit_traces_only() -> None:
            if not events:
                return
            try:
                sink = DatabaseTraceSink(self._db, subject)
                await write_trace_events(sink, events)
                await self._db.commit()
            except Exception:
                await self._db.rollback()
                raise

        try:
            try:
                runtime = create_agent_runtime(context=context, session=self._db, trace_sink=buffer)
            except ValueError:
                raise NarrationConfigurationError from None
            decision = await PlaceQaGraph(runtime).classify(
                question,
                poi_ids=scope,
                history=turns,
            )
        except NarrationConfigurationError:
            await TraceRecorder(context, buffer).record(
                node="narration_configuration",
                event_type="error",
                started=perf_counter(),
                status="unavailable",
                metadata={"code": "unavailable"},
            )
            await _commit_traces_only()
            return NarrationResponse(
                run_id=context.run_id,
                destination_id=body.destination_id,
                language=fallback_language,
                status="provider_unavailable",
                answer=None,
                citations=(),
                insufficient_evidence=False,
                retryable=False,
                progress=(),
            )
        except ToolError as error:
            # Never fall back to knowledge/RAG on classifier schema or provider errors.
            await _commit_traces_only()
            if error.code == "invalid_data":
                return NarrationResponse(
                    run_id=context.run_id,
                    destination_id=body.destination_id,
                    language=fallback_language,
                    status="generation_failed",
                    answer=None,
                    citations=(),
                    insufficient_evidence=False,
                    retryable=True,
                    progress=(),
                )
            return NarrationResponse(
                run_id=context.run_id,
                destination_id=body.destination_id,
                language=fallback_language,
                status="provider_unavailable",
                answer=None,
                citations=(),
                insufficient_evidence=False,
                retryable=True,
                error_code="timeout" if error.code == "timeout" else None,
                progress=(),
            )

        if decision.route == "out_of_scope":
            notice = place_qa_notice_for(decision, language=fallback_language)
            result = NarrationResponse(
                run_id=context.run_id,
                destination_id=body.destination_id,
                language=fallback_language,
                status="completed",
                outcome="out_of_scope",
                answer=notice,
                citations=(),
                insufficient_evidence=False,
                retryable=False,
                progress=(NarrationProgress(stage="responding"),),
                poi_ids=(),
            )
            try:
                session = await self._session(
                    body.agent_session_id,
                    subject,
                    body.destination_id,
                    for_update=True,
                    general_chat=False,
                )
                if session is not None:
                    request_intent = await self._knowledge_request_intent(
                        session, subject, general_chat
                    )
                    self._save_messages(
                        session,
                        subject,
                        question,
                        result,
                        {
                            "intent": "out_of_scope",
                            "outcome": "out_of_scope",
                            "request_intent": request_intent,
                        },
                    )
                sink = DatabaseTraceSink(self._db, subject)
                await write_trace_events(sink, events)
                await self._db.commit()
            except Exception:
                await self._db.rollback()
                raise
            return result

        if decision.route == "clarification":
            if body.agent_session_id is not None and trip_id is None:
                await self._interrupt_plan_approval(body, subject)
            await _commit_traces_only()
            clarify_answer = decision.clarification_message or (
                PLACE_QA_CLARIFICATION_DEFAULT_EN
                if fallback_language == "en"
                else PLACE_QA_CLARIFICATION_DEFAULT_VI
            )
            return NarrationResponse(
                run_id=context.run_id,
                destination_id=body.destination_id,
                language=fallback_language,
                status="needs_clarification",
                outcome="clarification",
                answer=clarify_answer,
                citations=(),
                insufficient_evidence=False,
                retryable=False,
                progress=(),
                poi_ids=(),
            )

        # Only knowledge route reaches POI resolution and RAG.
        effective_question = decision.extracted_question or question
        try:
            resolution = resolve_narration(
                body,
                effective_question,
                destinations.list_pois(body.destination_id),
                [item.model_dump() for item in destinations.catalog()],
                turns,
            )
        except ValueError:
            raise HTTPException(422, "Invalid narration scope") from None

        clarification = resolution.clarification
        if clarification:
            if resolution.outside_scope:
                await _commit_traces_only()
                return NarrationResponse(
                    run_id=context.run_id,
                    destination_id=body.destination_id,
                    language=resolution.language,
                    status="completed",
                    outcome="out_of_scope",
                    answer=(
                        PLACE_QA_TRIP_GUIDANCE_EN
                        if resolution.language == "en"
                        else PLACE_QA_TRIP_GUIDANCE_VI
                    ),
                    citations=(),
                    insufficient_evidence=False,
                    retryable=False,
                    progress=(NarrationProgress(stage="responding"),),
                    poi_ids=(),
                )
            if body.agent_session_id is not None and trip_id is None:
                await self._interrupt_plan_approval(body, subject)
            await _commit_traces_only()
            return NarrationResponse(
                run_id=context.run_id,
                destination_id=body.destination_id,
                language=resolution.language,
                status="needs_clarification",
                outcome="clarification",
                answer=clarification,
                citations=(),
                insufficient_evidence=False,
                retryable=False,
                progress=(),
                poi_ids=resolution.poi_ids,
                clarification_options=resolution.options,
                suggested_destination_id=resolution.suggested_destination,
            )

        try:
            async with narration_graph(runtime, destinations) as graph:
                place_qa = PlaceQaGraph(
                    runtime,
                    destinations=destinations,
                    narration_graph=graph,
                )
                result = await place_qa.answer(
                    decision,
                    question=resolution.question,
                    language=resolution.language,
                    mode=body.mode,
                    poi_ids=resolution.poi_ids,
                    on_progress=on_progress,
                )
        except NarrationConfigurationError:
            await TraceRecorder(context, buffer).record(
                node="narration_configuration",
                event_type="error",
                started=perf_counter(),
                status="unavailable",
                metadata={"code": "unavailable"},
            )
            result = NarrationResponse(
                run_id=context.run_id,
                destination_id=body.destination_id,
                language=resolution.language,
                status="provider_unavailable",
                answer=None,
                citations=(),
                insufficient_evidence=False,
                retryable=False,
                progress=(),
            )
        except ToolError:
            raise HTTPException(503, "Narration is unavailable") from None

        if result.status in {"completed", "insufficient_evidence"}:
            result = result.model_copy(update={"outcome": "knowledge"})
        if reminder and result.answer and result.status in {"completed", "insufficient_evidence"}:
            result = result.model_copy(update={"answer": f"{result.answer}\n\n{reminder}"})
        try:
            if result.answer is not None:
                session = await self._session(
                    body.agent_session_id,
                    subject,
                    body.destination_id,
                    for_update=True,
                    general_chat=False,
                )
                if session is not None:
                    request_intent = await self._knowledge_request_intent(
                        session, subject, general_chat
                    )
                    self._save_messages(
                        session,
                        subject,
                        question,
                        result,
                        {
                            "poi_ids": list(resolution.poi_ids),
                            "resolved_question": resolution.question,
                            "intent": "knowledge",
                            "outcome": "knowledge",
                            "request_intent": request_intent,
                        },
                    )
            sink = DatabaseTraceSink(self._db, subject)
            await write_trace_events(sink, events)
            await self._db.commit()
        except Exception:
            await self._db.rollback()
            raise
        return result

    async def _interrupt_plan_approval(self, body: NarrationRequest, subject: str) -> None:
        session_id = body.agent_session_id
        assert session_id is not None
        await self._session(
            session_id, subject, body.destination_id, for_update=True, general_chat=False
        )
        row, state = await self._latest_plan_state(session_id, subject)
        if self._mark_plan_approval_interrupted(row, state):
            await self._db.commit()
        else:
            await self._db.rollback()

    @staticmethod
    def _mark_plan_approval_interrupted(
        row: MessageModel | None, state: PlanIntakeState | None
    ) -> bool:
        if (
            row is not None
            and state is not None
            and state.proposal is not None
            and state.proposal.status in {"awaiting_approval", "approved"}
            and state.proposal_expires_at is not None
            and state.proposal_expires_at > datetime.now(UTC)
            and not row.metadata_json.get(PLAN_APPROVAL_INTERRUPTED)
        ):
            row.metadata_json = {**row.metadata_json, PLAN_APPROVAL_INTERRUPTED: True}
            return True
        return False

    async def _knowledge_only_session(self, session_id: UUID, subject: str) -> bool:
        metadata = MessageModel.metadata_json
        messages = select(MessageModel.message_id).where(
            MessageModel.agent_session_id == session_id, MessageModel.user_id == subject
        )
        general_chat = messages.where(
            or_(
                metadata["request_intent"].astext == "auto",
                metadata["intent"].astext == "trip",
                metadata["plan_chat_state"].astext.is_not(None),
            )
        ).exists()
        return await self._db.scalar(select(messages.exists() & ~general_chat)) is True

    async def _knowledge_request_intent(
        self, session: AgentSessionModel, subject: str, general_chat: bool
    ) -> Literal["auto", "knowledge"]:
        if (
            general_chat
            and getattr(session, "trip_id", None) is None
            and not await self._knowledge_only_session(session.agent_session_id, subject)
        ):
            return "auto"
        return "knowledge"

    async def _latest_message(self, session_id: UUID, subject: str) -> MessageModel | None:
        return await self._db.scalar(
            select(MessageModel)
            .where(
                MessageModel.agent_session_id == session_id,
                MessageModel.user_id == subject,
                MessageModel.metadata_json.contains({"background_plan_delivery": True}).is_not(
                    true()
                ),
            )
            .order_by(MessageModel.created_at.desc(), MessageModel.message_id.desc())
            .limit(1)
            .execution_options(populate_existing=True)
        )

    async def _latest_plan_state(
        self, session_id: UUID, subject: str
    ) -> tuple[MessageModel | None, PlanIntakeState | None]:
        row = await self._db.scalar(
            select(MessageModel)
            .where(
                MessageModel.agent_session_id == session_id,
                MessageModel.user_id == subject,
                MessageModel.role == "assistant",
                MessageModel.metadata_json.has_key("plan_chat_state"),
            )
            .order_by(MessageModel.created_at.desc(), MessageModel.message_id.desc())
            .limit(1)
            .execution_options(populate_existing=True)
        )
        if row is None:
            return None, None
        state = read_plan_state(row.metadata_json.get("plan_chat_state"))
        return row, state if isinstance(state, PlanIntakeState) else None

    async def _plan_turn(
        self,
        body: NarrationRequest,
        subject: str,
        question: str,
        destinations: DestinationRegistry,
        on_progress: ProgressSink | None,
        on_plan_progress: PlanProgressSink | None,
        *,
        turn_info: NarrationTurnInfo | None = None,
        prepared: PreparedMemoryInput | None = None,
    ) -> NarrationResponse | RouteToKnowledge:
        session_id = body.agent_session_id
        assert session_id is not None
        language = body.preferred_language if body.language == "auto" else body.language
        english = language == "en"
        run_id = uuid4()
        stages: list[NarrationProgress] = []

        async def progress(stage: NarrationStage) -> None:
            stages.append(NarrationProgress(stage=stage))
            if on_progress:
                await on_progress(stage)

        def reply(
            answer: str,
            *,
            status: NarrationStatus = "completed",
            proposal: PlanProposalDTO | None = None,
            cards: tuple[PlanBoardCardDTO, ...] = (),
            persisted: bool | None = None,
            plan_job: ChatPlanJobDTO | None = None,
        ) -> NarrationResponse:
            return NarrationResponse(
                run_id=run_id,
                destination_id=body.destination_id,
                language=language,
                status=status,
                answer=answer,
                citations=(),
                insufficient_evidence=False,
                retryable=status == "provider_unavailable",
                progress=tuple(stages),
                persisted=persisted,
                plan_proposal=proposal,
                created_plans=cards,
                plan_job=plan_job,
            )

        events: list[TraceEvent] = []

        async def save_events() -> None:
            sink = DatabaseTraceSink(self._db, subject)
            await write_trace_events(sink, events)

        async def inactive() -> NarrationResponse:
            await self._db.rollback()
            return reply(
                "This proposal is no longer active."
                if english
                else "Đề xuất này không còn hiệu lực.",
                persisted=False,
            )

        async def proposal_is_adjacent(row: MessageModel) -> bool:
            latest = await self._latest_message(session_id, subject)
            return (
                latest is not None
                and latest.message_id == row.message_id
                and not row.metadata_json.get(PLAN_APPROVAL_INTERRUPTED)
            )

        user_message_id = uuid4()

        def save_turn(
            session: AgentSessionModel,
            result: NarrationResponse,
            assistant_metadata: dict | None = None,
        ) -> None:
            message_id = self._save_messages(
                session,
                subject,
                question,
                result,
                {"intent": "trip", "request_intent": "auto"},
                keep_scope=True,
                assistant_metadata=assistant_metadata,
                user_message_id=user_message_id,
            )
            if turn_info is not None:
                turn_info.route = "plan"
                turn_info.user_message_id = message_id

        async def finish_action(
            session: AgentSessionModel,
            row: MessageModel,
            state: PlanIntakeState,
            proposal: PlanProposalDTO,
            action: Literal["approve_plan", "cancel_plan"],
        ) -> NarrationResponse:
            resolved = proposal.model_copy(
                update={"status": "approved" if action == "approve_plan" else "cancelled"}
            )
            if action == "cancel_plan":
                self._resolve_proposal(row, state, resolved)
                await save_events()
                result = reply(
                    "Plan proposal cancelled." if english else "Đã huỷ đề xuất kế hoạch.",
                    proposal=resolved,
                )
                save_turn(session, result)
                await self._db.commit()
                return result
            factory = get_sessionmaker()
            await save_events()
            job = CHAT_PLAN_JOBS.reserve(subject, session_id, resolved, language)
            try:
                self._resolve_proposal(row, state, resolved)
                result = reply(
                    "I’ll create your draft plan in the background."
                    if english
                    else "Mình sẽ tạo kế hoạch nháp trong nền.",
                    proposal=resolved,
                    plan_job=job,
                    persisted=True,
                )
                save_turn(session, result, {"plan_job_id": str(job.job_id)})
            except Exception:
                CHAT_PLAN_JOBS.release(job.job_id)
                raise
            settled_job = await CHAT_PLAN_JOBS.commit_approval(
                job.job_id, resolved, run_id, self._db, factory
            )
            return result.model_copy(update={"plan_job": settled_job})

        session = await self._session(
            session_id,
            subject,
            body.destination_id,
            for_update=body.action is not None,
            general_chat=True,
        )
        assert session is not None
        if session.trip_id is not None or await self._knowledge_only_session(session_id, subject):
            if body.action is not None:
                raise HTTPException(409, "Plan actions require a general chat session")
            return RouteToKnowledge(None)
        row, state = await self._latest_plan_state(session_id, subject)
        previous_id = row.message_id if row else None
        now = datetime.now(UTC)
        active = state if draft_is_active(state, now) else None
        proposal = active.proposal if proposal_is_open(active, now) and active else None
        if body.action is not None:
            if (
                row is None
                or active is None
                or proposal is None
                or (body.proposal_id is not None and body.proposal_id != proposal.proposal_id)
            ):
                return await inactive()
            return await finish_action(session, row, active, proposal, body.action)

        pending_proposal_status: PendingProposalStatus = "none"
        if row is not None and proposal is not None:
            pending_proposal_status = (
                "awaiting_approval_adjacent"
                if await proposal_is_adjacent(row)
                else "awaiting_approval_interrupted"
            )
        recent = await self._recent_turns_for_plan(session_id, subject)
        await self._db.rollback()
        context = AuthenticatedRunContext(
            user_id=subject, agent_session_id=session_id, trip_id=None, run_id=run_id
        )

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        async def read_preferences(destination: str | None) -> UserPreferenceSnapshot:
            await progress("retrieving_preferences")
            bound = context.model_copy(update={"destination_id": destination})
            started = perf_counter()
            try:
                snapshot = await GetUserPreferencesTool(self._db)(bound)
            finally:
                await self._db.rollback()
            await TraceRecorder(bound, buffer).record(
                node="get_user_preferences",
                event_type="tool_call",
                started=started,
                status="success",
                metadata={"tool_name": "get_user_preferences", "permission": "read"},
            )
            return snapshot

        try:
            runtime = create_agent_runtime(context=context, session=self._db, trace_sink=buffer)
            outcome = await run_plan_intake(
                runtime, destinations, question, state, recent, language, read_preferences, now
            )
        except (ValueError, ToolError):
            if active is None:
                return RouteToKnowledge(None)
            return reply(
                "Planning is temporarily unavailable."
                if english
                else "Tính năng lập kế hoạch tạm thời không khả dụng.",
                status="provider_unavailable",
            )
        kind = outcome.kind
        if kind == "knowledge":
            pending = pending_question_for(active, destinations, language)
            return RouteToKnowledge(
                f"{'Back to your plan' if english else 'Quay lại kế hoạch'}: {pending}"
                if pending
                else None
            )

        if kind in {"approve", "cancel"} and proposal is not None:
            session = await self._session(
                session_id, subject, body.destination_id, for_update=True, general_chat=True
            )
            assert session is not None
            if pending_proposal_status == "awaiting_approval_adjacent":
                current_row, current = await self._latest_plan_state(session_id, subject)
                current_proposal = current.proposal if current else None
                if (
                    current_row is None
                    or current_row.message_id != previous_id
                    or current is None
                    or current_proposal is None
                    or not proposal_is_open(current, datetime.now(UTC))
                    or current_proposal.proposal_id != proposal.proposal_id
                ):
                    return await inactive()
                if await proposal_is_adjacent(current_row):
                    action: Literal["approve_plan", "cancel_plan"] = (
                        "approve_plan" if kind == "approve" else "cancel_plan"
                    )
                    return await finish_action(
                        session, current_row, current, current_proposal, action
                    )

            await progress("clarifying")
            result = reply(
                "There is a pending plan proposal earlier in this conversation. "
                "Please use the Approve or Cancel button on that proposal card."
                if english
                else "Bạn đang có đề xuất kế hoạch chờ xác nhận trước đó. "
                "Vui lòng nhấn nút Đồng ý tạo kế hoạch hoặc Huỷ trực tiếp trên thẻ đề xuất.",
                status="needs_clarification",
                persisted=True,
            )
            save_turn(session, result)
            await save_events()
            await self._db.commit()
            return result

        updated: PlanIntakeState | None = None
        keep_state = False
        if kind == "saved_trip":
            keep_state = True
            result = reply(
                "I can't read saved trips here. Open the trip in the Plans tab and tap Ask AI."
                if english
                else "Mình chưa đọc được chuyến đã lưu ở đây. "
                "Hãy mở chuyến đó trong tab Kế hoạch và bấm Hỏi AI."
            )
        elif kind == "cancel":
            result = reply(
                "Cancelled the plan in progress." if english else "Đã huỷ kế hoạch đang lập."
            )
        else:
            updated = outcome.state
            assert updated is not None
            if prepared is not None and prepared.candidates and not _is_sensitive_input(prepared):
                updated = updated.model_copy(
                    update={
                        "preference_message_ids": (
                            *updated.preference_message_ids,
                            user_message_id,
                        )
                    }
                )
            if outcome.spec is None:
                await progress("clarifying")
                result = reply(outcome.question or "", status="needs_clarification", persisted=True)
            else:
                await progress("proposing_plan")
                new_proposal = PlanProposalDTO(
                    proposal_id=uuid4(),
                    status="awaiting_approval",
                    plan_count=1,
                    plans=(outcome.spec,),
                )
                updated = updated.model_copy(
                    update={
                        "proposal": new_proposal,
                        "proposal_expires_at": now + PROPOSAL_TTL,
                    }
                )
                result = reply(
                    _proposal_summary(new_proposal, language, destinations), proposal=new_proposal
                )
                if turn_info is not None:
                    turn_info.proposal_issued = True
                    turn_info.deferred_prepared = await self._preference_inputs(
                        session_id,
                        subject,
                        updated.preference_message_ids,
                        prepared if prepared and prepared.candidates else None,
                        updated.draft.destination_id,
                    )

        session = await self._session(
            session_id, subject, body.destination_id, for_update=True, general_chat=True
        )
        assert session is not None
        current_row, current = await self._latest_plan_state(session_id, subject)
        if (current_row.message_id if current_row else None) != previous_id or current != state:
            await self._db.rollback()
            raise HTTPException(409, "The plan proposal changed; reload the conversation")
        if not keep_state and current_row is not None and current and current.proposal:
            if current.proposal.status == "awaiting_approval":
                self._resolve_proposal(
                    current_row,
                    current,
                    current.proposal.model_copy(
                        update={"status": "superseded" if proposal else "expired"}
                    ),
                )
        save_turn(
            session,
            result,
            None
            if keep_state
            else {"plan_chat_state": updated.model_dump(mode="json") if updated else None},
        )
        await save_events()
        await self._db.commit()
        return result

    async def _preference_inputs(
        self,
        session_id: UUID,
        subject: str,
        message_ids: tuple[UUID, ...],
        current: PreparedMemoryInput | None,
        destination_id: str | None,
    ) -> PreparedMemoryInput | None:
        """Re-read stored (already redacted) preference turns for a fresh UC-07 proposal."""
        wanted = set(message_ids)
        inputs: list[PreparedMemoryInput] = []
        if wanted:
            rows = await self._db.execute(
                select(MessageModel).where(
                    MessageModel.agent_session_id == session_id,
                    MessageModel.user_id == subject,
                    MessageModel.message_id.in_(wanted),
                )
            )
            for row in rows.scalars().all():
                if isinstance(row, MessageModel) and row.message_id in wanted:
                    item = prepare_memory_input(row.content, destination_id)
                    if item.candidates and not _is_sensitive_input(item):
                        inputs.append(item)
        if current is not None and not _is_sensitive_input(current):
            inputs.append(current)
        return combine_memory_inputs(*inputs) if inputs else None

    async def _recent_turns_for_plan(
        self, session_id: UUID, subject: str
    ) -> tuple[tuple[Literal["user", "assistant"], str], ...]:
        rows = await self._db.execute(
            select(MessageModel)
            .where(
                MessageModel.agent_session_id == session_id,
                MessageModel.user_id == subject,
                MessageModel.role.in_(("user", "assistant")),
                MessageModel.metadata_json.contains({"background_plan_delivery": True}).is_not(
                    true()
                ),
            )
            .order_by(MessageModel.created_at.desc(), MessageModel.message_id.desc())
            .limit(RECENT_PLAN_TURNS)
        )
        items = [
            row
            for row in rows.scalars().all()
            if isinstance(row, MessageModel) and row.role in ("user", "assistant")
        ]
        return tuple(
            (cast(Literal["user", "assistant"], row.role), row.content[:RECENT_TURN_CHARS])
            for row in reversed(items)
        )

    @staticmethod
    def _resolve_proposal(
        row: MessageModel, state: PlanIntakeState, proposal: PlanProposalDTO
    ) -> None:
        row.metadata_json = {
            **row.metadata_json,
            "plan_chat_state": state.model_copy(update={"proposal": proposal}).model_dump(
                mode="json"
            ),
            "plan_proposal": proposal.model_dump(mode="json"),
        }

    async def _recent_turns(
        self, session_id: UUID | None, subject: str, destination_id: str
    ) -> tuple[NarrationTurn, ...]:
        rows = await self._db.execute(
            select(MessageModel)
            .join(
                AgentSessionModel,
                MessageModel.agent_session_id == AgentSessionModel.agent_session_id,
            )
            .where(
                MessageModel.agent_session_id == session_id,
                MessageModel.user_id == subject,
                MessageModel.role == "user",
                AgentSessionModel.user_id == subject,
                AgentSessionModel.destination_id == destination_id,
            )
            .order_by(MessageModel.created_at.desc(), MessageModel.message_id.desc())
            .limit(6)
        )
        return tuple(
            NarrationTurn(row.content, row.metadata_json or {})
            for row in rows.scalars().all()
            if not (row.metadata_json or {}).get("memory_only")
            and (row.metadata_json or {}).get("intent") not in {"trip", "out_of_scope"}
            and (row.metadata_json or {}).get("outcome") != "out_of_scope"
        )

    async def _session(
        self,
        session_id: UUID | None,
        subject: str,
        destination_id: str,
        *,
        for_update: bool = False,
        general_chat: bool = False,
    ) -> AgentSessionModel | None:
        if session_id is None:
            return None
        query = select(AgentSessionModel).where(
            AgentSessionModel.agent_session_id == session_id,
            AgentSessionModel.user_id == subject,
            AgentSessionModel.status == "active",
            AgentSessionModel.kind == "place_qa",
        )
        if for_update:
            query = query.with_for_update().execution_options(populate_existing=True)
        session = (await self._db.execute(query)).scalar_one_or_none()
        if session is None:
            raise HTTPException(404, "Agent session not found")
        if (
            (not general_chat or session.trip_id is not None)
            and session.destination_id is not None
            and session.destination_id != destination_id
        ):
            raise HTTPException(409, "Agent session destination conflict")
        return session

    def _save_messages(
        self,
        session: AgentSessionModel,
        subject: str,
        question: str,
        result: NarrationResponse,
        context_metadata: dict | None = None,
        *,
        keep_scope: bool = False,
        assistant_metadata: dict | None = None,
        user_message_id: UUID | None = None,
    ) -> UUID:
        now = datetime.now(UTC)
        if session.updated_at is not None and now <= session.updated_at:
            now = session.updated_at + timedelta(microseconds=1)
        if not keep_scope or session.destination_id is None:
            session.destination_id = result.destination_id
        session.updated_at = now if result.answer is None else now + timedelta(microseconds=1)
        user_message_id = user_message_id or uuid4()
        messages = [
            MessageModel(
                message_id=user_message_id,
                agent_session_id=session.agent_session_id,
                user_id=subject,
                role="user",
                content=question,
                citations_json=[],
                metadata_json={"language": result.language, **(context_metadata or {})},
                run_id=str(result.run_id),
                created_at=now,
            )
        ]
        if result.answer is not None:
            messages.append(
                MessageModel(
                    message_id=uuid4(),
                    agent_session_id=session.agent_session_id,
                    user_id=subject,
                    role="assistant",
                    content=result.answer,
                    citations_json=[
                        citation.model_dump(mode="json") for citation in result.citations
                    ],
                    metadata_json={
                        "language": result.language,
                        "status": result.status,
                        **({"outcome": result.outcome} if result.outcome is not None else {}),
                        **(context_metadata or {}),
                        **(assistant_metadata or {}),
                        **(
                            {"plan_proposal": result.plan_proposal.model_dump(mode="json")}
                            if result.plan_proposal
                            else {}
                        ),
                        **(
                            {
                                "created_plans": [
                                    plan.model_dump(mode="json") for plan in result.created_plans
                                ]
                            }
                            if result.created_plans
                            else {}
                        ),
                    },
                    run_id=str(result.run_id),
                    created_at=session.updated_at,
                )
            )
        self._db.add_all(messages)
        return user_message_id
