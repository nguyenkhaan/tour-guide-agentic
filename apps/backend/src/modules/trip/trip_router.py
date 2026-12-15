from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response, status

from src.agentic.trace.features import TraceFeature
from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.trip.cancel_on_disconnect import CLIENT_CLOSED_REQUEST, run_until_disconnected
from src.modules.trip.incident_dto import (
    ChooseIncidentRequest,
    IncidentDecisionResponse,
    ReportIncidentRequest,
)
from src.modules.trip.incident_service import IncidentService
from src.modules.trip.trip_dependency import (
    TripPlanningServiceDep,
    TripReviewServiceDep,
    TripServiceDep,
)
from src.modules.trip.trip_dto import (
    DEFAULT_TRIP_LIST_LIMIT,
    MAX_TRIP_LIST_LIMIT,
    CompletedSlotsResponse,
    ConfirmItineraryRequest,
    PatchItineraryRequest,
    PatchItineraryResponse,
    ReplanItineraryRequest,
    ResolveTripAlertRequest,
    TracePageResponse,
    TraceRunDetailResponse,
    TraceRunListResponse,
    TraceSummaryItem,
    TraceSummaryResponse,
    TripAlertListResponse,
    TripAlertResponse,
    TripAlertStatus,
    TripListResponse,
    TripResponse,
    TripSummaryResponse,
    UpdateCompletedSlotsRequest,
    UpdateTripRequest,
)
from src.shared.itinerary_dto import (
    CreateItineraryRequest,
    ItineraryResponse,
    ItineraryRunStatusResponse,
)
from src.shared.memory_dto import TripPlanningMemoriesResponse
from src.shared.review_dto import ReviewStatusResponse

router = APIRouter(prefix="/api/trips", tags=["trips"])


def _errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    descriptions = {
        401: "Bearer token is missing or invalid",
        403: "Technical trace access requires admin or operator role",
        404: "Trip or child record not found for this user",
        409: "State changed, profile not ready, destination missing or request conflicts",
        422: "Request validation failed",
        503: "Database, authentication or agent service is unavailable",
    }
    return {code: {"model": ErrorEnvelope, "description": descriptions[code]} for code in codes}


@router.get("", response_model=TripListResponse, responses=_errors(401, 422, 503))
async def list_trips(
    current_user: CurrentUser,
    service: TripServiceDep,
    limit: Annotated[int, Query(ge=1, le=MAX_TRIP_LIST_LIMIT)] = DEFAULT_TRIP_LIST_LIMIT,
    destination_id: Annotated[str | None, Query(max_length=64)] = None,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
) -> TripListResponse:
    trips, next_cursor = await service.list_trips(
        current_user.user_id, limit=limit, destination_id=destination_id, cursor=cursor
    )
    return TripListResponse(
        items=[TripResponse.model_validate(trip) for trip in trips], next_cursor=next_cursor
    )


@router.get(
    "/trace-runs",
    response_model=TraceRunListResponse,
    responses=_errors(401, 422, 503),
)
async def list_feature_trace_runs(
    current_user: CurrentUser,
    service: TripServiceDep,
    feature: TraceFeature,
    limit: Annotated[int, Query(ge=1, le=MAX_TRIP_LIST_LIMIT)] = DEFAULT_TRIP_LIST_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TraceRunListResponse:
    return await service.list_feature_trace_runs(
        current_user.user_id, feature, limit=limit, offset=offset
    )


@router.get(
    "/trace-runs/{run_id}",
    response_model=TraceRunDetailResponse,
    responses=_errors(401, 404, 422, 503),
)
async def get_feature_trace_run(
    run_id: UUID, current_user: CurrentUser, service: TripServiceDep
) -> TraceRunDetailResponse:
    return await service.get_feature_trace_run(current_user.user_id, run_id)


@router.get(
    "/trace-summary",
    response_model=TraceSummaryResponse,
    responses=_errors(401, 403, 404, 422, 503),
)
async def get_trace_summary(
    current_user: CurrentUser,
    service: TripServiceDep,
    destination_id: Annotated[str, Query(min_length=1, max_length=64)],
    trip_id: UUID | None = None,
    run_id: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
    technical: bool = False,
) -> TraceSummaryResponse:
    if trip_id is None and run_id is None:
        raise HTTPException(status_code=422, detail="Provide trip_id or run_id")
    return await service.get_trace_summary(
        current_user.user_id,
        destination_id=destination_id,
        trip_id=trip_id,
        run_id=run_id,
        technical=technical,
        actor_role=current_user.role,
    )


@router.get("/{trip_id}", response_model=TripResponse, responses=_errors(401, 404, 503))
async def get_trip(
    trip_id: UUID, current_user: CurrentUser, service: TripServiceDep
) -> TripResponse:
    return TripResponse.model_validate(await service.get_trip(current_user.user_id, trip_id))


@router.get(
    "/{trip_id}/planning-memories",
    response_model=TripPlanningMemoriesResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def get_trip_planning_memories(
    trip_id: UUID, current_user: CurrentUser, service: TripPlanningServiceDep, response: Response
) -> TripPlanningMemoriesResponse:
    response.headers["Cache-Control"] = "no-store"
    return await service.get_planning_memories(current_user.user_id, trip_id)


@router.get(
    "/{trip_id}/traces",
    response_model=TracePageResponse,
    responses=_errors(401, 404, 422, 503),
)
async def list_trip_traces(
    trip_id: UUID,
    current_user: CurrentUser,
    service: TripServiceDep,
    run_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_TRIP_LIST_LIMIT)] = DEFAULT_TRIP_LIST_LIMIT,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
) -> TracePageResponse:
    events, next_cursor = await service.list_trace_page(
        current_user.user_id,
        trip_id,
        run_id=run_id,
        limit=limit,
        cursor=cursor,
    )
    return TracePageResponse(
        items=[TraceSummaryItem.from_event(event) for event in events],
        next_cursor=next_cursor,
    )


