"""Authenticated agent session and message HTTP endpoints."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.conversation.conversation_dependency import get_conversation_service
from src.modules.conversation.conversation_dto import (
    AgentSessionPageResponse,
    AgentSessionResponse,
    AgentSessionStatus,
    CreateAgentSessionRequest,
    CreateMessageRequest,
    CreateTripAssistantSessionRequest,
    MessagePageResponse,
    MessageResponse,
    SessionPlanStateResponse,
    TripAssistantMessageRequest,
    TripAssistantMessageResponse,
    UpdateAgentSessionRequest,
)
from src.modules.conversation.conversation_service import ConversationService

router = APIRouter(prefix="/api/agent-sessions", tags=["conversations"])

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorEnvelope},
    404: {"model": ErrorEnvelope},
    409: {"model": ErrorEnvelope},
    422: {"model": ErrorEnvelope},
    503: {"model": ErrorEnvelope},
}


@router.post(
    "",
    response_model=AgentSessionResponse,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
)
async def create_agent_session(
    body: CreateAgentSessionRequest,
    current_user: CurrentUser,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> AgentSessionResponse:
    return await service.create_session(body, current_user.user_id)


@router.get("", response_model=AgentSessionPageResponse, responses=ERROR_RESPONSES)
async def list_agent_sessions(
    current_user: CurrentUser,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
    destination_id: str | None = Query(default=None),
    status_filter: AgentSessionStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
) -> AgentSessionPageResponse:
    return await service.list_sessions(
        current_user.user_id,
        destination_id=destination_id,
        status_filter=status_filter,
        limit=limit,
        cursor=cursor,
    )


@router.get(
    "/{agent_session_id}",
    response_model=AgentSessionResponse,
    responses=ERROR_RESPONSES,
)
async def get_agent_session(
    agent_session_id: UUID,
    current_user: CurrentUser,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> AgentSessionResponse:
    return await service.get_session(agent_session_id, current_user.user_id)


@router.patch(
    "/{agent_session_id}",
    response_model=AgentSessionResponse,
    responses=ERROR_RESPONSES,
)
async def update_agent_session(
    agent_session_id: UUID,
    body: UpdateAgentSessionRequest,
    current_user: CurrentUser,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> AgentSessionResponse:
    return await service.update_session(agent_session_id, body, current_user.user_id)


@router.delete(
    "/{agent_session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=ERROR_RESPONSES,
)
async def delete_agent_session(
    agent_session_id: UUID,
    current_user: CurrentUser,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> Response:
    await service.delete_session(agent_session_id, current_user.user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{agent_session_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
)
async def create_session_message(
    agent_session_id: UUID,
    body: CreateMessageRequest,
    current_user: CurrentUser,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> MessageResponse:
    return await service.create_message(agent_session_id, body, current_user.user_id)


@router.get(
    "/{agent_session_id}/messages",
    response_model=MessagePageResponse,
    responses=ERROR_RESPONSES,
)
async def list_session_messages(
    agent_session_id: UUID,
    current_user: CurrentUser,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
) -> MessagePageResponse:
    return await service.list_messages(
        agent_session_id, current_user.user_id, limit=limit, cursor=cursor
    )


@router.get(
    "/{agent_session_id}/plan-state",
    response_model=SessionPlanStateResponse,
    responses=ERROR_RESPONSES,
)
async def get_session_plan_state(
    agent_session_id: UUID,
    current_user: CurrentUser,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> SessionPlanStateResponse:
    return await service.get_session_plan_state(agent_session_id, current_user.user_id)


trip_router = APIRouter(prefix="/api/trips", tags=["trip-assistant"])


@trip_router.post(
    "/{trip_id}/assistant/sessions",
    response_model=AgentSessionResponse,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
)
async def create_trip_assistant_session(
    trip_id: UUID,
    body: CreateTripAssistantSessionRequest,
    current_user: CurrentUser,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> AgentSessionResponse:
    return await service.create_trip_session(trip_id, current_user.user_id, body)


@trip_router.get(
    "/{trip_id}/assistant/sessions",
    response_model=AgentSessionPageResponse,
    responses=ERROR_RESPONSES,
)
async def list_trip_assistant_sessions(
    trip_id: UUID,
    current_user: CurrentUser,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
    limit: int = Query(default=20, ge=1, le=100),
) -> AgentSessionPageResponse:
    return await service.list_trip_sessions(trip_id, current_user.user_id, limit=limit)


@trip_router.get(
    "/{trip_id}/assistant/sessions/{agent_session_id}/messages",
    response_model=MessagePageResponse,
    responses=ERROR_RESPONSES,
)
async def list_trip_assistant_messages(
    trip_id: UUID,
    agent_session_id: UUID,
    current_user: CurrentUser,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
    limit: int = Query(default=20, ge=1, le=100),
) -> MessagePageResponse:
    return await service.list_trip_messages(
        trip_id, agent_session_id, current_user.user_id, limit=limit
    )


@trip_router.post(
    "/{trip_id}/assistant/sessions/{agent_session_id}/messages",
    response_model=TripAssistantMessageResponse,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
)
async def send_trip_assistant_message(
    trip_id: UUID,
    agent_session_id: UUID,
    body: TripAssistantMessageRequest,
    current_user: CurrentUser,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> TripAssistantMessageResponse:
    return await service.send_trip_message(
        trip_id,
        agent_session_id,
        body,
        current_user.user_id,
    )
