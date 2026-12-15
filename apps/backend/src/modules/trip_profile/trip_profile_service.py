"""UC-01 intake and versioned trip persistence in the injected session."""

from datetime import UTC, date, datetime, timedelta
from time import perf_counter
from typing import Any, TypeVar
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.intake.graph import create_intake_agent
from src.agentic.workflows.intake.nodes.validate_profile import (
    apply_clarification_answers,
    build_clarification_questions,
    profile_from_client,
    profile_from_structured,
)
from src.agentic.workflows.trip.contract import IntakeInput, TripWorkflowDeps
from src.agentic.workflows.trip.graph import create_trip_workflow
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.models.trip_states import TripStateModel
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import (
    MemoryProposalService,
    PreparedMemoryInput,
    combine_memory_inputs,
    prepare_memory_input,
)
from src.modules.trip_profile.trip_profile_dto import (
    CreateTripProfileRequest,
    TripProfileResponse,
    UpdateTripProfileRequest,
)
from src.modules.trip_profile.trip_profile_response_dto import TripProfileStatus
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_profile_dto import (
    ClarificationQuestion,
    TripProfile,
    TripProfileInput,
)
from src.shared.trip_state_dto import TripState

TRIP_TTL = timedelta(days=30)
_ProfileRequest = TypeVar("_ProfileRequest", CreateTripProfileRequest, UpdateTripProfileRequest)


