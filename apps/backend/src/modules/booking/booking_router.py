"""Booking routes nested under a trip; owner comes from the JWT, never a body."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter

from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.booking.booking_dependency import BookingServiceDep
from src.modules.booking.booking_dto import (
    ApprovalResponse,
    BookingHistoryResponse,
    BookingRecordResponse,
    CancelBookingRequest,
    ConfirmBookingRequest,
    HoldBookingRequest,
    HoldBookingResponse,
    IssueApprovalRequest,
    RefreshHoldRequest,
    ReleaseHoldRequest,
    ReleaseHoldResponse,
    SearchAvailabilityRequest,
    SearchAvailabilityResponse,
)

router = APIRouter(prefix="/api/trips/{trip_id}/booking", tags=["booking"])


def _errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    descriptions = {
        401: "Bearer token is missing or invalid",
        404: "Trip or booking record not found for this user",
        409: "Hold expired, price changed, approval invalid/expired/used or version conflict",
        422: "Request validation failed",
        503: "Database or booking service is unavailable",
    }
    return {code: {"model": ErrorEnvelope, "description": descriptions[code]} for code in codes}


@router.get("", response_model=BookingHistoryResponse, responses=_errors(401, 404, 409, 503))
async def booking_history(
    trip_id: UUID, current_user: CurrentUser, service: BookingServiceDep
) -> BookingHistoryResponse:
    return await service.booking_history(current_user.user_id, trip_id)


@router.post(
    "/search",
    response_model=SearchAvailabilityResponse,
    responses=_errors(401, 404, 422, 503),
)
async def search_availability(
    trip_id: UUID,
    payload: SearchAvailabilityRequest,
    current_user: CurrentUser,
    service: BookingServiceDep,
) -> SearchAvailabilityResponse:
    return await service.search_availability(current_user.user_id, trip_id, payload)


@router.post(
    "/hold",
    response_model=HoldBookingResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def hold_booking(
    trip_id: UUID,
    payload: HoldBookingRequest,
    current_user: CurrentUser,
    service: BookingServiceDep,
) -> HoldBookingResponse:
    return await service.hold_booking(current_user.user_id, trip_id, payload)


@router.post(
    "/refresh-hold",
    response_model=HoldBookingResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def refresh_hold(
    trip_id: UUID,
    payload: RefreshHoldRequest,
    current_user: CurrentUser,
    service: BookingServiceDep,
) -> HoldBookingResponse:
    return await service.refresh_hold(current_user.user_id, trip_id, payload)


@router.post(
    "/release-hold",
    response_model=ReleaseHoldResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def release_hold(
    trip_id: UUID,
    payload: ReleaseHoldRequest,
    current_user: CurrentUser,
    service: BookingServiceDep,
) -> ReleaseHoldResponse:
    return await service.release_hold(current_user.user_id, trip_id, payload)


@router.post(
    "/approval",
    response_model=ApprovalResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def issue_approval(
    trip_id: UUID,
    payload: IssueApprovalRequest,
    current_user: CurrentUser,
    service: BookingServiceDep,
) -> ApprovalResponse:
    """Issue the short-lived single-use approval after the user's explicit confirm."""
    return await service.issue_approval(current_user.user_id, trip_id, payload)


@router.post(
    "/confirm",
    response_model=BookingRecordResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def confirm_booking(
    trip_id: UUID,
    payload: ConfirmBookingRequest,
    current_user: CurrentUser,
    service: BookingServiceDep,
) -> BookingRecordResponse:
    return await service.confirm_booking(current_user.user_id, trip_id, payload)


@router.post(
    "/cancel",
    response_model=BookingRecordResponse,
    responses=_errors(401, 404, 409, 422, 503),
)
async def cancel_booking(
    trip_id: UUID,
    payload: CancelBookingRequest,
    current_user: CurrentUser,
    service: BookingServiceDep,
) -> BookingRecordResponse:
    return await service.cancel_booking(current_user.user_id, trip_id, payload)
