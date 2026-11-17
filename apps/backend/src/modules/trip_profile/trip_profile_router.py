"""Authenticated UC-01 HTTP endpoints."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.trip_profile.trip_profile_dependency import get_trip_profile_service
from src.modules.trip_profile.trip_profile_dto import (
    CreateTripProfileRequest,
    CreateTripSuggestionsRequest,
    TripProfileResponse,
    TripSuggestionsResponse,
    UpdateTripProfileRequest,
)
from src.modules.trip_profile.trip_profile_service import TripProfileService
from src.modules.trip_profile.trip_suggestions_service import TripSuggestionsService

router = APIRouter(prefix="/api/trips", tags=["trips"])

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorEnvelope},
    403: {"model": ErrorEnvelope},
    404: {"model": ErrorEnvelope},
    409: {"model": ErrorEnvelope},
    422: {"model": ErrorEnvelope},
    503: {"model": ErrorEnvelope},
}


@router.post(
    "",
    response_model=TripProfileResponse,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
)
async def create_trip_profile(
    body: CreateTripProfileRequest,
    current_user: CurrentUser,
    service: Annotated[TripProfileService, Depends(get_trip_profile_service)],
) -> TripProfileResponse:
    return await service.create(body, current_user.user_id)


@router.patch("/{trip_id}/profile", response_model=TripProfileResponse, responses=ERROR_RESPONSES)
async def update_trip_profile(
    trip_id: UUID,
    body: UpdateTripProfileRequest,
    current_user: CurrentUser,
    service: Annotated[TripProfileService, Depends(get_trip_profile_service)],
) -> TripProfileResponse:
    return await service.update(trip_id, body, current_user.user_id)


@router.post(
    "/{trip_id}/suggestions", response_model=TripSuggestionsResponse, responses=ERROR_RESPONSES
)
async def create_trip_suggestions(
    trip_id: UUID,
    body: CreateTripSuggestionsRequest,
    current_user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TripSuggestionsResponse:
    return await TripSuggestionsService(db).suggest(trip_id, body, current_user.user_id)
