import asyncio
import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from time import monotonic, perf_counter
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.tools.get_trip_context.tool import GetTripContextTool
from src.agentic.tools.retrieve_knowledge.tool import public_query
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.narration.graph import ProgressSink, TripEvidence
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
)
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
    touched: float = field(default_factory=monotonic)
    task: asyncio.Task | None = None
    proposer_jti: str | None = None


NARRATION_RUNS: dict[UUID, NarrationRun] = {}


def _public_question(body: NarrationRequest) -> tuple[PreparedMemoryInput, str | None]:
    prepared = prepare_memory_input(body.question, body.destination_id)
    if body.question == PRIVATE_INPUT_PLACEHOLDER or (
        prepared.only_preferences and (prepared.candidates or prepared.needs_clarification)
    ):
        return prepared, None
    return prepared, public_query(prepared.safe_text)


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
        session = await self._session(body.agent_session_id, subject, body.destination_id)
        trip_id = session.trip_id if session is not None else None
        await self._db.rollback()
        now = monotonic()
        for key, record in list(NARRATION_RUNS.items()):
            if record.response.status != "running" and now - record.touched > 900:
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
        )
        NARRATION_RUNS[run_id] = record
        safe_body = body.model_copy(
            update={"question": question or prepared.safe_text or PRIVATE_INPUT_PLACEHOLDER}
        )
        record.task = asyncio.create_task(self._execute_run(record, safe_body))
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
            or monotonic() - record.touched > 900
        ):
            raise HTTPException(404, "Narration run not found or expired")
        await self._session(record.session_id, subject, destination)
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
    async def _execute_run(record: NarrationRun, body: NarrationRequest) -> None:
        async def progress(stage: NarrationStage) -> None:
            if record.response.current_stage != stage or not record.response.progress:
                record.response = record.response.model_copy(
                    update={
                        "current_stage": stage,
                        "progress": (*record.response.progress, NarrationProgress(stage=stage)),
                    }
                )
                record.touched = monotonic()

        try:
            async with get_sessionmaker()() as database:
                result = await asyncio.wait_for(
                    NarrationService(database).narrate(body, record.owner, on_progress=progress),
                    timeout=180,
                )
            record.response = record.response.model_copy(
                update={
                    "status": "failed"
                    if result.status in {"generation_failed", "provider_unavailable"}
                    else "completed",
                    "result": result,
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
        self, body: NarrationRequest, subject: str, *, on_progress: ProgressSink | None = None
    ) -> NarrationResponse:
        if on_progress is not None:
            await on_progress("resolving")
        destinations = DestinationRegistry()
        try:
            destinations.get(body.destination_id)
            prepared, question = _public_question(body)
        except (ToolError, ValueError):
            raise HTTPException(422, "Invalid or private narration input") from None
        if body.poi_id is not None and not body.poi_id.startswith(f"{body.destination_id}:poi:"):
            raise HTTPException(422, "POI does not belong to the destination")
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
                body.agent_session_id, subject, body.destination_id, for_update=True
            )
            if session is not None:
                safe_text = prepared.safe_text or PRIVATE_INPUT_PLACEHOLDER
                self._save_messages(session, subject, safe_text, result, {"memory_only": True})
                try:
                    await self._db.commit()
                except Exception:
                    await self._db.rollback()
                    raise
            return result
        session = await self._session(body.agent_session_id, subject, body.destination_id)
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
        trip_evidence: TripEvidence | None = None
        trip_id = session.trip_id if session else None
        if resolution.use_trip and trip_id is not None:
            try:
                snapshot = await GetTripContextTool(self._db)(
                    AuthenticatedRunContext(
                        user_id=subject, trip_id=trip_id, destination_id=body.destination_id
                    )
                )
            except ToolError:
                raise HTTPException(409, "Saved trip context is unavailable") from None
            # Send only structured schedule facts, not notes, health data, names or preferences.
            schedule = (
                snapshot.itinerary.model_dump(mode="json", exclude={"trip_id"})
                if snapshot.itinerary
                else None
            )
            if schedule:
                for day in schedule["days"]:
                    for slot in day["slots"]:
                        slot.pop("note", None)
                        slot.pop("cost_source", None)
            trip_evidence = TripEvidence(
                text=json.dumps(
                    {
                        "destination_id": body.destination_id,
                        "today": datetime.now(
                            ZoneInfo(destinations.get(body.destination_id).timezone)
                        )
                        .date()
                        .isoformat(),
                        "saved_itinerary": schedule,
                        "confirmation": snapshot.itinerary_confirmation,
                        "completed_slot_ids": snapshot.completed_slot_ids,
                    },
                    ensure_ascii=False,
                )
            )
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
        if resolution.use_trip and trip_id is None:
            clarification = (
                "Hãy mở trợ lý từ một chuyến đi để hỏi về lịch trình của bạn."
                if resolution.language == "vi"
                else "Open the assistant from a trip to ask about your itinerary."
            )
        if resolution.edit_trip:
            clarification = (
                "Để thay đổi lịch trình hoặc đặt chỗ, hãy dùng thao tác riêng và kiểm tra trước khi xác nhận."
                if resolution.language == "vi"
                else "Use the dedicated itinerary or booking action and review it before confirming."
            )
        if clarification:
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
                suggested_action="edit_itinerary"
                if resolution.edit_trip and trip_id is not None
                else None,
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
                    trip_evidence=trip_evidence,
                    knowledge_enabled=not (resolution.use_trip and not resolution.poi_ids),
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
                    body.agent_session_id, subject, body.destination_id, for_update=True
                )
                if session is not None:
                    self._save_messages(
                        session,
                        subject,
                        question,
                        result,
                        {
                            "poi_ids": list(resolution.poi_ids),
                            "resolved_question": resolution.question,
                            "intent": "trip" if resolution.use_trip else "knowledge",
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
        )

    async def _session(
        self,
        session_id: UUID | None,
        subject: str,
        destination_id: str,
        *,
        for_update: bool = False,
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
            query = query.with_for_update()
        session = (await self._db.execute(query)).scalar_one_or_none()
        if session is None:
            raise HTTPException(404, "Agent session not found")
        if session.destination_id is not None and session.destination_id != destination_id:
            raise HTTPException(409, "Agent session destination conflict")
        return session

    def _save_messages(
        self,
        session: AgentSessionModel,
        subject: str,
        question: str,
        result: NarrationResponse,
        context_metadata: dict | None = None,
    ) -> None:
        now = datetime.now(UTC)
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
                    },
                    run_id=str(result.run_id),
                    created_at=session.updated_at,
                )
            )
        self._db.add_all(messages)
