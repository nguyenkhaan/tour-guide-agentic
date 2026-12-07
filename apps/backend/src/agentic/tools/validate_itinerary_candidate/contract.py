from datetime import time

from pydantic import Field

from src.agentic.tools.shared.contract import ToolPayload
from src.shared.itinerary_dto import (
    SlotRole,
    TravelMode,
    ValidationStatus,
    ValidationSummary,
    Violation,
)


class CandidateStopInput(ToolPayload):
    slot_role: SlotRole | None = None
    slot_id: str | None = Field(default=None, min_length=1, max_length=100)
    poi_id: str = Field(min_length=1, max_length=120)
    start_time: time
    end_time: time
    note: str | None = Field(default=None, max_length=300)
    travel_mode: TravelMode | None = None


class CandidateDayInput(ToolPayload):
    day_number: int = Field(ge=1, le=30, strict=True)
    stops: tuple[CandidateStopInput, ...] = ()


class ValidateItineraryCandidateArguments(ToolPayload):
    """Candidate stops schema; user_id, destination_id, and trip_id remain server-injected."""

    days: tuple[CandidateDayInput, ...] = Field(min_length=1, max_length=30)


class CandidateValidationOutput(ToolPayload):
    is_valid: bool
    status: ValidationStatus
    violations: tuple[Violation, ...]
    summary: ValidationSummary
    preserved_completed_slots: bool