class TripProfileService:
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

    @staticmethod
    def _prepare_input(
        body: _ProfileRequest, destination_id: str | None
    ) -> tuple[_ProfileRequest, PreparedMemoryInput]:
        prepared = [prepare_memory_input(body.request_text, destination_id)]
        updates: dict[str, Any] = {"request_text": prepared[0].safe_text or None}
        field = "profile" if isinstance(body, UpdateTripProfileRequest) else "profile_input"
        profile = getattr(body, field)
        if profile is not None:
            profile_updates: dict[str, Any] = {}
            if profile.travelers and profile.travelers.mobility_notes:
                prepared.append(
                    prepare_memory_input(
                        profile.travelers.mobility_notes, destination_id, private_field=True
                    )
                )
                profile_updates["travelers"] = profile.travelers.model_copy(
                    update={"mobility_notes": None}
                )
            if isinstance(profile, TripProfile):
                constraints = []
                for constraint in profile.hard_constraints:
                    item = prepare_memory_input(
                        constraint,
                        destination_id,
                        private_field=any(
                            word in constraint.casefold()
                            for word in ("cầu thang", "step-free", "mobility")
                        ),
                    )
                    prepared.append(item)
                    if not item.redacted:
                        constraints.append(constraint)
                profile_updates["hard_constraints"] = constraints
            updates[field] = profile.model_copy(update=profile_updates)
        if isinstance(body, UpdateTripProfileRequest):
            answers = []
            for answer in body.clarification_answers:
                if isinstance(answer.value, str):
                    item = prepare_memory_input(answer.value, destination_id)
                    prepared.append(item)
                    if item.redacted:
                        answer = answer.model_copy(
                            update={
                                "value": item.safe_text
                                or "Yêu cầu riêng cần xác nhận cách sử dụng."
                            }
                        )
                answers.append(answer)
            updates["clarification_answers"] = answers
            if body.title:
                title = prepare_memory_input(body.title, destination_id)
                if title.redacted:
                    updates["title"] = title.safe_text or None
        if prepared[0].only_preferences:
            updates["request_text"] = None
        if isinstance(body, CreateTripProfileRequest) and updates["request_text"] is None:
            structured = updates.get("profile_input") or TripProfileInput()
            if structured.pace is None and prepared[0].pace_hint:
                structured = structured.model_copy(update={"pace": prepared[0].pace_hint})
            updates["profile_input"] = structured
        return body.model_copy(update=updates), combine_memory_inputs(*prepared)

    async def _attach_memory(
        self, response: TripProfileResponse, prepared: PreparedMemoryInput
    ) -> TripProfileResponse:
        if self._memory_user is None or self._memory_proposals is None:
            return response
        suggestion = await self._memory_proposals.suggest_for_input(
            self._memory_user, prepared, trip_id=response.trip_id
        )
        return response.model_copy(update={"memory_suggestion": suggestion})

    async def create(self, body: CreateTripProfileRequest, subject: str) -> TripProfileResponse:
        if self._memory_user and self._memory_user.user_id != subject:
            raise HTTPException(404, "Trip not found")
        body, prepared = self._prepare_input(body, body.destination_id)
        await self._check_session(body.agent_session_id, subject, body.destination_id)
        await self.db.rollback()  # End the permission-check transaction before the model call.
        trip_id = uuid4()
        context = AuthenticatedRunContext(
            user_id=subject,
            trip_id=trip_id,
            destination_id=body.destination_id,
            agent_session_id=body.agent_session_id,
            feature="trip_profile",
        )
        if body.request_text is None:
            assert body.profile_input is not None
            structured = body.profile_input
            if body.start_date is not None:
                structured = structured.model_copy(
                    update={"start_date": body.start_date, "end_date": body.end_date}
                )
            if body.selected_poi_ids is not None:
                structured = structured.model_copy(
                    update={"selected_poi_ids": body.selected_poi_ids}
                )
            try:
                profile, _ = profile_from_structured(
                    structured,
                    selected_destination_id=body.destination_id,
                    language=body.language,
                )
            except ValueError as error:
                raise HTTPException(422, str(error)) from None
            events = await self._direct_profile_events(context, profile)
        else:
            profile, _, events = await self._intake(
                context,
                body.request_text,
                selected_destination_id=body.destination_id,
                requested_destination=body.requested_destination,
                preferred_language=body.language,
                structured_input=body.profile_input,
                selected_start_date=body.start_date,
                selected_end_date=body.end_date,
            )
            if body.selected_poi_ids is not None:
                try:
                    profile, _ = profile_from_client(
                        profile.model_copy(update={"preferred_poi_ids": body.selected_poi_ids})
                    )
                except ValueError as error:
                    raise HTTPException(422, str(error)) from None
        questions = self._questions(profile, trip_id)
        if body.destination_id is not None and profile.destination_id != body.destination_id:
            raise HTTPException(409, "Selected destination conflicts with trip profile")
        await self._check_session(body.agent_session_id, subject, profile.destination_id)
        now = datetime.now(UTC)
        state = {
            "profile": profile.model_dump(mode="json"),
            "clarification_questions": [question.model_dump(mode="json") for question in questions],
        }
        row = TripStateModel(
            trip_id=trip_id,
            user_id=subject,
            destination_id=profile.destination_id,
            requested_destination=profile.requested_destination,
            start_date=profile.start_date,
            end_date=profile.end_date,
            status="draft",
            version=1,
            state_json=state,
            created_at=now,
            updated_at=now,
            expires_at=now + TRIP_TTL,
        )
        try:
            self.db.add(row)
            await self.db.flush()
            await self._flush_events(events, subject, profile.destination_id)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        response = self._response(
            context.run_id, trip_id, body.agent_session_id, profile, questions, 1
        )
        return await self._attach_memory(response, prepared)

    async def update(
        self, trip_id: UUID, body: UpdateTripProfileRequest, subject: str
    ) -> TripProfileResponse:
        if self._memory_user and self._memory_user.user_id != subject:
            raise HTTPException(404, "Trip not found")
        row = await self._get_owned_trip(trip_id, subject, body.destination_id)
        if row.version != body.expected_version:
            await self.db.rollback()
            raise HTTPException(409, "Trip version conflict")
        body, prepared = self._prepare_input(body, row.destination_id)
        await self._check_session(body.agent_session_id, subject, row.destination_id)
        previous = TripProfile.model_validate(row.state_json["profile"])
        if body.profile is None and body.request_text is None and prepared.pace_hint:
            previous = previous.model_copy(update={"pace": prepared.pace_hint})
        try:
            old_questions = tuple(TripState.model_validate(row.state_json).clarification_questions)
            answered_previous = apply_clarification_answers(
                previous, old_questions, body.clarification_answers
            )
        except ValueError as error:
            await self.db.rollback()
            raise HTTPException(409, str(error)) from None
        question_by_id = {question.question_id: question for question in old_questions}
        clarification_text = "\n".join(
            f"{question_by_id[answer.question_id].field}: {answer.value}"
            for answer in body.clarification_answers
            if answer.question_id in question_by_id
            and question_by_id[answer.question_id].field not in {"child_height_cm", "accommodation"}
        )
        if body.selected_poi_ids is not None:
            answered_previous = answered_previous.model_copy(
                update={"preferred_poi_ids": body.selected_poi_ids}
            )
        if body.start_date is not None:
            answered_previous = answered_previous.model_copy(
                update={"start_date": body.start_date, "end_date": body.end_date}
            )
        selected = row.destination_id
        old_state = dict(row.state_json)
        old_title = row.title
        await self.db.rollback()  # No database transaction spans a provider call.
        context = AuthenticatedRunContext(
            user_id=subject,
            trip_id=trip_id,
            destination_id=selected,
            agent_session_id=body.agent_session_id,
            feature="trip_profile",
        )
        if body.profile is not None:
            direct_profile = body.profile
            if body.clarification_answers:
                try:
                    direct_profile = apply_clarification_answers(
                        direct_profile, old_questions, body.clarification_answers
                    )
                except ValueError as error:
                    await self.db.rollback()
                    raise HTTPException(409, str(error)) from None
            if body.selected_poi_ids is not None:
                direct_profile = direct_profile.model_copy(
                    update={"preferred_poi_ids": body.selected_poi_ids}
                )
            try:
                profile, _ = profile_from_client(direct_profile)
            except ValueError as error:
                raise HTTPException(422, str(error)) from None
            events = await self._direct_profile_events(context, profile)
        elif body.request_text is not None or clarification_text:
            profile, _, events = await self._intake(
                context,
                "\n".join(item for item in (body.request_text, clarification_text) if item),
                selected_destination_id=selected,
                previous_profile=answered_previous,
                selected_start_date=body.start_date,
                selected_end_date=body.end_date,
            )
        else:
            profile, _ = profile_from_client(answered_previous)
            events = await self._direct_profile_events(context, profile)
        if selected is not None and profile.destination_id != selected:
            raise HTTPException(409, "Trip destination cannot change")
        await self._check_session(body.agent_session_id, subject, profile.destination_id)
        state = old_state
        state["profile"] = profile.model_dump(mode="json")
        questions = self._questions(profile, trip_id)
        state["clarification_questions"] = [
            question.model_dump(mode="json") for question in questions
        ]
        now = datetime.now(UTC)
        statement = (
            update(TripStateModel)
            .where(
                TripStateModel.trip_id == trip_id,
                TripStateModel.user_id == subject,
                TripStateModel.destination_id.is_not_distinct_from(selected),
                TripStateModel.version == body.expected_version,
                TripStateModel.deleted_at.is_(None),
                TripStateModel.expires_at > now,
            )
            .values(
                destination_id=profile.destination_id,
                requested_destination=profile.requested_destination,
                title=body.title if body.title is not None else old_title,
                start_date=profile.start_date,
                end_date=profile.end_date,
                state_json=state,
                version=TripStateModel.version + 1,
                updated_at=now,
                expires_at=now + TRIP_TTL,
            )
            .returning(TripStateModel.version)
        )
        try:
            result = await self.db.execute(statement)
            version = result.scalar_one_or_none()
            if version is None:
                await self.db.rollback()
                raise HTTPException(409, "Trip version conflict")
            await self._flush_events(events, subject, profile.destination_id)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        response = self._response(
            context.run_id, trip_id, body.agent_session_id, profile, questions, version
        )
        if body.title is not None:
            response = response.model_copy(update={"title": body.title})
        else:
            response = response.model_copy(update={"title": old_title})
        return await self._attach_memory(response, prepared)

    async def _get_owned_trip(
        self, trip_id: UUID, subject: str, destination_id: str | None
    ) -> TripStateModel:
        result = await self.db.execute(
            select(TripStateModel).where(
                TripStateModel.trip_id == trip_id,
                TripStateModel.user_id == subject,
                TripStateModel.destination_id.is_not_distinct_from(destination_id),
                TripStateModel.deleted_at.is_(None),
                TripStateModel.expires_at > datetime.now(UTC),
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise HTTPException(404, "Trip not found")
        return row

    async def _check_session(
        self, session_id: UUID | None, subject: str, destination_id: str | None
    ) -> None:
        if session_id is None:
            return
        result = await self.db.execute(
            select(AgentSessionModel).where(
                AgentSessionModel.agent_session_id == session_id,
                AgentSessionModel.user_id == subject,
                AgentSessionModel.status == "active",
            )
        )
        session = result.scalar_one_or_none()
        if session is None:
            raise HTTPException(404, "Agent session not found")
        if (
            destination_id is not None
            and session.destination_id is not None
            and destination_id != session.destination_id
        ):
            raise HTTPException(409, "Agent session destination conflict")

    async def _intake(
        self,
        context: AuthenticatedRunContext,
        request_text: str,
        *,
        selected_destination_id: str | None = None,
        requested_destination: str | None = None,
        preferred_language: str | None = None,
        previous_profile: TripProfile | None = None,
        structured_input: TripProfileInput | None = None,
        selected_start_date: date | None = None,
        selected_end_date: date | None = None,
    ) -> tuple[TripProfile, tuple[ClarificationQuestion, ...], list[TraceEvent]]:
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        try:
            runtime = create_agent_runtime(context=context, session=self.db, trace_sink=buffer)
        except ValueError:
            await TraceRecorder(context, buffer).record(
                node="model_configuration",
                event_type="error",
                started=perf_counter(),
                status="error",
                metadata={"code": "unavailable"},
            )
            await self._flush_events(
                events,
                context.user_id,
                context.destination_id,
                unbound=previous_profile is None,
            )
            await self.db.commit()
            raise HTTPException(503, "Agent model is not configured") from None
        await runtime.trace.record(
            node="intake_input",
            event_type="workflow_step",
            started=perf_counter(),
            status="success",
            metadata={"operation": "intake_input", "data_status": "redacted"},
        )
        workflow = create_trip_workflow(
            TripWorkflowDeps(
                context=runtime.context,
                trace=runtime.trace,
                intake_agent=create_intake_agent(runtime),
            )
        )
        run = await workflow.run(
            "intake",
            destination_id=context.destination_id,
            intake_input=IntakeInput(
                request_text,
                selected_destination_id=selected_destination_id,
                requested_destination=requested_destination,
                preferred_language=preferred_language,
                previous_profile=previous_profile,
                structured_input=structured_input,
                selected_start_date=selected_start_date,
                selected_end_date=selected_end_date,
            ),
        )
        if run.intake is None:
            # Only the destination guard stops a run before intake; keep its trace like
            # the model-error branch below.
            await self.db.rollback()
            await self._flush_events(
                events,
                context.user_id,
                context.destination_id,
                unbound=previous_profile is None,
            )
            await self.db.commit()
            raise HTTPException(409, "Trip destination cannot change")
        result = run.intake
        await runtime.trace.record(
            node="schema_validation",
            event_type="validator_run",
            started=perf_counter(),
            status="error" if result.error else "success",
            metadata={
                "rule": "trip_profile_schema",
                **({"code": result.error.code} if result.error else {}),
            },
        )
        if result.error is not None:
            await runtime.trace.record(
                node="intake_error",
                event_type="error",
                started=perf_counter(),
                status="error",
                metadata={"code": result.error.code, "retryable": result.error.retryable},
            )
            await self.db.rollback()
            await self._flush_events(
                events,
                context.user_id,
                context.destination_id,
                unbound=previous_profile is None,
            )
            await self.db.commit()
            # Only schema-invalid model output is a 422; provider/auth/config failures are
            # server-side and must not look like bad client input.
            if result.error.code == "invalid_data":
                raise HTTPException(422, "Trip profile extraction failed")
            raise HTTPException(503, "Agent model is unavailable")
        assert result.profile is not None
        await runtime.trace.record(
            node="route_profile",
            event_type="workflow_step",
            started=perf_counter(),
            status="success",
            metadata={"decision": result.profile.route},
        )
        return result.profile, result.questions, events

    async def _direct_profile_events(
        self, context: AuthenticatedRunContext, profile: TripProfile
    ) -> list[TraceEvent]:
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        recorder = TraceRecorder(context, buffer)
        await recorder.record(
            node="schema_validation",
            event_type="validator_run",
            started=perf_counter(),
            status="success",
            metadata={"rule": "trip_profile_schema"},
        )
        await recorder.record(
            node="route_profile",
            event_type="workflow_step",
            started=perf_counter(),
            status="success",
            metadata={"decision": profile.route},
        )
        return events

    async def _flush_events(
        self,
        events: list[TraceEvent],
        subject: str,
        destination_id: str | None,
        *,
        unbound: bool = False,
    ) -> None:
        sink = DatabaseTraceSink(self.db, subject)
        for event in events:
            await sink(
                event.model_copy(
                    update={
                        "destination_id": destination_id,
                        "trip_id": None if unbound else event.trip_id,
                    }
                )
            )

    @staticmethod
    def _response(
        run_id: UUID,
        trip_id: UUID,
        agent_session_id: UUID | None,
        profile: TripProfile,
        questions: tuple[ClarificationQuestion, ...],
        version: int,
    ) -> TripProfileResponse:
        status: TripProfileStatus
        if profile.route == "plan":
            status = "ready_for_plan"
        elif profile.route == "ask_user":
            status = "clarifying"
        else:
            status = "unsupported"
        return TripProfileResponse(
            trip_id=trip_id,
            run_id=run_id,
            agent_session_id=agent_session_id,
            destination_id=profile.destination_id,
            status=status,
            version=version,
            profile=profile,
            clarification_questions=list(questions),
        )

    @staticmethod
    def _questions(profile: TripProfile, trip_id: UUID) -> tuple[ClarificationQuestion, ...]:
        return build_clarification_questions(
            profile, DestinationRegistry(), question_namespace=str(trip_id)
        )
