"""Media metadata request and response DTOs."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.api.dtos.trip_profile import validate_non_blank


class MediaFileResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    media_file_id: UUID
    original_filename: str | None = Field(default=None, max_length=255)
    mime_type: str = Field(min_length=1, max_length=127)
    byte_size: int = Field(ge=0)
    purpose: str = Field(min_length=1, max_length=32)
    created_at: datetime


class UploadMediaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    original_filename: str | None = Field(default=None, max_length=255)
    mime_type: str = Field(min_length=1, max_length=127)
    purpose: str = Field(default="chat_attachment", min_length=1, max_length=32)

    @field_validator("original_filename", "mime_type", "purpose")
    @classmethod
    def validate_text_fields(cls, value: str | None, info) -> str | None:
        if value is not None:
            validate_non_blank(value, info.field_name)
        return value