@router.patch(
    "/{trip_id}",
    response_model=TripResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def update_trip(
    trip_id: UUID,
    body: UpdateTripRequest,
    current_user: CurrentUser,
    service: TripServiceDep,
) -> TripResponse:
    trip = await service.update_trip_title(
        current_user.user_id,
        trip_id,
        expected_version=body.expected_version,
        title=body.title,
    )
    return TripResponse.model_validate(trip)


@router.get(
    "/{trip_id}/reviews",
    response_model=ReviewStatusResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def get_trip_reviews(
    trip_id: UUID, current_user: CurrentUser, service: TripReviewServiceDep
) -> ReviewStatusResponse:
    return await service.get_status(current_user.user_id, trip_id)


@router.delete(
    "/{trip_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_errors(401, 404, 503),
)
async def delete_trip(trip_id: UUID, current_user: CurrentUser, service: TripServiceDep) -> None:
    await service.delete_trip(current_user.user_id, trip_id)


@router.get(
    "/{trip_id}/alerts",
    response_model=TripAlertListResponse,
    responses=_errors(401, 404, 503),
)
async def list_trip_alerts(
    trip_id: UUID,
    current_user: CurrentUser,
    service: TripServiceDep,
    alert_status: Annotated[TripAlertStatus | None, Query(alias="status")] = None,
) -> TripAlertListResponse:
    alerts = await service.list_alerts(current_user.user_id, trip_id, status=alert_status)
    return TripAlertListResponse(items=[TripAlertResponse.model_validate(item) for item in alerts])


@router.post(
    "/{trip_id}/alerts/{trip_alert_id}/resolve",
    response_model=TripAlertResponse,
    responses=_errors(401, 404, 422, 503),
)
async def resolve_trip_alert(
    trip_id: UUID,
    trip_alert_id: UUID,
    payload: ResolveTripAlertRequest,
    current_user: CurrentUser,
    service: TripServiceDep,
) -> TripAlertResponse:
    alert = await service.resolve_alert(
        current_user.user_id, trip_id, trip_alert_id, status=payload.status
    )
    return TripAlertResponse.model_validate(alert)


@router.get(
    "/{trip_id}/summary",
    response_model=TripSummaryResponse,
    responses=_errors(401, 404, 503),
)
async def get_trip_summary(
    trip_id: UUID, current_user: CurrentUser, service: TripServiceDep
) -> TripSummaryResponse:
    summary, trip = await service.get_summary(current_user.user_id, trip_id)
    return TripSummaryResponse(
        trip_id=summary.trip_id,
        destination_id=summary.destination_id,
        summary=summary.summary,
        generated_from_version=summary.generated_from_version,
        current_version=trip.version,
        is_stale=summary.generated_from_version < trip.version,
        created_at=summary.created_at,
    )


@router.post(
    "/{trip_id}/itinerary",
    response_model=ItineraryResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def create_itinerary(
    trip_id: UUID,
    payload: CreateItineraryRequest,
    request: Request,
    current_user: CurrentUser,
    service: TripPlanningServiceDep,
) -> ItineraryResponse | Response:
    """Run the UC-02 planner for a profile with route=plan; may take minutes.

    Closing the request (mobile "Hủy") cancels the planner; nothing is saved.
    """
    result = await run_until_disconnected(
        request, service.create_itinerary(current_user.user_id, trip_id, payload)
    )
    if result is None:
        return Response(status_code=CLIENT_CLOSED_REQUEST)
    return result


@router.patch(
    "/{trip_id}/itinerary",
    response_model=PatchItineraryResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def patch_itinerary(
    trip_id: UUID,
    payload: PatchItineraryRequest,
    current_user: CurrentUser,
    service: TripServiceDep,
) -> PatchItineraryResponse:
    return await service.patch_itinerary(current_user.user_id, trip_id, payload)


@router.post(
    "/{trip_id}/itinerary/replan",
    response_model=ItineraryResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def replan_itinerary(
    trip_id: UUID,
    payload: ReplanItineraryRequest,
    request: Request,
    current_user: CurrentUser,
    service: TripPlanningServiceDep,
) -> ItineraryResponse | Response:
    result = await run_until_disconnected(
        request, service.replan_itinerary(current_user.user_id, trip_id, payload)
    )
    if result is None:
        return Response(status_code=CLIENT_CLOSED_REQUEST)
    return result


@router.post(
    "/{trip_id}/incident/report",
    response_model=IncidentDecisionResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def report_incident(
    trip_id: UUID,
    payload: ReportIncidentRequest,
    request: Request,
    current_user: CurrentUser,
    service: TripPlanningServiceDep,
) -> IncidentDecisionResponse | Response:
    result = await run_until_disconnected(
        request, IncidentService(service.db, service).report(current_user.user_id, trip_id, payload)
    )
    if result is None:
        return Response(status_code=CLIENT_CLOSED_REQUEST)
    return result


@router.get(
    "/{trip_id}/incident/pending",
    response_model=IncidentDecisionResponse,
    responses=_errors(401, 404, 409, 503),
)
@router.post(
    "/{trip_id}/incident/resume",
    response_model=IncidentDecisionResponse,
    responses=_errors(401, 404, 409, 503),
)
async def pending_incident(
    trip_id: UUID,
    current_user: CurrentUser,
    service: TripPlanningServiceDep,
) -> IncidentDecisionResponse:
    return await IncidentService(service.db, service).pending(current_user.user_id, trip_id)


@router.post(
    "/{trip_id}/incident/choose",
    response_model=TripResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def choose_incident(
    trip_id: UUID,
    payload: ChooseIncidentRequest,
    current_user: CurrentUser,
    service: TripPlanningServiceDep,
) -> TripResponse:
    return await IncidentService(service.db, service).choose(current_user.user_id, trip_id, payload)


@router.post(
    "/{trip_id}/itinerary/confirm",
    response_model=TripResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def confirm_itinerary(
    trip_id: UUID,
    payload: ConfirmItineraryRequest,
    current_user: CurrentUser,
    service: TripServiceDep,
) -> TripResponse:
    trip = await service.confirm_itinerary(
        current_user.user_id,
        trip_id,
        expected_version=payload.expected_version,
        acknowledge_high_findings=payload.acknowledge_high_findings,
    )
    return TripResponse.model_validate(trip)


@router.post(
    "/{trip_id}/completed-slots",
    response_model=CompletedSlotsResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def update_completed_slots(
    trip_id: UUID,
    payload: UpdateCompletedSlotsRequest,
    current_user: CurrentUser,
    service: TripServiceDep,
) -> CompletedSlotsResponse:
    return await service.update_completed_slots(current_user.user_id, trip_id, payload)


@router.post(
    "/{trip_id}/itinerary/runs",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ItineraryRunStatusResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def start_itinerary_run(
    trip_id: UUID,
    payload: CreateItineraryRequest,
    current_user: CurrentUser,
    service: TripPlanningServiceDep,
) -> ItineraryRunStatusResponse:
    """Start an asynchronous UC-02 itinerary planning run and return its pollable status."""
    return await service.start_itinerary_run(current_user.user_id, trip_id, payload)


@router.post(
    "/{trip_id}/itinerary/replan/runs",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ItineraryRunStatusResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def start_replan_run(
    trip_id: UUID,
    payload: ReplanItineraryRequest,
    current_user: CurrentUser,
    service: TripPlanningServiceDep,
) -> ItineraryRunStatusResponse:
    """Start an asynchronous scoped itinerary optimization/replan run."""
    return await service.start_replan_run(current_user.user_id, trip_id, payload)


@router.get(
    "/{trip_id}/itinerary/runs/{run_id}",
    response_model=ItineraryRunStatusResponse,
    responses=_errors(401, 404, 503),
)
async def get_itinerary_run(
    trip_id: UUID,
    run_id: UUID,
    current_user: CurrentUser,
    service: TripPlanningServiceDep,
) -> ItineraryRunStatusResponse:
    """Poll the live stage, round, and completion result of an owned itinerary planning run."""
    return await service.get_itinerary_run(current_user.user_id, trip_id, run_id)


@router.post(
    "/{trip_id}/itinerary/runs/{run_id}/cancel",
    response_model=ItineraryRunStatusResponse,
    responses=_errors(401, 404, 503),
)
async def cancel_itinerary_run(
    trip_id: UUID,
    run_id: UUID,
    current_user: CurrentUser,
    service: TripPlanningServiceDep,
) -> ItineraryRunStatusResponse:
    """Cancel an owned itinerary planning run cleanly without persisting partial state."""
    return await service.cancel_itinerary_run(current_user.user_id, trip_id, run_id)
