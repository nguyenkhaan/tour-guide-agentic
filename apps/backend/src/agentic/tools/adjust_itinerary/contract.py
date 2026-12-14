from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from src.agentic.runtime.context import DestinationId
from src.agentic.tools.create_itinerary.contract import ChatbotItineraryDaySummary
from src.shared.trip_profile_dto import LodgingMode


class AdjustItineraryToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    target_days: tuple[int, ...] = ()
    feedback: tuple[str, ...] = ()
    must_include_poi_ids: tuple[str, ...] = ()
    must_exclude_poi_ids: tuple[str, ...] = ()
    expected_version: int | None = None
    lodging_mode: LodgingMode | None = None
    accommodation_poi_id: str | None = None


class AdjustItineraryChatbotToolInput(AdjustItineraryToolInput):
    """Unpinned Chat tong input; the model must name the owned trip to revise."""

    trip_id: UUID


class AdjustItineraryToolOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["draft_adjusted", "needs_clarification", "conflict", "validation_failed"]
    destination_id: DestinationId | None
    trip_id: str | None = None
    version: int | None = None
    trip_status: Literal["draft"] | None = None
    preserved_completed_slots: bool = False
    missing_fields: tuple[str, ...] = ()
    issues: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    days: tuple[ChatbotItineraryDaySummary, ...] = ()
