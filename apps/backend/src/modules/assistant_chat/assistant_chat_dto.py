"""Request/response DTOs for general travel assistant sessions (D-29)."""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.shared.trip_profile_dto import validate_non_blank


class CreateAssistantChatSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str | None = Field(default=None, max_length=255)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "title")
        return value
