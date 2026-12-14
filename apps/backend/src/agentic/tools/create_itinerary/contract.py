from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.agentic.runtime.context import DestinationId
from src.shared.itinerary_dto import ItineraryResponse
from src.shared.trip_profile_dto import (
    InterestCategory,
    LodgingMode,
    TransportMode,
    TripLanguage,
    TripPace,
)


class ChatbotItinerarySlotSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    slot_id: str
    poi_id: str | None = None
    poi_name: str | None = None
    slot_role: str | None = None
    start_time: str
    end_time: str
    completed: bool = False


class ChatbotItineraryDaySummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    day_number: int
    date: date
    slots: tuple[ChatbotItinerarySlotSummary, ...]


class CreateItineraryToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    start_date: date | None = None
    end_date: date | None = None
    adults: int | None = None
    children: int = 0
    child_ages: tuple[int, ...] = ()
    budget_total_vnd: int | None = None
    pace: TripPace = "moderate"
    interests: tuple[InterestCategory, ...] = ()
    transport: TransportMode | None = None
    language: TripLanguage = "vi"
    title: str | None = Field(default=None, max_length=120)
    feedback: tuple[str, ...] = ()
    must_include_poi_ids: tuple[str, ...] = ()
    must_exclude_poi_ids: tuple[str, ...] = ()
    lodging_mode: LodgingMode | None = None
    accommodation_poi_id: str | None = None


class CreateItineraryChatbotToolInput(CreateItineraryToolInput):
    """Unpinned Chat tong input; the model must name an enabled destination."""

    destination_id: DestinationId


class CreateItineraryToolOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["draft_created", "needs_clarification", "validation_failed"]
    destination_id: DestinationId
    trip_id: str | None = None
    version: int | None = None
    trip_status: Literal["draft"] | None = None
    validation_status: str | None = None
    review_status: str | None = None
    missing_fields: tuple[str, ...] = ()
    issues: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    days: tuple[ChatbotItineraryDaySummary, ...] = ()


def summarize_days(
    response: ItineraryResponse, *, completed_slot_ids: frozenset[str] = frozenset()
) -> tuple[ChatbotItineraryDaySummary, ...]:
    return tuple(
        ChatbotItineraryDaySummary(
            day_number=day.day_number,
            date=day.date,
            slots=tuple(
                ChatbotItinerarySlotSummary(
                    slot_id=slot.slot_id,
                    poi_id=slot.poi_id,
                    poi_name=slot.poi_name,
                    slot_role=slot.slot_role,
                    start_time=slot.start_time.isoformat(),
                    end_time=slot.end_time.isoformat(),
                    completed=slot.slot_id in completed_slot_ids,
                )
                for slot in day.slots
            ),
        )
        for day in response.itinerary.days
    )
