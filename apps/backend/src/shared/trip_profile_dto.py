from datetime import date
from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.shared.destination_dto import DestinationId

TripRoute = Literal["plan", "ask_user", "unsupported"]
TripPace = Literal["relaxed", "moderate", "packed"]
TripLanguage = Literal["vi", "en"]
TransportMode = Literal["motorbike", "car", "bus", "walking"]
BudgetCategory = Literal["stay", "food", "tickets", "transport"]
LodgingMode = Literal["none", "auto", "selected"]
ClarificationField = Literal[
    "destination",
    "dates",
    "travelers",
    "budget",
    "child_height_cm",
    "accommodation",
    "preferences",
    "legacy",
]
ClarificationAnswerType = Literal["text", "date", "integer"]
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


class ClarificationQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    question_id: NonEmptyStr
    field: ClarificationField
    prompt: NonEmptyStr
    answer_type: ClarificationAnswerType
    required: bool = True
    traveler_index: int | None = Field(default=None, ge=0, strict=True)
    min_value: int | None = Field(default=None, strict=True)
    max_value: int | None = Field(default=None, strict=True)
    suggested_options: list[str] = Field(default_factory=list)
    allow_custom_input: bool = True

    @model_validator(mode="after")
    def validate_question_bounds(self) -> Self:
        if self.field == "child_height_cm" and self.traveler_index is None:
            raise ValueError("child_height_cm questions require traveler_index")
        if self.field != "child_height_cm" and self.traveler_index is not None:
            raise ValueError("traveler_index is only valid for child_height_cm")
        if self.min_value is not None and self.max_value is not None:
            if self.min_value > self.max_value:
                raise ValueError("min_value must not exceed max_value")
        return self


class ClarificationAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    question_id: NonEmptyStr
    value: str | int | float | bool | None


@lru_cache(maxsize=1)
def get_enabled_destination_ids() -> frozenset[str]:
    from src.services.destination_registry import DestinationRegistry

    registry = DestinationRegistry()
    return frozenset(item.destination_id for item in registry.catalog())


def validate_non_blank(value: str, field_name: str) -> str:
    if not value.strip():
        raise ValueError(f"{field_name} must not be blank")
    return value


class Travelers(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    adults: int = Field(ge=1, le=MAX_TRAVELERS, strict=True)
    children: list[Annotated[int, Field(ge=0, le=17, strict=True)]] = Field(default_factory=list)
    child_heights_cm: list[Annotated[int, Field(ge=30, le=250, strict=True)] | None] = Field(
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
        if self.child_heights_cm and len(self.child_heights_cm) != len(self.children):
            raise ValueError("child_heights_cm must match children when it is provided")
        return self


class BudgetVnd(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    total: int | None = Field(default=None, ge=0, strict=True)
    includes: list[BudgetCategory] = Field(default_factory=list)


class LodgingPreference(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: LodgingMode = "auto"
    accommodation_poi_id: NonEmptyStr | None = None
    drop_off_or_checkin_before_sightseeing: bool = True

    @model_validator(mode="after")
    def validate_selection(self) -> Self:
        if self.mode == "selected" and not self.accommodation_poi_id:
            raise ValueError("Selected lodging requires accommodation_poi_id")
        if self.accommodation_poi_id is not None:
            validate_non_blank(self.accommodation_poi_id, "accommodation_poi_id")
            if self.mode != "selected":
                raise ValueError("accommodation_poi_id requires selected lodging mode")
        return self


class TripProfileInput(BaseModel):
    """Structured fields collected by the mobile wizard; every field is optional."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    start_date: date | None = None
    end_date: date | None = None
    travelers: Travelers | None = None
    interests: list[InterestCategory] = Field(default_factory=list)
    pace: TripPace | None = None
    transport: TransportMode | None = None
    selected_poi_ids: list[NonEmptyStr] = Field(default_factory=list, max_length=20)
    lodging: LodgingPreference | None = None


class TripProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    lodging: LodgingPreference | None = None

    destination_id: DestinationId | None = None
    requested_destination: str | None = Field(default=None, max_length=255)
    start_date: date | None = None
    end_date: date | None = None
    travelers: Travelers | None = None
    budget_vnd: BudgetVnd = Field(default_factory=BudgetVnd)
    interests: list[InterestCategory] = Field(default_factory=list)
    pace: TripPace | None = None
    transport: TransportMode | None = None
    language: TripLanguage = "vi"
    hard_constraints: list[NonEmptyStr] = Field(default_factory=list)
    preferred_poi_ids: list[NonEmptyStr] = Field(default_factory=list, max_length=20)
    missing_info: list[NonEmptyStr] = Field(default_factory=list)
    route: TripRoute

    def planning_lodging(self) -> LodgingPreference:
        overnight = bool(self.start_date and self.end_date and self.end_date > self.start_date)
        return self.lodging or LodgingPreference(mode="auto" if overnight else "none")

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

        if self.start_date is not None and self.end_date is not None:
            if self.end_date < self.start_date:
                raise ValueError("end_date must not be earlier than start_date")
            duration_days = (self.end_date - self.start_date).days + 1
            if duration_days > MAX_TRIP_DAYS:
                raise ValueError(
                    f"Trip duration must be between 1 and {MAX_TRIP_DAYS} days inclusive (got {duration_days})"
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
