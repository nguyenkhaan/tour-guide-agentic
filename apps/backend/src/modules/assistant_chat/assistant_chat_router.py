from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, status

from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.assistant_chat.assistant_chat_dependency import get_assistant_chat_service
from src.modules.assistant_chat.assistant_chat_dto import (
    AssistantApprovalDecisionResponse,
    AssistantChatTurnResponse,
    CancelAssistantApprovalRequest,
    ConfirmAssistantApprovalRequest,
    CreateAssistantChatSessionRequest,
    SelectAssistantTripRequest,
    SendAssistantChatMessageRequest,
    TripSelectionDTO,
)
from src.modules.assistant_chat.assistant_chat_service import AssistantChatService
from src.modules.conversation.agent_session_dto import AgentSessionResponse

router = APIRouter(prefix="/api/assistant-chat/sessions", tags=["assistant-chat"])
AssistantChat = Annotated[AssistantChatService, Depends(get_assistant_chat_service)]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorEnvelope}, 422: {"model": ErrorEnvelope}},
)
async def create_assistant_chat_session(
    body: CreateAssistantChatSessionRequest, current_user: CurrentUser, service: AssistantChat
) -> AgentSessionResponse:
    return await service.create_session(body, current_user.user_id)


@router.post(
    "/{agent_session_id}/messages",
    status_code=status.HTTP_201_CREATED,
    responses={code: {"model": ErrorEnvelope} for code in (401, 404, 409, 422, 503)},
)
async def send_assistant_chat_message(
    agent_session_id: UUID,
    body: SendAssistantChatMessageRequest,
    current_user: CurrentUser,
    service: AssistantChat,
) -> AssistantChatTurnResponse:
    return await service.send_message(agent_session_id, body, current_user)


@router.post(
    "/{agent_session_id}/approvals/{approval_id}/confirm",
    responses={code: {"model": ErrorEnvelope} for code in (401, 404, 409, 422)},
)
async def confirm_assistant_approval(
    agent_session_id: UUID,
    approval_id: UUID,
    body: ConfirmAssistantApprovalRequest,
    current_user: CurrentUser,
    service: AssistantChat,
) -> AssistantApprovalDecisionResponse:
    return await service.confirm_approval(agent_session_id, approval_id, body, current_user)


@router.post(
    "/{agent_session_id}/approvals/{approval_id}/cancel",
    responses={code: {"model": ErrorEnvelope} for code in (401, 404, 409, 422)},
)
async def cancel_assistant_approval(
    agent_session_id: UUID,
    approval_id: UUID,
    current_user: CurrentUser,
    service: AssistantChat,
    body: CancelAssistantApprovalRequest | None = Body(default=None),
) -> AssistantApprovalDecisionResponse:
    return await service.cancel_approval(
        agent_session_id,
        approval_id,
        body or CancelAssistantApprovalRequest(),
        current_user,
    )


@router.post(
    "/{agent_session_id}/trip-selections/{selection_id}/select",
    responses={code: {"model": ErrorEnvelope} for code in (401, 404, 409, 422)},
)
async def select_assistant_trip(
    agent_session_id: UUID,
    selection_id: UUID,
    body: SelectAssistantTripRequest,
    current_user: CurrentUser,
    service: AssistantChat,
) -> TripSelectionDTO:
    return await service.select_trip(agent_session_id, selection_id, body, current_user)
