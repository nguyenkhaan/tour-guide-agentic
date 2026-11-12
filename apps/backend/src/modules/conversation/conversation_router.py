"""Authenticated agent session and message HTTP endpoints."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from src.error_models import ErrorEnvelope
from src.modules.auth.auth_service import get_authenticated_subject
from src.modules.conversation.conversation_dependency import get_conversation_service
from src.modules.conversation.conversation_dto import (
    AgentSessionPageResponse,
    AgentSessionResponse,
    AgentSessionStatus,
    CreateAgentSessionRequest,
    CreateMessageRequest,
    MessagePageResponse,
    MessageResponse,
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
    subject: Annotated[str, Depends(get_authenticated_subject)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> AgentSessionResponse:
    return await service.create_session(body, subject)


@router.get("", response_model=AgentSessionPageResponse, responses=ERROR_RESPONSES)
async def list_agent_sessions(
    subject: Annotated[str, Depends(get_authenticated_subject)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
    destination_id: str | None = Query(default=None),
    status_filter: AgentSessionStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
) -> AgentSessionPageResponse:
    return await service.list_sessions(
        subject,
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
    subject: Annotated[str, Depends(get_authenticated_subject)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> AgentSessionResponse:
    return await service.get_session(agent_session_id, subject)


@router.patch(
    "/{agent_session_id}",
    response_model=AgentSessionResponse,
    responses=ERROR_RESPONSES,
)
async def update_agent_session(
    agent_session_id: UUID,
    body: UpdateAgentSessionRequest,
    subject: Annotated[str, Depends(get_authenticated_subject)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> AgentSessionResponse:
    return await service.update_session(agent_session_id, body, subject)


@router.delete(
    "/{agent_session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=ERROR_RESPONSES,
)
async def delete_agent_session(
    agent_session_id: UUID,
    subject: Annotated[str, Depends(get_authenticated_subject)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> Response:
    await service.delete_session(agent_session_id, subject)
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
    subject: Annotated[str, Depends(get_authenticated_subject)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> MessageResponse:
    return await service.create_message(agent_session_id, body, subject)


@router.get(
    "/{agent_session_id}/messages",
    response_model=MessagePageResponse,
    responses=ERROR_RESPONSES,
)
async def list_session_messages(
    agent_session_id: UUID,
    subject: Annotated[str, Depends(get_authenticated_subject)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
) -> MessagePageResponse:
    return await service.list_messages(agent_session_id, subject, limit=limit, cursor=cursor)
