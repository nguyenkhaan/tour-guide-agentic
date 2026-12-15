"""A fully planned draft paused before any trip_states write."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from src.modules.trip.trip_dto import ReplanItineraryRequest
from src.shared.itinerary_dto import CreateItineraryRequest, ItineraryResponse
from src.shared.trip_state_dto import TripState


@dataclass(frozen=True, slots=True)
class StagedPlanPreview:
    user_id: str
    trip_id: UUID
    destination_id: str
    response: ItineraryResponse
    state: TripState
    expected_version: int
    is_new: bool
    title: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    body: CreateItineraryRequest | ReplanItineraryRequest | None = None
    previous_state: TripState | None = None


__all__ = ["StagedPlanPreview"]
