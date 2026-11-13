# Lập lịch trình UC-02: kiểm owner/version/profile, chạy lệnh plan của graph trip rồi lưu itinerary.
import asyncio
import logging
import uuid
from time import perf_counter
from typing import Literal

from fastapi import HTTPException
from fastapi import status as http_status
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.planning.graph import create_planner_agent
from src.agentic.workflows.planning.review_adapter import PlannerReviewAdapter
from src.agentic.workflows.planning_review.graph import create_planning_review_agent
from src.agentic.workflows.trip.contract import TripWorkflowDeps
from src.agentic.workflows.trip.graph import create_trip_workflow
from src.api.dtos.itinerary import CreateItineraryRequest, ItineraryResponse
from src.api.dtos.trip_state import TripState
from src.modules.booking.booking_service import BookingService
from src.modules.trip.trip_service import TripService

logger = logging.getLogger(__name__)

_PLANNER_ERROR_STATUS = {
    "conflict": (http_status.HTTP_409_CONFLICT, "Trip profile is not ready for planning"),
    "invalid_data": (http_status.HTTP_422_UNPROCESSABLE_CONTENT, "Itinerary planning failed"),
}


class TripPlanningService:
    def __init__(self, db: AsyncSession, trip_service: TripService | None = None) -> None:
        self.db = db
        self._trips = trip_service or TripService(db)

    async def create_itinerary(
        self, user_id: str, trip_id: uuid.UUID, body: CreateItineraryRequest
    ) -> ItineraryResponse:
        trip = await self._trips.get_trip(user_id, trip_id)
        version = trip.version
        destination_id = trip.destination_id
        raw_state = dict(trip.state_json or {})
        if version != body.expected_version:
            await self.db.rollback()
            raise HTTPException(http_status.HTTP_409_CONFLICT, "Trip version conflict")
        try:
            trip_state = TripState.model_validate(raw_state)
        except ValidationError:
            await self.db.rollback()
            raise HTTPException(
                http_status.HTTP_409_CONFLICT, "Trip state is incompatible"
            ) from None
        if trip_state.profile is None or trip_state.profile.route != "plan":
            await self.db.rollback()
            raise HTTPException(
                http_status.HTTP_409_CONFLICT, "Trip profile is not ready for planning"
            )
        await self.db.rollback()  # No transaction stays open across model/tool calls.

        context = AuthenticatedRunContext(
            user_id=user_id, trip_id=trip_id, destination_id=destination_id
        )
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        try:
            runtime = create_agent_runtime(context=context, session=self.db, trace_sink=buffer)
        except ValueError:
            raise HTTPException(
                http_status.HTTP_503_SERVICE_UNAVAILABLE, "Agent model is not configured"
            ) from None
        trace = TraceRecorder(context, buffer)
        booking_service = BookingService(self.db, trips=self._trips)
        planner_agent = create_planner_agent(runtime, booking_service=booking_service)
        workflow = create_trip_workflow(
            TripWorkflowDeps(context=context, trace=trace, planner_agent=planner_agent)
        )
        try:
            result = await workflow.run(
                "plan",
                state_version=version,
                trip_state=trip_state,
                destination_id=destination_id,
            )
        except asyncio.CancelledError:
            # Client cancelled: keep the partial trace, persist no itinerary.
            await self._persist_trace_after_failure(events, user_id)
            raise
        except Exception:
            await self._persist_trace_after_failure(events, user_id)
            raise
        if result.planning is None:
            await self._persist_trace_after_failure(events, user_id)
            code = result.error.code if result.error is not None else "unavailable"
            status_code, detail = _PLANNER_ERROR_STATUS.get(
                code, (http_status.HTTP_503_SERVICE_UNAVAILABLE, "Itinerary planner is unavailable")
            )
            raise HTTPException(status_code, detail)

        planning = result.planning
        review_adapter = PlannerReviewAdapter(planner_agent, trip_state.profile, trip_id)
        review = await create_planning_review_agent(runtime, review_adapter).coordinate(
            review_adapter.initial(planning)
        )
        planning = review_adapter.latest_result or planning
        latest_reports = review.review_results[-1].reports if review.review_results else ()
        stored = trip_state.model_copy(
            update={
                "itinerary": {
                    "run_id": str(context.run_id),
                    "planner_rounds": planning.planner_rounds,
                    "weather_status": {
                        day.isoformat(): status for day, status in planning.weather_status.items()
                    },
                    "itinerary": planning.itinerary.model_dump(mode="json"),
                    "validation": planning.validation.model_dump(mode="json"),
                },
                "review_round": review.review_rounds_completed,
                "review_reports": [report.model_dump(mode="json") for report in latest_reports],
            }
        )
        await trace.record(
            node="persist_itinerary",
            event_type="workflow_step",
            started=perf_counter(),
            status="success",
            metadata={"operation": "persist_itinerary", "decision": planning.validation.status},
        )
        await trace.record(
            node="planning_review",
            event_type="workflow_step",
            started=perf_counter(),
            status="success",
            metadata={
                "operation": "planning_review",
                "decision": "requires_attention" if review.requires_user_attention else "reviewed",
                "round": review.review_rounds_completed,
            },
        )
        is_invalid = planning.validation.status == "invalid"
        plan_status: Literal["draft", "planned"] = "draft" if is_invalid else "planned"
        try:
            updated = await self._trips.update_trip_state(
                user_id,
                trip_id,
                expected_version=version,
                state_json=stored.model_dump(mode="json"),
                status=plan_status,
                destination_id=destination_id,
            )
            new_version = updated.version
        except Exception:
            await self._persist_trace_after_failure(events, user_id)
            raise
        await self._persist_trace(events, user_id)
        return ItineraryResponse(
            trip_id=trip_id,
            run_id=context.run_id,
            destination_id=planning.itinerary.destination_id,
            version=new_version,
            status=plan_status,
            validation_status=planning.validation.status,
            planner_rounds=planning.planner_rounds,
            weather_status=planning.weather_status,
            itinerary=planning.itinerary,
            validation=planning.validation,
        )

    async def _persist_trace_after_failure(self, events: list[TraceEvent], user_id: str) -> None:
        """Best-effort trace on an error path: never replace the original planner/HTTP error."""
        try:
            await self._persist_trace(events, user_id)
        except Exception:
            logger.warning("Could not persist planner trace after a failed run", exc_info=True)

    async def _persist_trace(self, events: list[TraceEvent], user_id: str) -> None:
        """Write buffered events in their own short transaction, also after a failure."""
        await self.db.rollback()
        sink = DatabaseTraceSink(session=self.db, authenticated_subject=user_id)
        try:
            for event in events:
                await sink(event)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise


## Kết quả: trả ItineraryResponse và lưu state_json.itinerary + status planned; trace luôn được ghi.
