from datetime import UTC, datetime, timedelta
from time import perf_counter
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.tools.retrieve_knowledge.tool import public_query
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.modules.narration.narration_dependency import NarrationConfigurationError, narration_graph
from src.modules.narration.narration_dto import NarrationRequest, NarrationResponse
from src.services.destination_registry import DestinationRegistry


class NarrationService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def narrate(self, body: NarrationRequest, subject: str) -> NarrationResponse:
        destinations = DestinationRegistry()
        try:
            destinations.get(body.destination_id)
            question = public_query(body.question)
        except (ToolError, ValueError):
            raise HTTPException(422, "Invalid or private narration input") from None
        if body.poi_id is not None and not body.poi_id.startswith(f"{body.destination_id}:poi:"):
            raise HTTPException(422, "POI does not belong to the destination")
        await self._session(body.agent_session_id, subject, body.destination_id)
        await self._db.rollback()

        context = AuthenticatedRunContext(
            user_id=subject,
            destination_id=body.destination_id,
            agent_session_id=body.agent_session_id,
            trip_id=None,
        )
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        try:
            try:
                runtime = create_agent_runtime(context=context, session=self._db, trace_sink=buffer)
            except ValueError:
                raise NarrationConfigurationError from None
            async with narration_graph(runtime, destinations) as graph:
                result = await graph.run(question, body.poi_id, body.language, body.mode)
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
                language=body.language,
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
                    self._save_messages(session, subject, question, result)
            sink = DatabaseTraceSink(self._db, subject)
            for event in events:
                await sink(event)
            await self._db.commit()
        except Exception:
            await self._db.rollback()
            raise
        return result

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
        self, session: AgentSessionModel, subject: str, question: str, result: NarrationResponse
    ) -> None:
        assert result.answer is not None
        now = datetime.now(UTC)
        session.destination_id = result.destination_id
        session.updated_at = now + timedelta(microseconds=1)
        self._db.add_all(
            [
                MessageModel(
                    message_id=uuid4(),
                    agent_session_id=session.agent_session_id,
                    user_id=subject,
                    role="user",
                    content=question,
                    citations_json=[],
                    metadata_json={},
                    run_id=str(result.run_id),
                    created_at=now,
                ),
                MessageModel(
                    message_id=uuid4(),
                    agent_session_id=session.agent_session_id,
                    user_id=subject,
                    role="assistant",
                    content=result.answer,
                    citations_json=[
                        citation.model_dump(mode="json") for citation in result.citations
                    ],
                    metadata_json={"language": result.language, "status": result.status},
                    run_id=str(result.run_id),
                    created_at=session.updated_at,
                ),
            ]
        )
