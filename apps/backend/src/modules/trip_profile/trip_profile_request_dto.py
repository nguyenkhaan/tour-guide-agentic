from datetime import date
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.shared.destination_dto import DestinationId
from src.shared.trip_profile_dto import (
    MAX_TRIP_DAYS,
    ClarificationAnswer,
    NonEmptyStr,
    TripLanguage,
    TripProfile,
    TripProfileInput,
    get_enabled_destination_ids,
    validate_non_blank,
)


def validate_selected_dates(start: date | None, end: date | None) -> None:
    if (start is None) != (end is None):
        raise ValueError("start_date and end_date must be provided together")
    if start is not None and end is not None:
        if not 1 <= (end - start).days + 1 <= MAX_TRIP_DAYS:
            raise ValueError("Selected trip dates must span 1 to 5 days inclusive")


class CreateTripProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request_text: NonEmptyStr | None = None
    profile_input: TripProfileInput | None = None
    destination_id: DestinationId | None = None
    requested_destination: str | None = Field(default=None, max_length=255)
    language: TripLanguage | None = None
    agent_session_id: UUID | None = None
    start_date: date | None = None
    end_date: date | None = None
    selected_poi_ids: list[NonEmptyStr] | None = Field(default=None, max_length=20)

    @field_validator("request_text", "requested_destination")
    @classmethod
    def validate_non_blank_fields(cls, value: str | None, info) -> str | None:
        if value is not None:
            validate_non_blank(value, info.field_name)
        return value

    @model_validator(mode="after")
    def validate_selected_destination(self) -> Self:
        validate_selected_dates(self.start_date, self.end_date)
        if self.request_text is None and self.profile_input is None:
            raise ValueError("At least one of request_text or profile_input must be provided")
        if self.profile_input is not None and self.start_date is not None:
            for field in ("start_date", "end_date"):
                structured_date = getattr(self.profile_input, field)
                if structured_date is not None and structured_date != getattr(self, field):
                    raise ValueError("Calendar dates conflict with profile_input dates")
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
    start_date: date | None = None
    end_date: date | None = None
    clarification_answers: list[ClarificationAnswer] = Field(default_factory=list, max_length=3)
    selected_poi_ids: list[NonEmptyStr] | None = Field(default=None, max_length=20)

    @field_validator("request_text", "title")
    @classmethod
    def validate_optional_text_fields(cls, value: str | None, info) -> str | None:
        if value is not None:
            validate_non_blank(value, info.field_name)
        return value

    @model_validator(mode="after")
    def validate_update_payload(self) -> Self:
        validate_selected_dates(self.start_date, self.end_date)
        if self.start_date is not None and self.profile is not None:
            raise ValueError(
                "Selected dates apply to request_text updates, not direct profile updates"
            )
        if (
            self.request_text is None
            and self.profile is None
            and not self.clarification_answers
            and self.selected_poi_ids is None
        ):
            raise ValueError("At least one of request_text or profile must be provided")
        return self
