import asyncio
import hashlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from inspect import Parameter, signature
from time import monotonic, perf_counter
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.tools.get_user_preferences.tool import GetUserPreferencesTool
from src.agentic.tools.retrieve_knowledge.tool import public_query
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.narration.graph import ProgressSink
from src.agentic.workflows.plan_chat.contract import (
    PLAN_APPROVAL_INTERRUPTED,
    PREFERRED_POI_LIMIT,
    ChatPlanState,
    PendingProposalStatus,
)
from src.agentic.workflows.plan_chat.graph import run_plan_chat
from src.agentic.workflows.plan_chat.nodes import proposal_profile
from src.db import get_sessionmaker
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import (
    PRIVATE_INPUT_PLACEHOLDER,
    MemoryProposalService,
    PreparedMemoryInput,
    prepare_memory_input,
)
from src.modules.narration.narration_dependency import NarrationConfigurationError, narration_graph
from src.modules.narration.narration_dto import (
    NarrationProgress,
    NarrationRequest,
    NarrationResponse,
    NarrationRunResponse,
    NarrationStage,
    NarrationStatus,
    PlanBoardCardDTO,
    PlanProgressDTO,
    PlanProposalDTO,
    plan_board_preview,
)
from src.modules.trip.trip_planning_service import TripPlanningService
from src.modules.trip.trip_service import TripService
from src.services.destination_registry import DestinationRegistry
from src.services.narration_context import NarrationTurn, resolve_narration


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


NARRATION_RUNS: dict[UUID, NarrationRun] = {}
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
            f"{plan.plan_index}. {plan.title or plan.destination_name}"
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
        [*blocks, "Create these drafts?" if english else "Bạn có đồng ý tạo kế hoạch nháp không?"]
    )


