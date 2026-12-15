"""HTTP contract for the trip companion (D-27)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.agentic.workflows.trip_companion.contract import (
    CompanionAction,
    CompanionCitation,
    CompanionStage,
)
from src.modules.conversation.agent_session_dto import AgentSessionResponse
from src.modules.conversation.message_dto import MessagePageResponse, MessageResponse
from src.shared.memory_dto import MemoryProposalResultResponse

CompanionRunStatus = Literal["running", "completed", "cancelled", "failed"]
CompanionErrorCode = Literal[
    "provider_unavailable", "insufficient_context", "generation_failed", "interrupted"
]


class CompanionRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    content: str = Field(min_length=1, max_length=1000)
    language: Literal["auto", "vi", "en"] = "auto"
    client_turn_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("content must not be blank")
        return stripped


class CompanionStepResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    stage: CompanionStage
    label: str | None = Field(default=None, max_length=120)
    started_at: datetime


class CompanionRunError(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    code: CompanionErrorCode
    retryable: bool


class CompanionRunResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: UUID
    trip_id: UUID
    destination_id: str
    agent_session_id: UUID
    status: CompanionRunStatus
    steps: list[CompanionStepResponse] = Field(default_factory=list, max_length=12)
    user_message: MessageResponse
    assistant_message: MessageResponse | None = None
    actions: list[CompanionAction] = Field(default_factory=list)
    citations: list[CompanionCitation] = Field(default_factory=list)
    error: CompanionRunError | None = None
    memory_suggestion: MemoryProposalResultResponse | None = None


class TripCompanionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    session: AgentSessionResponse | None = None
    messages: MessagePageResponse
    active_run: CompanionRunResponse | None = None
