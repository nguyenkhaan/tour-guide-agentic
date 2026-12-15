from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from src.modules.assistant_chat.approval_dto import (
    AdjustmentApprovalPreviewDTO,
    AdjustmentDiffItemDTO,
    ApprovalCostsDTO,
    ApprovalItineraryDayDTO,
    ApprovalItinerarySlotDTO,
    ApprovalReferenceDTO,
    ApprovalRequestDTO,
    AssistantApprovalDecisionResponse,
    CancelAssistantApprovalRequest,
    ConfirmAssistantApprovalRequest,
    ItineraryApprovalPreviewDTO,
    MemoryApprovalPreviewDTO,
    SelectAssistantTripRequest,
    TripSelectionDTO,
    TripSelectionItemDTO,
)
from src.modules.conversation.message_dto import MessageResponse


class CreateAssistantChatSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
        | None
    ) = None


class SendAssistantChatMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    client_turn_id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{8,64}$")] | None = None


class AssistantChatTurnResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: UUID
    user_message: MessageResponse
    assistant_message: MessageResponse


__all__ = [
    "AdjustmentApprovalPreviewDTO",
    "AdjustmentDiffItemDTO",
    "ApprovalCostsDTO",
    "ApprovalItineraryDayDTO",
    "ApprovalItinerarySlotDTO",
    "ApprovalReferenceDTO",
    "ApprovalRequestDTO",
    "AssistantApprovalDecisionResponse",
    "AssistantChatTurnResponse",
    "CancelAssistantApprovalRequest",
    "ConfirmAssistantApprovalRequest",
    "CreateAssistantChatSessionRequest",
    "ItineraryApprovalPreviewDTO",
    "MemoryApprovalPreviewDTO",
    "SelectAssistantTripRequest",
    "SendAssistantChatMessageRequest",
    "TripSelectionDTO",
    "TripSelectionItemDTO",
]
