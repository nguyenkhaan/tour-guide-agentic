from typing import Literal

from src.agentic.tools.shared.contract import ToolPayload
from src.api.dtos.destination import DestinationId
from src.api.dtos.itinerary import ItineraryDTO, ValidationResult
from src.api.dtos.trip_profile import TripProfile


class GetTripContextArguments(ToolPayload):
    """Zero-argument schema so ownership and trip_id remain server-injected only."""


class TripContextOutput(ToolPayload):
    """Sanitized trip state snapshot without user_id or internal ownership metadata."""

    destination_id: DestinationId
    profile: TripProfile
    itinerary: ItineraryDTO | None = None
    validation: ValidationResult | None = None
    itinerary_confirmation: Literal["none", "draft", "confirmed"] = "none"
    completed_slot_ids: tuple[str, ...] = ()
