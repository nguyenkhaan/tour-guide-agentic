from datetime import date
from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.api.dtos.destination import DestinationId
from src.services.destination_registry import DestinationRegistry

TripRoute = Literal["plan", "ask_user", "unsupported"]
TripPace = Literal["relaxed", "moderate", "packed"]
TripLanguage = Literal["vi", "en"]
BudgetCategory = Literal["stay", "food", "tickets", "transport"]
InterestCategory = Literal[
    "history",
    "food",
    "nature",
    "craft",
    "nightlife",
    "beach",
    "photography",
    "cafe",
    "wellness",
    "family",
]
NonEmptyStr = Annotated[str, Field(min_length=1)]

MAX_TRIP_DAYS = 5
MAX_TRAVELERS = 6


@lru_cache(maxsize=1)
def get_enabled_destination_ids() -> frozenset[str]:
    registry = DestinationRegistry()
    return frozenset(item.destination_id for item in registry.catalog())


def validate_non_blank(value: str, field_name: str) -> str:
    if not value.strip():
        raise ValueError(f"{field_name} must not be blank")
    return value


class Travelers(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    adults: int = Field(ge=1, le=MAX_TRAVELERS, strict=True)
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

    @model_validator(mode="after")
    def validate_group_size(self) -> Self:
        total_travelers = self.adults + len(self.children)
        if total_travelers < 1 or total_travelers > MAX_TRAVELERS:
            raise ValueError(
                f"Total travelers must be between 1 and {MAX_TRAVELERS} (got {total_travelers})"
            )
        return self


class BudgetVnd(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    total: int | None = Field(default=None, ge=0, strict=True)
    includes: list[BudgetCategory] = Field(default_factory=list)


class TripProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: DestinationId | None = None
    requested_destination: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    stated_duration_days: int | None = Field(default=None, ge=1, strict=True)
    travelers: Travelers | None = None
    budget_vnd: BudgetVnd = Field(default_factory=BudgetVnd)
    interests: list[InterestCategory] = Field(default_factory=list)
    pace: TripPace | None = None
    language: TripLanguage = "vi"
    hard_constraints: list[NonEmptyStr] = Field(default_factory=list)
    missing_info: list[NonEmptyStr] = Field(default_factory=list)
    route: TripRoute

    @field_validator("requested_destination")
    @classmethod
    def validate_requested_destination(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "requested_destination")
        return value

    @field_validator("hard_constraints", "missing_info")
    @classmethod
    def validate_string_items(cls, values: list[str], info) -> list[str]:
        for item in values:
            validate_non_blank(item, info.field_name)
        return values

    @model_validator(mode="after")
    def validate_profile_invariants(self) -> Self:
        enabled_destinations = get_enabled_destination_ids()

        if self.destination_id is not None and self.destination_id not in enabled_destinations:
            raise ValueError(f"Unsupported or disabled destination_id: {self.destination_id}")

        if self.stated_duration_days is not None and self.stated_duration_days > MAX_TRIP_DAYS:
            raise ValueError(
                f"Trip duration must not exceed {MAX_TRIP_DAYS} days (got {self.stated_duration_days})"
            )

        if self.start_date is not None and self.end_date is not None:
            if self.end_date < self.start_date:
                raise ValueError("end_date must not be earlier than start_date")
            duration_days = (self.end_date - self.start_date).days + 1
            if duration_days > MAX_TRIP_DAYS:
                raise ValueError(
                    f"Trip duration must be between 1 and {MAX_TRIP_DAYS} days inclusive (got {duration_days})"
                )
            if (
                self.stated_duration_days is not None
                and self.stated_duration_days != duration_days
            ):
                if self.route == "plan":
                    raise ValueError(
                        "Conflicting stated_duration_days and start_date/end_date cannot use route=plan"
                    )
                if "duration_conflict" not in self.missing_info and "dates" not in self.missing_info:
                    raise ValueError(
                        "Conflicting stated_duration_days and start_date/end_date must be recorded in missing_info"
                    )

        if self.route == "plan":
            if self.destination_id is None:
                raise ValueError("route=plan requires an enabled destination_id")
            if self.start_date is None or self.end_date is None:
                raise ValueError("route=plan requires both start_date and end_date")
            if self.travelers is None:
                raise ValueError("route=plan requires travelers")
            if self.budget_vnd.total is None:
                raise ValueError("route=plan requires budget_vnd.total")
            if self.missing_info:
                raise ValueError("route=plan requires missing_info to be empty")

        elif self.route == "ask_user":
            if not self.missing_info:
                raise ValueError("route=ask_user requires non-empty missing_info")

        elif self.route == "unsupported":
            if self.destination_id is not None:
                raise ValueError("route=unsupported requires destination_id to be null")
            if self.requested_destination is None:
                raise ValueError("route=unsupported requires requested_destination")

        return self
