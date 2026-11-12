"""Media metadata response DTOs."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MediaFileResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    media_file_id: UUID
    original_filename: str | None = Field(default=None, max_length=255)
    mime_type: str = Field(min_length=1, max_length=127)
    byte_size: int = Field(ge=0)
    purpose: str = Field(min_length=1, max_length=32)
    created_at: datetime
    url: str | None = Field(default=None, max_length=1000)
