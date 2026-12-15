"""Request/response DTOs for general travel assistant sessions, runs, and trip selection (D-29)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.agentic.workflows.assistant_chat.contract import (
    AssistantCitation,
    AssistantOutcome,
    AssistantRunRequest,
    AssistantStage,
    TripChoice,
    TripChoicePage,
)
from src.modules.conversation.message_dto import MessageResponse
from src.shared.memory_dto import MemoryProposalResultResponse
from src.shared.trip_profile_dto import validate_non_blank

AssistantRunStatus = Literal["running", "completed", "cancelled", "failed"]
AssistantErrorCode = Literal["provider_unavailable", "generation_failed", "interrupted"]


class CreateAssistantChatSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str | None = Field(default=None, max_length=255)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "title")
        return value


class SelectTripRequest(BaseModel):
    """Structured trip selection action bound to a server-issued selection_turn_id (D-29)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    selection_turn_id: UUID
    trip_id: UUID


class AssistantStepResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    stage: AssistantStage
    label: str | None = Field(default=None, max_length=120)
    started_at: datetime


class AssistantRunError(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    code: AssistantErrorCode
    retryable: bool


class AssistantRunResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: UUID
    agent_session_id: UUID
    status: AssistantRunStatus
    outcome: AssistantOutcome | None = None
    destination_id: str | None = None
    steps: list[AssistantStepResponse] = Field(default_factory=list, max_length=12)
    user_message: MessageResponse
    assistant_message: MessageResponse | None = None
    citations: list[AssistantCitation] = Field(default_factory=list)
    trip_choices: TripChoicePage | None = None
    selected_trip: TripChoice | None = None
    error: AssistantRunError | None = None
    memory_suggestion: MemoryProposalResultResponse | None = None


class AssistantSessionStateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    agent_session_id: UUID
    selected_trip: TripChoice | None = None
    active_run: AssistantRunResponse | None = None


__all__ = [
    "AssistantSessionStateResponse",
    "AssistantCitation",
    "AssistantErrorCode",
    "AssistantOutcome",
    "AssistantRunError",
    "AssistantRunRequest",
    "AssistantRunResponse",
    "AssistantRunStatus",
    "AssistantStage",
    "AssistantStepResponse",
    "CreateAssistantChatSessionRequest",
    "SelectTripRequest",
    "TripChoice",
    "TripChoicePage",
]
