"""Authenticated HTTP endpoints for general travel assistant chat (D-29)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, status

from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.assistant_chat.assistant_chat_dependency import get_assistant_chat_service
from src.modules.assistant_chat.assistant_chat_dto import CreateAssistantChatSessionRequest
from src.modules.assistant_chat.assistant_chat_service import AssistantChatService
from src.modules.conversation.agent_session_dto import AgentSessionResponse

router = APIRouter(prefix="/api/assistant-chat", tags=["assistant-chat"])

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorEnvelope},
    404: {"model": ErrorEnvelope},
    409: {"model": ErrorEnvelope},
    422: {"model": ErrorEnvelope},
    503: {"model": ErrorEnvelope},
}


@router.post(
    "/sessions",
    response_model=AgentSessionResponse,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
)
async def create_assistant_chat_session(
    body: CreateAssistantChatSessionRequest,
    current_user: CurrentUser,
    service: Annotated[AssistantChatService, Depends(get_assistant_chat_service)],
) -> AgentSessionResponse:
    return await service.create_session(current_user, body.title)
