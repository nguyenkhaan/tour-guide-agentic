"""Authenticated HTTP endpoints for general travel assistant chat (D-29)."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.assistant_chat.assistant_chat_dependency import get_assistant_chat_service
from src.modules.assistant_chat.assistant_chat_dto import (
    AssistantRunRequest,
    AssistantRunResponse,
    AssistantSessionStateResponse,
    CreateAssistantChatSessionRequest,
    SelectTripRequest,
    TripChoicePage,
)
from src.modules.assistant_chat.assistant_chat_service import (
    DEFAULT_TRIP_CHOICE_LIMIT,
    MAX_TRIP_CHOICE_LIMIT,
    AssistantChatService,
)
from src.modules.conversation.agent_session_dto import AgentSessionResponse

router = APIRouter(prefix="/api/assistant-chat", tags=["assistant-chat"])

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorEnvelope},
    404: {"model": ErrorEnvelope},
    409: {"model": ErrorEnvelope},
    422: {"model": ErrorEnvelope},
    503: {"model": ErrorEnvelope},
}

Service = Annotated[AssistantChatService, Depends(get_assistant_chat_service)]


@router.post(
    "/sessions",
    response_model=AgentSessionResponse,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
)
async def create_assistant_chat_session(
    body: CreateAssistantChatSessionRequest,
    current_user: CurrentUser,
    service: Service,
) -> AgentSessionResponse:
    return await service.create_session(current_user, body.title)


@router.get(
    "/sessions/{session_id}",
    response_model=AssistantSessionStateResponse,
    responses=ERROR_RESPONSES,
)
async def get_assistant_chat_session(
    session_id: UUID, current_user: CurrentUser, service: Service
) -> AssistantSessionStateResponse:
    return await service.get_session_state(current_user, session_id)


@router.post(
    "/sessions/{session_id}/runs",
    response_model=AssistantRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses=ERROR_RESPONSES,
)
async def start_assistant_chat_run(
    session_id: UUID,
    body: AssistantRunRequest,
    current_user: CurrentUser,
    service: Service,
) -> AssistantRunResponse:
    return await service.start_run(current_user, session_id, body)


@router.get(
    "/sessions/{session_id}/runs/{run_id}",
    response_model=AssistantRunResponse,
    responses=ERROR_RESPONSES,
)
async def get_assistant_chat_run(
    session_id: UUID,
    run_id: UUID,
    current_user: CurrentUser,
    service: Service,
) -> AssistantRunResponse:
    return await service.get_run(current_user, session_id, run_id)


@router.post(
    "/sessions/{session_id}/runs/{run_id}/cancel",
    response_model=AssistantRunResponse,
    responses=ERROR_RESPONSES,
)
async def cancel_assistant_chat_run(
    session_id: UUID,
    run_id: UUID,
    current_user: CurrentUser,
    service: Service,
) -> AssistantRunResponse:
    return await service.cancel_run(current_user, session_id, run_id)


@router.get(
    "/sessions/{session_id}/trip-choices",
    response_model=TripChoicePage,
    responses=ERROR_RESPONSES,
)
async def list_assistant_chat_trip_choices(
    session_id: UUID,
    current_user: CurrentUser,
    service: Service,
    q: str = Query(default="", max_length=120),
    cursor: str | None = Query(default=None, max_length=512),
    limit: int = Query(default=DEFAULT_TRIP_CHOICE_LIMIT, ge=1, le=MAX_TRIP_CHOICE_LIMIT),
) -> TripChoicePage:
    return await service.find_trip_choices(current_user, session_id, q, cursor=cursor, limit=limit)


@router.post(
    "/sessions/{session_id}/trip-selection",
    response_model=AgentSessionResponse,
    responses=ERROR_RESPONSES,
)
async def select_assistant_chat_trip(
    session_id: UUID,
    body: SelectTripRequest,
    current_user: CurrentUser,
    service: Service,
) -> AgentSessionResponse:
    return await service.select_trip(current_user, session_id, body.selection_turn_id, body.trip_id)
