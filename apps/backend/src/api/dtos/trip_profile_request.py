from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.api.dtos.destination import DestinationId
from src.api.dtos.trip_profile import (
    NonEmptyStr,
    TripLanguage,
    TripProfile,
    TripProfileInput,
    get_enabled_destination_ids,
    validate_non_blank,
)


class CreateTripProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request_text: NonEmptyStr | None = None
    profile_input: TripProfileInput | None = None
    destination_id: DestinationId | None = None
    requested_destination: str | None = Field(default=None, max_length=255)
    language: TripLanguage | None = None
    agent_session_id: UUID | None = None

    @field_validator("request_text", "requested_destination")
    @classmethod
    def validate_non_blank_fields(cls, value: str | None, info) -> str | None:
        if value is not None:
            validate_non_blank(value, info.field_name)
        return value

    @model_validator(mode="after")
    def validate_selected_destination(self) -> Self:
        if self.request_text is None and self.profile_input is None:
            raise ValueError("At least one of request_text or profile_input must be provided")
        if (
            self.destination_id is not None
            and self.destination_id not in get_enabled_destination_ids()
        ):
            raise ValueError(f"Unsupported or disabled destination_id: {self.destination_id}")
        return self


class UpdateTripProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: DestinationId | None = Field(...)
    expected_version: int = Field(ge=1, strict=True)
    request_text: NonEmptyStr | None = None
    profile: TripProfile | None = None
    title: NonEmptyStr | None = Field(default=None, max_length=255)
    agent_session_id: UUID | None = None

    @field_validator("request_text", "title")
    @classmethod
    def validate_optional_text_fields(cls, value: str | None, info) -> str | None:
        if value is not None:
            validate_non_blank(value, info.field_name)
        return value

    @model_validator(mode="after")
    def validate_update_payload(self) -> Self:
        if self.request_text is None and self.profile is None:
            raise ValueError("At least one of request_text or profile must be provided")
        return self