class NarrationService:
    def __init__(self, db: AsyncSession, *, user: AuthenticatedUser | None = None) -> None:
        self._db = db
        self._user = user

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
        record.task = asyncio.create_task(self._execute_run(record, safe_body, self._user))
        if (
            self._user
            and self._user.user_id == subject
            and (prepared.candidates or prepared.needs_clarification)
        ):
            suggestions = MemoryProposalService(MemoryService(self._db))
            suggestion = await suggestions.suggest_for_input(self._user, prepared, trip_id=trip_id)
            record.proposer_jti = self._user.jti
            record.response = record.response.model_copy(update={"memory_suggestion": suggestion})
        return self._run_view(record)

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
        return self._run_view(record)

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
        record: NarrationRun, body: NarrationRequest, user: AuthenticatedUser | None = None
    ) -> None:
        deadline = asyncio.timeout(180)

        async def progress(stage: NarrationStage) -> None:
            record.touched = monotonic()
            if stage == "planning_itinerary" and record.ttl != 1200:
                record.ttl = 1200
                deadline.reschedule(None)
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

        try:
            async with get_sessionmaker()() as database:
                async with deadline:
                    narrate = NarrationService(database, user=user).narrate
                    parameters = signature(narrate).parameters
                    if "on_plan_progress" in parameters or any(
                        parameter.kind == Parameter.VAR_KEYWORD for parameter in parameters.values()
                    ):
                        result = await narrate(
                            body, record.owner, on_progress=progress, on_plan_progress=plan_progress
                        )
                    else:
                        result = await narrate(body, record.owner, on_progress=progress)
            record.response = record.response.model_copy(
                update={
                    "status": "failed"
                    if result.status in {"generation_failed", "provider_unavailable"}
                    else "completed",
                    "result": result,
                    "plan_proposal": result.plan_proposal,
                    "created_plans": result.created_plans,
                    "current_stage": "responding",
                }
            )
        except asyncio.CancelledError:
            record.response = record.response.model_copy(update={"status": "cancelled"})
            raise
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
        if general_chat and (question is not None or body.action is not None):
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
                    question or PRIVATE_INPUT_PLACEHOLDER,
                    destinations,
                    on_progress,
                    on_plan_progress,
                )
                if planning is not None:
                    return planning
        if question is None:
            result = NarrationResponse(
                run_id=uuid4(),
                destination_id=body.destination_id,
                language=body.preferred_language if body.language == "auto" else body.language,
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
        try:
            resolution = resolve_narration(
                body,
                question,
                destinations.list_pois(body.destination_id),
                [item.model_dump() for item in destinations.catalog()],
                turns,
            )
        except ValueError:
            raise HTTPException(422, "Invalid narration scope") from None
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

        clarification = resolution.clarification
        if clarification:
            if body.agent_session_id is not None and trip_id is None:
                await self._interrupt_plan_approval(body, subject)
            return NarrationResponse(
                run_id=context.run_id,
                destination_id=body.destination_id,
                language=resolution.language,
                status="needs_clarification",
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
            try:
                runtime = create_agent_runtime(context=context, session=self._db, trace_sink=buffer)
            except ValueError:
                raise NarrationConfigurationError from None
            async with narration_graph(runtime, destinations) as graph:
                result = await graph.run(
                    resolution.question,
                    None,
                    resolution.language,
                    body.mode,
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
                            "request_intent": request_intent,
                        },
                    )
            sink = DatabaseTraceSink(self._db, subject)
            for event in events:
                await sink(event)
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
        row: MessageModel | None, state: ChatPlanState | None
    ) -> bool:
        if (
            row is not None
            and state is not None
            and state.proposal is not None
            and state.proposal.status in {"awaiting_approval", "approved"}
            and state.expires_at > datetime.now(UTC)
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
            )
            .order_by(MessageModel.created_at.desc(), MessageModel.message_id.desc())
            .limit(1)
            .execution_options(populate_existing=True)
        )

    async def _latest_plan_state(
        self, session_id: UUID, subject: str
    ) -> tuple[MessageModel | None, ChatPlanState | None]:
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
        try:
            return row, ChatPlanState.model_validate(row.metadata_json["plan_chat_state"])
        except ValidationError:
            return row, None

    async def _plan_turn(
        self,
        body: NarrationRequest,
        subject: str,
        question: str,
        destinations: DestinationRegistry,
        on_progress: ProgressSink | None,
        on_plan_progress: PlanProgressSink | None,
    ) -> NarrationResponse | None:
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
            )

        events: list[TraceEvent] = []

        async def save_events() -> None:
            sink = DatabaseTraceSink(self._db, subject)
            for event in events:
                await sink(event)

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

        async def finish_action(
            session: AgentSessionModel,
            row: MessageModel,
            state: ChatPlanState,
            proposal: PlanProposalDTO,
            action: Literal["approve_plan", "cancel_plan"],
        ) -> NarrationResponse:
            resolved = proposal.model_copy(
                update={"status": "approved" if action == "approve_plan" else "cancelled"}
            )
            self._resolve_proposal(row, state, resolved)
            await save_events()
            if action == "cancel_plan":
                result = reply(
                    "Plan proposal cancelled." if english else "Đã huỷ đề xuất kế hoạch.",
                    proposal=resolved,
                )
                self._save_messages(
                    session,
                    subject,
                    question,
                    result,
                    {"intent": "trip", "request_intent": "auto"},
                    keep_scope=True,
                )
                await self._db.commit()
                return result
            await self._db.commit()
            cards, validation_failed = await self._create_chat_plans(
                subject, resolved, language, progress, on_plan_progress
            )
            result = reply(
                self._chat_plan_outcome_answer(
                    cards, validation_failed, resolved.plan_count, language
                ),
                proposal=resolved,
                cards=cards,
                status="completed" if cards else "generation_failed",
            )
            locked_session = await self._session(
                session_id, subject, body.destination_id, for_update=True, general_chat=True
            )
            assert locked_session is not None
            self._save_messages(
                locked_session,
                subject,
                question,
                result,
                {"intent": "trip", "request_intent": "auto"},
                keep_scope=True,
            )
            await self._db.commit()
            return result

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
            return None
        row, state = await self._latest_plan_state(session_id, subject)
        previous_id = row.message_id if row else None
        previous = (
            state
            if state
            and state.expires_at > datetime.now(UTC)
            and (state.proposal is None or state.proposal.status == "awaiting_approval")
            else None
        )
        proposal = previous.proposal if previous else None
        if body.action is not None:
            if (
                row is None
                or previous is None
                or proposal is None
                or (body.proposal_id is not None and body.proposal_id != proposal.proposal_id)
            ):
                return await inactive()
            return await finish_action(session, row, previous, proposal, body.action)

        pending_proposal_status: PendingProposalStatus = "none"
        if row is not None and proposal is not None:
            pending_proposal_status = (
                "awaiting_approval_adjacent"
                if await proposal_is_adjacent(row)
                else "awaiting_approval_interrupted"
            )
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
            intake, plans = await run_plan_chat(
                runtime,
                destinations,
                question,
                previous.intake if previous else None,
                language,
                read_preferences,
                pending_proposal_status=pending_proposal_status,
            )
        except (ValueError, ToolError):
            if previous is None:
                return None
            return reply(
                "Planning is temporarily unavailable."
                if english
                else "Tính năng lập kế hoạch tạm thời không khả dụng.",
                status="provider_unavailable",
            )
        if intake.proposal_action in {"approve", "cancel"} and pending_proposal_status != "none":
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
                    or current_proposal.status != "awaiting_approval"
                    or proposal is None
                    or current_proposal.proposal_id != proposal.proposal_id
                ):
                    return await inactive()
                adjacent = await proposal_is_adjacent(current_row)
                if current.expires_at <= datetime.now(UTC):
                    return await inactive()
                if adjacent:
                    action: Literal["approve_plan", "cancel_plan"] = (
                        "approve_plan" if intake.proposal_action == "approve" else "cancel_plan"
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
            self._save_messages(
                session,
                subject,
                question,
                result,
                {"intent": "trip", "request_intent": "auto"},
                keep_scope=True,
            )
            await save_events()
            await self._db.commit()
            return result
        if intake.intent == "knowledge":
            return None
        updated: ChatPlanState | None = None
        limit_plan_index = intake.preferred_poi_limit_plan_index
        if limit_plan_index is not None:
            await progress("clarifying")
            result = reply(
                f"Plan {limit_plan_index} can have at most {PREFERRED_POI_LIMIT} preferred stops. "
                "Remove at least one stop and try again."
                if english
                else f"Kế hoạch {limit_plan_index} chỉ có thể có tối đa {PREFERRED_POI_LIMIT} điểm ưu tiên. "
                "Vui lòng bỏ bớt ít nhất một điểm rồi thử lại.",
                status="needs_clarification",
                persisted=False,
            )
        elif intake.plan_count > 3:
            await progress("clarifying")
            result = reply(
                "Please choose at most 3 plans." if english else "Vui lòng chọn tối đa 3 kế hoạch.",
                status="needs_clarification",
                persisted=True,
            )
        elif any(plan.profile.route == "unsupported" for plan in plans):
            names = ", ".join(
                item.name_en if english else item.name_vi for item in destinations.catalog()
            )
            result = reply(
                f"Supported destinations: {names}."
                if english
                else f"Hiện chỉ hỗ trợ các điểm đến: {names}.",
                status="unsupported",
            )
        else:
            updated = ChatPlanState(
                intake=intake.model_copy(update={"proposal_action": None}),
                expires_at=datetime.now(UTC) + timedelta(minutes=30),
            )
            specs = tuple(plan.spec for plan in plans if plan.spec)
            if len(specs) != intake.plan_count:
                await progress("clarifying")
                prompts = [
                    (
                        (f"Plan {index}: " if english else f"Kế hoạch {index}: ")
                        if len(plans) > 1
                        else ""
                    )
                    + " ".join(plan.questions)
                    for index, plan in enumerate(plans, start=1)
                    if plan.spec is None
                ]
                result = reply("\n\n".join(prompts), status="needs_clarification", persisted=True)
            else:
                await progress("proposing_plan")
                proposal = PlanProposalDTO(
                    proposal_id=uuid4(),
                    status="awaiting_approval",
                    plan_count=len(specs),
                    plans=specs,
                )
                updated = updated.model_copy(update={"proposal": proposal})
                result = reply(
                    _proposal_summary(proposal, language, destinations), proposal=proposal
                )

        session = await self._session(
            session_id, subject, body.destination_id, for_update=True, general_chat=True
        )
        assert session is not None
        current_row, current = await self._latest_plan_state(session_id, subject)
        if (current_row.message_id if current_row else None) != previous_id or current != state:
            await self._db.rollback()
            raise HTTPException(409, "The plan proposal changed; reload the conversation")
        if limit_plan_index is not None:
            self._mark_plan_approval_interrupted(current_row, current)
            await save_events()
            await self._db.commit()
            return result
        if (
            current_row is not None
            and current
            and current.proposal
            and current.proposal.status == "awaiting_approval"
        ):
            self._resolve_proposal(
                current_row,
                current,
                current.proposal.model_copy(
                    update={"status": "superseded" if previous else "expired"}
                ),
            )
        self._save_messages(
            session,
            subject,
            question,
            result,
            {"intent": "trip", "request_intent": "auto"},
            keep_scope=True,
            assistant_metadata={
                "plan_chat_state": updated.model_dump(mode="json") if updated else None
            },
        )
        await save_events()
        await self._db.commit()
        return result

    @staticmethod
    def _resolve_proposal(
        row: MessageModel, state: ChatPlanState, proposal: PlanProposalDTO
    ) -> None:
        row.metadata_json = {
            **row.metadata_json,
            "plan_chat_state": state.model_copy(update={"proposal": proposal}).model_dump(
                mode="json"
            ),
            "plan_proposal": proposal.model_dump(mode="json"),
        }

    async def _create_chat_plans(
        self,
        subject: str,
        proposal: PlanProposalDTO,
        language: Literal["vi", "en"],
        progress: ProgressSink,
        on_plan_progress: PlanProgressSink | None,
    ) -> tuple[tuple[PlanBoardCardDTO, ...], int]:
        cards: list[PlanBoardCardDTO] = []
        validation_failed = 0
        exclusions: dict[str, set[str]] = {}

        async def reviewing() -> None:
            await progress("reviewing_itinerary")

        try:
            async with asyncio.timeout(600):
                for plan in proposal.plans:
                    if on_plan_progress:
                        await on_plan_progress(
                            PlanProgressDTO(
                                plan_index=plan.plan_index, plan_count=proposal.plan_count
                            )
                        )
                    await progress("planning_itinerary")
                    visited = exclusions.setdefault(plan.destination_id, set())
                    try:
                        itinerary = await TripPlanningService(self._db).create_draft_plan_for_chat(
                            subject,
                            proposal_profile(plan, language),
                            title=plan.title or plan.destination_name,
                            feedback=[item for item in (plan.variation_focus, plan.notes) if item],
                            must_exclude_poi_ids=tuple(sorted(visited)),
                            on_review=reviewing,
                        )
                    except HTTPException as error:
                        await self._db.rollback()
                        if error.status_code == 422:
                            validation_failed += 1
                            continue
                        break
                    except (ToolError, ValueError):
                        await self._db.rollback()
                        break
                    if itinerary.validation_status == "invalid":
                        validation_failed += 1
                        await self._db.rollback()
                        continue
                    needs_attention = (
                        not itinerary.review_complete
                        or itinerary.requires_user_attention
                        or itinerary.has_high_findings
                    )
                    error_message = None
                    if not itinerary.review_complete:
                        error_message = (
                            "The review is incomplete. Check this draft before confirming."
                            if language == "en"
                            else "Đánh giá chưa hoàn tất. Hãy kiểm tra bản nháp trước khi xác nhận."
                        )
                    elif needs_attention:
                        error_message = (
                            "Review findings need your attention before confirmation."
                            if language == "en"
                            else "Cần xem xét kết quả đánh giá trước khi xác nhận."
                        )
                    visited.update(
                        slot.poi_id
                        for day in itinerary.itinerary.days
                        for slot in day.slots
                        if slot.poi_id and not (slot.slot_role or "").startswith("lodging_")
                    )
                    row = await TripService(self._db).get_trip(subject, itinerary.trip_id)
                    cards.append(
                        PlanBoardCardDTO(
                            trip_id=row.trip_id,
                            title=row.title,
                            destination_id=plan.destination_id,
                            start_date=row.start_date,
                            end_date=row.end_date,
                            status="draft",
                            itinerary_confirmation="draft",
                            budget_total_vnd=plan.budget_total_vnd,
                            created_at=row.created_at,
                            validation_status=itinerary.validation_status,
                            review_complete=itinerary.review_complete,
                            requires_user_attention=needs_attention,
                            error_message=error_message,
                            **plan_board_preview(itinerary.itinerary),
                        )
                    )
                    await self._db.rollback()
        except TimeoutError:
            await self._db.rollback()
        except asyncio.CancelledError:
            await self._db.rollback()
            if not cards:
                raise
        return tuple(cards), validation_failed

    @staticmethod
    def _chat_plan_outcome_answer(
        cards: tuple[PlanBoardCardDTO, ...],
        validation_failed: int,
        total: int,
        language: Literal["vi", "en"],
    ) -> str:
        if not cards and not validation_failed:
            return (
                f"Could not create {total}/{total} draft plans. Please try again later."
                if language == "en"
                else f"Không thể tạo {total}/{total} kế hoạch nháp. Vui lòng thử lại sau."
            )
        attention = sum(card.requires_user_attention is True for card in cards)
        reviewed = len(cards) - attention
        failed = total - len(cards)
        if language == "en":
            if reviewed == total:
                return f"Created {reviewed}/{total} draft plans."
            parts = [f"Created {reviewed}/{total} fully reviewed draft plans."] if cards else []
            if attention:
                parts.append(
                    "1 draft needs your attention before confirmation."
                    if attention == 1
                    else f"{attention} drafts need your attention before confirmation."
                )
            if failed:
                parts.append(f"Could not create {failed}/{total} draft plans.")
            if validation_failed:
                draft_label = "draft" if validation_failed == 1 else "drafts"
                parts.append(f"{validation_failed} {draft_label} did not pass validation.")
        else:
            if reviewed == total:
                return f"Đã tạo {reviewed}/{total} kế hoạch nháp."
            parts = (
                [f"Đã tạo {reviewed}/{total} kế hoạch nháp đã được đánh giá đầy đủ."]
                if cards
                else []
            )
            if attention:
                parts.append(f"{attention} kế hoạch nháp cần bạn xem xét trước khi xác nhận.")
            if failed:
                parts.append(f"Không thể tạo {failed}/{total} kế hoạch nháp.")
            if validation_failed:
                parts.append(
                    f"{validation_failed} kế hoạch nháp không vượt qua bước kiểm tra tính hợp lệ."
                )
        return " ".join(parts)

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
            and (row.metadata_json or {}).get("intent") != "trip"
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
    ) -> None:
        now = datetime.now(UTC)
        if session.updated_at is not None and now <= session.updated_at:
            now = session.updated_at + timedelta(microseconds=1)
        if not keep_scope or session.destination_id is None:
            session.destination_id = result.destination_id
        session.updated_at = now if result.answer is None else now + timedelta(microseconds=1)
        messages = [
            MessageModel(
                message_id=uuid4(),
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
