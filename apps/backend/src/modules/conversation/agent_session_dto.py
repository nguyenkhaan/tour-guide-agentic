from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.shared.destination_dto import DestinationId
from src.shared.trip_profile_dto import get_enabled_destination_ids, validate_non_blank

AgentSessionStatus = Literal["active", "archived"]
AgentSessionKind = Literal["place_qa", "trip_companion", "assistant_chat"]


class CreateAgentSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: DestinationId | None = None
    title: str | None = Field(default=None, max_length=255)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "title")
        return value

    @model_validator(mode="after")
    def validate_destination(self) -> Self:
        if (
            self.destination_id is not None
            and self.destination_id not in get_enabled_destination_ids()
        ):
            raise ValueError(f"Unsupported or disabled destination_id: {self.destination_id}")
        return self


class UpdateAgentSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str | None = Field(default=None, max_length=255)
    summary: str | None = None
    status: AgentSessionStatus | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "title")
        return value


class AgentSessionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    agent_session_id: UUID
    trip_id: UUID | None = None
    destination_id: DestinationId | None = None
    kind: AgentSessionKind = "place_qa"
    legacy_general_chat: bool = False
    title: str | None = None
    summary: str | None = None
    status: AgentSessionStatus = "active"
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None


class AgentSessionListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[AgentSessionResponse] = Field(default_factory=list)


class AgentSessionPageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[AgentSessionResponse] = Field(default_factory=list)
    next_cursor: str | None = None
    has_more: bool = False


def verify_agent_session_binding(
    *,
    authenticated_subject: str,
    session_owner_user_id: str,
    session_destination_id: str | None,
    resolved_destination_id: str | None,
) -> None:
    """Verify that an agent_session belongs to the JWT subject and matches destination_id."""
    if not authenticated_subject.strip():
        raise PermissionError("Authenticated subject is required")
    if session_owner_user_id != authenticated_subject:
        raise PermissionError("Agent session does not belong to authenticated subject")
    enabled_destinations = get_enabled_destination_ids()
    if session_destination_id is not None and session_destination_id not in enabled_destinations:
        raise ValueError(f"Unsupported session destination_id: {session_destination_id}")
    if resolved_destination_id is not None and resolved_destination_id not in enabled_destinations:
        raise ValueError(f"Unsupported resolved destination_id: {resolved_destination_id}")
    if (
        session_destination_id is not None
        and resolved_destination_id is not None
        and session_destination_id != resolved_destination_id
    ):
        raise ValueError("Agent session destination_id does not match resolved destination_id")
