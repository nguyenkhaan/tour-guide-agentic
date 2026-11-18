"""Public conversation DTOs re-exported from the shared API DTO package."""

from src.api.dtos.agent_session import (
    AgentSessionPageResponse,
    AgentSessionResponse,
    AgentSessionStatus,
    CreateAgentSessionRequest,
    UpdateAgentSessionRequest,
)
from src.api.dtos.message import (
    CreateMessageRequest,
    MessagePageResponse,
    MessageResponse,
    MessageRole,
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
    "TripAssistantMessageRequest",
    "TripAssistantMessageResponse",
    "UpdateAgentSessionRequest",
]
