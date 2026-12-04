from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.shared.itinerary_dto import ItineraryDTO, ValidationResult

IncidentType = Literal["heavy_rain", "poi_closed", "delay", "fatigue", "other"]
SlotId = Annotated[str, Field(min_length=1, max_length=128)]


class ReportIncidentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    expected_version: int = Field(ge=1, strict=True)
    incident_type: IncidentType
    affected_slot_ids: list[SlotId] = Field(min_length=1, max_length=100)

    @field_validator("affected_slot_ids")
    @classmethod
    def unique_slots(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values):
            raise ValueError("Affected slot IDs must be unique")
        return values


class ChooseIncidentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    decision_id: UUID
    option_id: UUID
    expected_version: int = Field(ge=1, strict=True)


class IncidentOption(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    option_id: UUID
    itinerary: ItineraryDTO
    validation: ValidationResult
    cost_delta_vnd: int | None
    requires_booking_change: bool
    weather_status: dict[date, Literal["available", "unavailable"]] = Field(default_factory=dict)


class IncidentDecisionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    state_version: int = Field(ge=1)
    status: Literal["awaiting_user", "no_pending"]
    decision_id: UUID | None = None
    incident_type: IncidentType | None = None
    scope: str | None = None
    affected_slot_ids: list[str] = Field(default_factory=list)
    options: list[IncidentOption] = Field(default_factory=list, max_length=3)
