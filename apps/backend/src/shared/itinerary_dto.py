from datetime import date, datetime, time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.shared.destination_dto import DestinationId
from src.shared.memory_dto import PlanningMemoryReference
from src.shared.trip_profile_dto import ClarificationQuestion, TripProfile, validate_non_blank
from src.shared.weather_dto import DayWeatherDTO, DayWeatherStatus

RuleSeverity = Literal["error", "warning"]
ValidationStatus = Literal["valid", "invalid", "warning"]
TravelMode = Literal["foot-walking", "driving-car"]
SlotRole = Literal[
    "activity",
    "meal",
    "lodging_checkin",
    "lodging_luggage_dropoff",
    "lodging_departure",
    "lodging_return",
    "lodging_checkout",
]
LODGING_ROLES = frozenset(
    {
        "lodging_checkin",
        "lodging_luggage_dropoff",
        "lodging_departure",
        "lodging_return",
        "lodging_checkout",
    }
)


class Violation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    rule: str = Field(min_length=1)
    severity: RuleSeverity
    slot_ref: str | None = None
    message: str = Field(min_length=1)
    suggestion: str | None = None

    @field_validator("rule", "message")
    @classmethod
    def validate_required_text(cls, value: str, info) -> str:
        return validate_non_blank(value, info.field_name)


class SlotDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    slot_role: SlotRole | None = None

    slot_id: str
    poi_id: str
    poi_name: str | None = None
    destination_id: str
    start_time: time
    end_time: time
    travel_minutes_from_prev: int | None = Field(default=0, ge=0)
    travel_status: Literal["verified", "unverified"] = "verified"
    travel_mode: TravelMode | None = None
    walking_distance_m_from_prev: int | None = Field(default=None, ge=0)
    travel_distance_m_from_prev: int | None = Field(default=None, ge=0)
    cost_vnd: int | None = Field(default=None, ge=0)
    cost_source: str | None = None
    price_status: Literal["verified", "unverified"] = "verified"
    is_outdoor: bool = False
    opening_hours: str | None = None
    opening_hours_status: Literal["verified", "unverified"] = "verified"
    note: str | None = None

    @model_validator(mode="after")
    def validate_travel_status(self) -> "SlotDTO":
        if self.travel_minutes_from_prev is None and self.travel_status == "verified":
            raise ValueError("travel_minutes_from_prev=None requires travel_status='unverified'")
        return self


class DayPlanDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    day_number: int = Field(ge=1)
    date: date
    slots: tuple[SlotDTO, ...]
    weather: DayWeatherDTO | None = None


class ItineraryDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: str | None = None
    destination_id: str
    days: tuple[DayPlanDTO, ...]


class ValidationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    total_cost_vnd: int = Field(ge=0)
    has_incomplete_budget: bool
    total_activity_minutes: dict[int, int]
    total_walking_distance_m: dict[int, int]
    unverified_walking_legs: int = Field(ge=0)


class ValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    is_valid: bool
    status: ValidationStatus
    violations: tuple[Violation, ...]
    summary: ValidationSummary


class CreateItineraryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    expected_version: int = Field(ge=1, strict=True)
    session_constraint_ids: tuple[UUID, ...] = Field(default_factory=tuple, max_length=20)
    excluded_memory_ids: tuple[UUID, ...] = Field(default_factory=tuple)


class PlannerMemoryContext(BaseModel):
    """Owner-visible application summary; contains no raw memory or health data."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    effective_pace: Literal["relaxed", "moderate", "packed"] | None = None
    pace_source: Literal["trip", "memory", "session", "unset"] = "unset"
    max_activity_minutes_per_day: int | None = Field(default=None, ge=0)
    max_walking_distance_m_per_day: int | None = Field(default=None, ge=0)
    remembered_walking_limit_m_per_day: float | None = Field(default=None, gt=0)
    applied_memory_count: int = Field(default=0, ge=0)
    applied_memories: tuple[PlanningMemoryReference, ...] = ()
    overridden_memories: tuple[PlanningMemoryReference, ...] = ()
    session_constraint_count: int = Field(default=0, ge=0)
    excluded_candidate_count: int = Field(default=0, ge=0)
    deprioritized_candidate_count: int = Field(default=0, ge=0)
    requires_preference_confirmation: bool = False
    has_unverified_constraints: bool = False


class ItineraryResponse(BaseModel):
    """Planner output for mobile; never carries user_id or raw trip state."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    run_id: UUID
    destination_id: DestinationId
    version: int = Field(ge=1)
    status: Literal["planned", "draft"] = "planned"
    validation_status: ValidationStatus
    planner_rounds: int = Field(ge=1)
    weather_status: dict[date, Literal["available", "unavailable"]]
    daily_weather: dict[date, DayWeatherDTO] = Field(default_factory=dict)
    itinerary: ItineraryDTO
    validation: ValidationResult
    review_round: int = Field(default=0, ge=0, le=2)
    review_complete: bool = False
    requires_user_attention: bool = True
    has_high_findings: bool = False
    planning_profile: TripProfile | None = None
    memory_context: PlannerMemoryContext | None = None


RunStepName = Literal[
    "gather_facts", "draft_itinerary", "enrich_slots", "validate_draft", "review_draft"
]
RunStepState = Literal["pending", "running", "completed", "failed"]
ItineraryRunState = Literal["running", "needs_clarification", "completed", "failed", "cancelled"]


class ItineraryRunStepStatus(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    step: RunStepName
    status: RunStepState
    round: int = Field(ge=0, le=4)
    updated_at: datetime


class ItineraryRunStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_version: int | None = Field(default=None, ge=1)

    run_id: UUID
    trip_id: UUID
    destination_id: DestinationId
    status: ItineraryRunState
    current_step: RunStepName | None = None
    round: int = Field(default=1, ge=0, le=4)
    review_round: int = Field(default=0, ge=0, le=2)
    steps: tuple[ItineraryRunStepStatus, ...]
    result: ItineraryResponse | None = None
    clarification_questions: tuple[ClarificationQuestion, ...] = ()
    error_detail: str | None = None
    updated_at: datetime


ProgressStage = Literal[
    "gather_facts",
    "draft_itinerary",
    "enrich_slots",
    "validate_draft",
    "completed",
]
ProgressStatus = Literal["running", "completed", "warning", "failed"]


class ItineraryProgressEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    stage: ProgressStage
    round: int = Field(ge=0, le=4)
    status: ProgressStatus
    destination_id: str
    message: str | None = None


SlotResponse = SlotDTO
ViolationResponse = Violation
ValidationViolation = Violation
__all__ = [
    "CreateItineraryRequest",
    "DayPlanDTO",
    "DayWeatherDTO",
    "DayWeatherStatus",
    "ItineraryDTO",
    "ItineraryProgressEvent",
    "ItineraryResponse",
    "ItineraryRunState",
    "ItineraryRunStatusResponse",
    "ItineraryRunStepStatus",
    "PlannerMemoryContext",
    "ProgressStage",
    "ProgressStatus",
    "RuleSeverity",
    "RunStepName",
    "RunStepState",
    "SlotDTO",
    "SlotResponse",
    "TravelMode",
    "ValidationResult",
    "ValidationStatus",
    "ValidationSummary",
    "ValidationViolation",
    "Violation",
    "ViolationResponse",
]
