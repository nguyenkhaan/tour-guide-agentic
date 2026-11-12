from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query, status

from src.api.dtos.review import ReviewStatusResponse
from src.error_models import ErrorEnvelope
from src.modules.trip.trip_dependency import CurrentUserId, TripReviewServiceDep, TripServiceDep
from src.modules.trip.trip_dto import (
    DEFAULT_TRIP_LIST_LIMIT,
    MAX_TRIP_LIST_LIMIT,
    ResolveTripAlertRequest,
    TripAlertListResponse,
    TripAlertResponse,
    TripAlertStatus,
    TripListResponse,
    TripResponse,
    TripSummaryResponse,
)

router = APIRouter(prefix="/api/trips", tags=["trips"])


def _errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    descriptions = {
        401: "Bearer token is missing or invalid",
        404: "Trip or child record not found for this user",
        409: "State changed, destination missing or request conflicts",
        422: "Request validation failed",
        503: "Database or authentication service is unavailable",
    }
    return {code: {"model": ErrorEnvelope, "description": descriptions[code]} for code in codes}


@router.get("", response_model=TripListResponse, responses=_errors(401, 503))
async def list_trips(
    user_id: CurrentUserId,
    service: TripServiceDep,
    limit: Annotated[int, Query(ge=1, le=MAX_TRIP_LIST_LIMIT)] = DEFAULT_TRIP_LIST_LIMIT,
) -> TripListResponse:
    trips = await service.list_trips(user_id, limit=limit)
    return TripListResponse(items=[TripResponse.model_validate(trip) for trip in trips])


@router.get("/{trip_id}", response_model=TripResponse, responses=_errors(401, 404, 503))
async def get_trip(trip_id: UUID, user_id: CurrentUserId, service: TripServiceDep) -> TripResponse:
    return TripResponse.model_validate(await service.get_trip(user_id, trip_id))


@router.get(
    "/{trip_id}/reviews",
    response_model=ReviewStatusResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def get_trip_reviews(
    trip_id: UUID,
    user_id: CurrentUserId,
    service: TripReviewServiceDep,
) -> ReviewStatusResponse:
    """Return the owner-scoped UC-06 board status for one trip."""

    return await service.get_status(user_id, trip_id)


@router.delete(
    "/{trip_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_errors(401, 404, 503),
)
async def delete_trip(trip_id: UUID, user_id: CurrentUserId, service: TripServiceDep) -> None:
    await service.delete_trip(user_id, trip_id)


@router.get(
    "/{trip_id}/alerts",
    response_model=TripAlertListResponse,
    responses=_errors(401, 404, 503),
)
async def list_trip_alerts(
    trip_id: UUID,
    user_id: CurrentUserId,
    service: TripServiceDep,
    alert_status: Annotated[TripAlertStatus | None, Query(alias="status")] = None,
) -> TripAlertListResponse:
    alerts = await service.list_alerts(user_id, trip_id, status=alert_status)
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
    user_id: CurrentUserId,
    service: TripServiceDep,
) -> TripAlertResponse:
    alert = await service.resolve_alert(user_id, trip_id, trip_alert_id, status=payload.status)
    return TripAlertResponse.model_validate(alert)


@router.get(
    "/{trip_id}/summary",
    response_model=TripSummaryResponse,
    responses=_errors(401, 404, 503),
)
async def get_trip_summary(
    trip_id: UUID, user_id: CurrentUserId, service: TripServiceDep
) -> TripSummaryResponse:
    summary, trip = await service.get_summary(user_id, trip_id)
    return TripSummaryResponse(
        trip_id=summary.trip_id,
        destination_id=summary.destination_id,
        summary=summary.summary,
        generated_from_version=summary.generated_from_version,
        current_version=trip.version,
        is_stale=summary.generated_from_version < trip.version,
        created_at=summary.created_at,
    )
