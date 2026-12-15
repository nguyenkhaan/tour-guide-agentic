from typing import Literal

from src.agentic.tools.shared.contract import ToolPayload
from src.shared.destination_dto import DestinationId
from src.shared.itinerary_dto import ItineraryDTO, ValidationResult
from src.shared.trip_profile_dto import TripProfile


class GetTripContextArguments(ToolPayload):
    """Zero-argument schema so ownership and trip_id remain server-injected only."""


class TripContextOutput(ToolPayload):
    """Sanitized trip state snapshot without user_id or internal ownership metadata."""

    version: int | None = None
    destination_id: DestinationId
    profile: TripProfile
    itinerary: ItineraryDTO | None = None
    validation: ValidationResult | None = None
    itinerary_confirmation: Literal["none", "draft", "confirmed"] = "none"
    completed_slot_ids: tuple[str, ...] = ()
