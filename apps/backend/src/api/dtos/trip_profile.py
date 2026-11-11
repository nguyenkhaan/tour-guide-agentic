from datetime import date
from functools import lru_cache
from typing import Annotated, Literal, Self
from uuid import UUID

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
TripProfileStatus = Literal["draft", "clarifying", "ready_for_plan", "unsupported"]
NonEmptyStr = Annotated[str, Field(min_length=1)]

MAX_TRIP_DAYS = 5
MAX_TRAVELERS = 6
MAX_CLARIFICATION_QUESTIONS = 3


@lru_cache(maxsize=1)
def get_enabled_destination_ids() -> frozenset[str]:
    registry = DestinationRegistry()
    return frozenset(item.destination_id for item in registry.catalog())


def _validate_non_blank(value: str, field_name: str) -> str:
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
            _validate_non_blank(value, "mobility_notes")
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
            _validate_non_blank(value, "requested_destination")
        return value

    @field_validator("hard_constraints", "missing_info")
    @classmethod
    def validate_string_items(cls, values: list[str], info) -> list[str]:
        for item in values:
            _validate_non_blank(item, info.field_name)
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


class CreateTripProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request_text: NonEmptyStr
    requested_destination: str | None = None
    language: TripLanguage | None = None
    agent_session_id: UUID | None = None

    @field_validator("request_text", "requested_destination")
    @classmethod
    def validate_non_blank_fields(cls, value: str | None, info) -> str | None:
        if value is not None:
            _validate_non_blank(value, info.field_name)
        return value


class UpdateTripProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    expected_version: int = Field(ge=1, strict=True)
    request_text: NonEmptyStr | None = None
    profile: TripProfile | None = None
    agent_session_id: UUID | None = None

    @field_validator("request_text")
    @classmethod
    def validate_request_text(cls, value: str | None) -> str | None:
        if value is not None:
            _validate_non_blank(value, "request_text")
        return value

    @model_validator(mode="after")
    def validate_update_payload(self) -> Self:
        if self.request_text is None and self.profile is None:
            raise ValueError("At least one of request_text or profile must be provided")
        return self


class TripProfileResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    run_id: UUID
    agent_session_id: UUID | None = None
    destination_id: DestinationId | None = None
    status: TripProfileStatus
    version: int = Field(ge=1, strict=True)
    profile: TripProfile
    clarification_questions: list[NonEmptyStr] = Field(
        default_factory=list, max_length=MAX_CLARIFICATION_QUESTIONS
    )

    @field_validator("clarification_questions")
    @classmethod
    def validate_questions(cls, values: list[str]) -> list[str]:
        for question in values:
            _validate_non_blank(question, "clarification_questions")
        return values

    @model_validator(mode="after")
    def validate_response_consistency(self) -> Self:
        if self.destination_id != self.profile.destination_id:
            raise ValueError("destination_id must match profile.destination_id")

        if self.profile.route == "plan":
            if self.status != "ready_for_plan":
                raise ValueError("route=plan requires status=ready_for_plan")
            if self.clarification_questions:
                raise ValueError("route=plan must not include clarification_questions")
        elif self.profile.route == "ask_user":
            if self.status not in {"draft", "clarifying"}:
                raise ValueError("route=ask_user requires status in {'draft', 'clarifying'}")
            if not self.clarification_questions:
                raise ValueError("route=ask_user requires 1 to 3 clarification_questions")
        elif self.profile.route == "unsupported":
            if self.status != "unsupported":
                raise ValueError("route=unsupported requires status=unsupported")

        return self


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
    if (
        session_destination_id is not None
        and resolved_destination_id is not None
        and session_destination_id != resolved_destination_id
    ):
        raise ValueError("Agent session destination_id does not match resolved destination_id")
