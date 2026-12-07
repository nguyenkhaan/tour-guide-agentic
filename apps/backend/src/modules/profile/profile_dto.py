"""User profile request and response DTOs."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.shared.trip_profile_dto import validate_non_blank


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    display_name: str | None = None
    preferences_json: dict[str, Any] = Field(default_factory=dict)
    default_budget_vnd: int | None = Field(default=None, ge=0)
    locale: str | None = Field(default=None, max_length=16)
    created_at: datetime
    updated_at: datetime


class UpdateUserProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    display_name: str | None = Field(default=None, max_length=255)
    preferences_json: dict[str, Any] | None = None
    default_budget_vnd: int | None = Field(default=None, ge=0)
    locale: str | None = Field(default=None, max_length=16)

    @field_validator("display_name", "locale")
    @classmethod
    def validate_optional_text_fields(cls, value: str | None, info) -> str | None:
        if value is not None:
            validate_non_blank(value, info.field_name)
        return value

    @field_validator("default_budget_vnd", mode="before")
    @classmethod
    def reject_bool_budget(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("default_budget_vnd must be an integer, not a boolean")
        return value
