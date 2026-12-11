"""Public conversation DTOs."""

from src.modules.conversation.agent_session_dto import (
    AgentSessionPageResponse,
    AgentSessionResponse,
    AgentSessionStatus,
    CreateAgentSessionRequest,
    UpdateAgentSessionRequest,
)
from src.modules.conversation.message_dto import (
    CreateMessageRequest,
    MessagePageResponse,
    MessageResponse,
    MessageRole,
    SessionCreatedPlansItem,
    SessionPlanStateResponse,
    SessionProposalStateItem,
    TripAssistantMessageRequest,
    TripAssistantMessageResponse,
)

CreateTripAssistantSessionRequest = CreateAgentSessionRequest

__all__ = [
    "AgentSessionPageResponse",
    "AgentSessionResponse",
    "AgentSessionStatus",
    "CreateAgentSessionRequest",
    "CreateTripAssistantSessionRequest",
    "CreateMessageRequest",
    "MessagePageResponse",
    "MessageResponse",
    "MessageRole",
    "SessionCreatedPlansItem",
    "SessionPlanStateResponse",
    "SessionProposalStateItem",
    "TripAssistantMessageRequest",
    "TripAssistantMessageResponse",
    "UpdateAgentSessionRequest",
]
