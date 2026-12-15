from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.modules.assistant_chat.approval_dto import ApprovalRequestDTO, TripSelectionDTO
from src.modules.narration.narration_dto import PlanBoardCardDTO, PlanProposalDTO
from src.shared.memory_dto import MemoryProposalResultResponse
from src.shared.trip_profile_dto import NonEmptyStr, validate_non_blank

MessageRole = Literal["user", "assistant", "system", "tool"]
TripAssistantStatus = Literal["completed", "insufficient_evidence", "provider_unavailable"]
TripAssistantLanguage = Literal["vi", "en"]
# Clients may only author user turns; assistant/system/tool messages are written by
# backend code so untrusted input can never be replayed as an instruction.
ClientMessageRole = Literal["user"]


class CreateMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    content: NonEmptyStr
    role: ClientMessageRole = "user"

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        return validate_non_blank(value, "content")


class TripAssistantMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    content: NonEmptyStr
    language: TripAssistantLanguage = "vi"

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        return validate_non_blank(value, "content")


class MessageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    message_id: UUID
    agent_session_id: UUID
    role: MessageRole
    content: NonEmptyStr
    citations_json: list[dict[str, Any]] = Field(default_factory=list)
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    run_id: str | None = Field(default=None, max_length=128)
    created_at: datetime
    memory_suggestion: MemoryProposalResultResponse | None = None
    plan_proposal: PlanProposalDTO | None = None
    created_plans: tuple[PlanBoardCardDTO, ...] = Field(default_factory=tuple)
    approval_requests: tuple[ApprovalRequestDTO, ...] = Field(default_factory=tuple)
    trip_selection: TripSelectionDTO | None = None

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        return validate_non_blank(value, "content")

    @field_validator("run_id")
    @classmethod
    def validate_run_id(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "run_id")
        return value


class MessageListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[MessageResponse] = Field(default_factory=list)


class MessagePageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[MessageResponse] = Field(default_factory=list)
    next_cursor: str | None = None
    last_cursor: str | None = None
    has_more: bool = False


class SessionProposalStateItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    message_id: UUID
    plan_proposal: PlanProposalDTO


class SessionCreatedPlansItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    message_id: UUID
    created_plans: tuple[PlanBoardCardDTO, ...] = Field(default_factory=tuple)


class SessionPlanStateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    proposals: list[SessionProposalStateItem] = Field(default_factory=list)
    created_plans: list[SessionCreatedPlansItem] = Field(default_factory=list)


class TripAssistantMessageResponse(BaseModel):
    """One trip assistant turn, including the persisted user turn and optional answer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    user_message: MessageResponse
    assistant_message: MessageResponse | None = None
    status: TripAssistantStatus
    citations: list[dict[str, Any]] = Field(default_factory=list)
    retryable: bool = False
    progress: list[str] = Field(default_factory=list)
    memory_suggestion: MemoryProposalResultResponse | None = None
