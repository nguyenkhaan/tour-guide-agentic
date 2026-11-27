"""Trip companion routes (D-27): one continuous, read-only conversation per trip."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.middlewares.auth_middleware import CurrentUser
from src.modules.conversation.conversation_router import ERROR_RESPONSES
from src.modules.conversation.message_dto import MessagePageResponse
from src.modules.trip_companion.companion_dto import (
    CompanionRunRequest,
    CompanionRunResponse,
    TripCompanionResponse,
)
from src.modules.trip_companion.companion_service import TripCompanionService

trip_companion_router = APIRouter(prefix="/api/trips", tags=["trip-companion"])


def get_trip_companion_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: CurrentUser,
) -> TripCompanionService:
    return TripCompanionService(db, user=current_user)


Service = Annotated[TripCompanionService, Depends(get_trip_companion_service)]


@trip_companion_router.get(
    "/{trip_id}/companion", response_model=TripCompanionResponse, responses=ERROR_RESPONSES
)
async def get_trip_companion(
    trip_id: UUID,
    _: CurrentUser,
    service: Service,
    limit: int = Query(default=30, ge=1, le=100),
) -> TripCompanionResponse:
    return await service.get_companion(trip_id, limit=limit)


@trip_companion_router.get(
    "/{trip_id}/companion/messages",
    response_model=MessagePageResponse,
    responses=ERROR_RESPONSES,
)
async def list_trip_companion_messages(
    trip_id: UUID,
    _: CurrentUser,
    service: Service,
    cursor: str | None = Query(default=None, max_length=512),
    limit: int = Query(default=30, ge=1, le=100),
) -> MessagePageResponse:
    return await service.list_messages(trip_id, cursor=cursor, limit=limit)


@trip_companion_router.post(
    "/{trip_id}/companion/runs",
    response_model=CompanionRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses=ERROR_RESPONSES,
)
async def start_trip_companion_run(
    trip_id: UUID, body: CompanionRunRequest, _: CurrentUser, service: Service
) -> CompanionRunResponse:
    return await service.start_run(trip_id, body)


@trip_companion_router.get(
    "/{trip_id}/companion/runs/{run_id}",
    response_model=CompanionRunResponse,
    responses=ERROR_RESPONSES,
)
async def get_trip_companion_run(
    trip_id: UUID, run_id: UUID, _: CurrentUser, service: Service
) -> CompanionRunResponse:
    return await service.get_run(trip_id, run_id)


@trip_companion_router.post(
    "/{trip_id}/companion/runs/{run_id}/cancel",
    response_model=CompanionRunResponse,
    responses=ERROR_RESPONSES,
)
async def cancel_trip_companion_run(
    trip_id: UUID, run_id: UUID, _: CurrentUser, service: Service
) -> CompanionRunResponse:
    return await service.cancel_run(trip_id, run_id)
