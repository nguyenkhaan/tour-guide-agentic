from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.api.dtos.destination import DestinationId
from src.api.dtos.trip_profile import (
    BudgetVnd,
    InterestCategory,
    NonEmptyStr,
    TripLanguage,
    TripPace,
    validate_non_blank,
)


class ExtractedTravelers(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    adults: int | None = Field(default=None, ge=0, strict=True)
    children: list[Annotated[int, Field(ge=0, le=17, strict=True)]] = Field(
        default_factory=list
    )
    mobility_notes: str | None = None

    @field_validator("mobility_notes")
    @classmethod
    def validate_mobility_notes(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "mobility_notes")
        return value


class TripProfileExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: DestinationId | None = None
    requested_destination: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    stated_duration_days: int | None = Field(default=None, ge=1, strict=True)
    travelers: ExtractedTravelers | None = None
    budget_vnd: BudgetVnd = Field(default_factory=BudgetVnd)
    interests: list[InterestCategory] = Field(default_factory=list)
    pace: TripPace | None = None
    language: TripLanguage | None = None
    hard_constraints: list[NonEmptyStr] = Field(default_factory=list)

    @field_validator("requested_destination")
    @classmethod
    def validate_requested_destination(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "requested_destination")
        return value
