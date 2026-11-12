from datetime import date, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.api.dtos.trip_profile import validate_non_blank

RuleSeverity = Literal["error", "warning"]
ValidationStatus = Literal["valid", "invalid", "warning"]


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

    slot_id: str
    poi_id: str
    destination_id: str
    start_time: time
    end_time: time
    travel_minutes_from_prev: int = Field(default=0, ge=0)
    walking_distance_m_from_prev: int | None = Field(default=None, ge=0)
    cost_vnd: int | None = Field(default=None, ge=0)
    cost_source: str | None = None
    price_status: Literal["verified", "unverified"] = "verified"
    is_outdoor: bool = False
    opening_hours: str | None = None
    opening_hours_status: Literal["verified", "unverified"] = "verified"
    note: str | None = None


class DayPlanDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    day_number: int = Field(ge=1)
    date: date
    slots: tuple[SlotDTO, ...]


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
