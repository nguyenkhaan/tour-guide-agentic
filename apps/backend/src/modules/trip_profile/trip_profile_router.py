"""Authenticated UC-01 HTTP endpoints."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.error_models import ErrorEnvelope
from src.modules.auth.auth_service import get_authenticated_subject
from src.modules.trip_profile.trip_profile_dto import (
    CreateTripProfileRequest,
    TripProfileResponse,
    UpdateTripProfileRequest,
)
from src.modules.trip_profile.trip_profile_service import TripProfileService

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
    subject: Annotated[str, Depends(get_authenticated_subject)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TripProfileResponse:
    return await TripProfileService(db).create(body, subject)


@router.patch("/{trip_id}/profile", response_model=TripProfileResponse, responses=ERROR_RESPONSES)
async def update_trip_profile(
    trip_id: UUID,
    body: UpdateTripProfileRequest,
    subject: Annotated[str, Depends(get_authenticated_subject)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TripProfileResponse:
    return await TripProfileService(db).update(trip_id, body, subject)
