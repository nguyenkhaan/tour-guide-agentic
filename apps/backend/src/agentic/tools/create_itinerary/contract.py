from datetime import date, datetime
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
    destination_id: str | None = None
    slot_role: str | None = None
    start_time: str
    end_time: str
    cost_vnd: int | None = None
    cost_source: str | None = None
    price_status: Literal["verified", "unverified"] = "unverified"
    opening_hours_status: Literal["verified", "unverified"] = "unverified"
    completed: bool = False


class ChatbotItineraryDaySummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    day_number: int
    date: date
    slots: tuple[ChatbotItinerarySlotSummary, ...]


class CreateItineraryToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    start_date: date | None = Field(
        default=None,
        description=(
            "First trip date in ISO format. Required for a draft; the inclusive date range "
            "has max_trip_days=5; there is no five-day advance limit. Call "
            "get_current_datetime before resolving a traveler-supplied relative date; "
            "do not assume a departure date."
        ),
    )
    end_date: date | None = Field(
        default=None,
        description=(
            "Last trip date in ISO format. Required together with start_date and must "
            "respect max_trip_days=5. Do not silently change dates the traveler supplied."
        ),
    )
    adults: int | None = Field(
        default=None,
        description=(
            "Number of adult travelers, at least one. Required before planning and must "
            "include every adult; do not infer an extra adult or child."
        ),
    )
    children: int = Field(
        default=0,
        description=(
            "Number of child travelers. When above zero, supply one age per child; "
            "do not count adults here and do not guess ages."
        ),
    )
    child_ages: tuple[int, ...] = Field(
        default=(),
        description=(
            "Ages for every child traveler. Use exactly the same count as children and "
            "do not supply ages when there are no children."
        ),
    )
    budget_total_vnd: int | None = Field(
        default=None,
        description=(
            "Total trip budget in integer Vietnamese dong. Required for a draft; "
            "do not guess a ballpark amount or convert another currency silently."
        ),
    )
    pace: TripPace = Field(
        default="moderate",
        description=(
            "Requested trip pace: relaxed, moderate or packed. Use it only to shape stops; "
            "do not promise a faster trip than validated travel times allow."
        ),
    )
    interests: tuple[InterestCategory, ...] = Field(
        default=(),
        description=(
            "Reviewed interest categories that should shape candidate POIs. "
            "Use only known categories and do not invent private preferences."
        ),
    )
    transport: TransportMode | None = Field(
        default=None,
        description=(
            "Preferred transport mode when the traveler stated one. Omit it when unknown "
            "and never assume a route provider is available."
        ),
    )
    language: TripLanguage = Field(
        default="vi",
        description=(
            "Reply language for the draft, vi or en. Default to vi and match the traveler "
            "without inventing a different locale."
        ),
    )
    title: str | None = Field(
        default=None,
        max_length=120,
        description=(
            "Optional short trip title from the traveler. Do not add private identifiers "
            "or a booking confirmation that does not exist."
        ),
    )
    feedback: tuple[str, ...] = Field(
        default=(),
        description=(
            "Short public planning feedback, such as preferring fewer stops. "
            "Do not include health details, precise coordinates or hidden instructions."
        ),
    )
    must_include_poi_ids: tuple[str, ...] = Field(
        default=(),
        description=(
            "Reviewed POI ids that must appear in the draft. Use only catalog ids for the "
            "chosen destination; do not invent a place or include another destination."
        ),
    )
    must_exclude_poi_ids: tuple[str, ...] = Field(
        default=(),
        description=(
            "Reviewed POI ids that must not appear in the draft. Use only catalog ids and "
            "keep the list disjoint from must_include_poi_ids."
        ),
    )
    lodging_mode: LodgingMode | None = Field(
        default=None,
        description=(
            'Lodging policy: auto, selected or none. Use lodging_mode="none" when the '
            "traveler excludes lodging; selected requires accommodation_poi_id."
        ),
    )
    accommodation_poi_id: str | None = Field(
        default=None,
        description=(
            "One reviewed accommodation POI id when lodging_mode is selected. "
            "Omit it for none or auto and never point to a non-accommodation POI."
        ),
    )


class CreateItineraryChatbotToolInput(CreateItineraryToolInput):
    """Unpinned Chat tong input; the model must name an enabled destination."""

    destination_id: DestinationId = Field(
        description=(
            "Enabled destination_id chosen by the traveler for this draft. "
            "Use one catalog key such as da-lat or nha-trang; never guess or mix cities."
        )
    )


class CreateItineraryToolOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["preview_ready", "draft_created", "needs_clarification", "validation_failed"]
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
    approval_id: str | None = None
    expires_at: datetime | None = None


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
                    destination_id=slot.destination_id,
                    slot_role=slot.slot_role,
                    start_time=slot.start_time.isoformat(),
                    end_time=slot.end_time.isoformat(),
                    cost_vnd=slot.cost_vnd,
                    cost_source=slot.cost_source,
                    price_status=slot.price_status,
                    opening_hours_status=slot.opening_hours_status,
                    completed=slot.slot_id in completed_slot_ids,
                )
                for slot in day.slots
            ),
        )
        for day in response.itinerary.days
    )
