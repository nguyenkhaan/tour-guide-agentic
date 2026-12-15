"""Contracts for the read-only trip companion agent (D-27)."""

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from src.modules.trip.trip_dto import ItineraryUpdateIntent

CompanionStage = Literal[
    "preparing_preview",
    "retrieving_knowledge",
    "queued",
    "compacting",
    "reading_trip",
    "checking_weather",
    "checking_route",
    "looking_up_place",
    "searching_places",
    "writing",
]
CompanionToolName = Literal[
    "get_weather_forecast",
    "get_travel_time",
    "get_poi",
    "get_opening_hours",
    "search_poi",
    "retrieve_knowledge",
]
COMPANION_TOOL_NAMES: tuple[CompanionToolName, ...] = (
    "get_weather_forecast",
    "get_travel_time",
    "get_poi",
    "get_opening_hours",
    "search_poi",
    "retrieve_knowledge",
)
TOOL_STAGE: dict[CompanionToolName, CompanionStage] = {
    "retrieve_knowledge": "retrieving_knowledge",
    "get_weather_forecast": "checking_weather",
    "get_travel_time": "checking_route",
    "get_poi": "looking_up_place",
    "get_opening_hours": "looking_up_place",
    "search_poi": "searching_places",
}

StageSink = Callable[[CompanionStage, str | None], Awaitable[None]]


class CompanionStep(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    stage: CompanionStage
    label: str | None = Field(default=None, max_length=120)
    started_at: datetime


class OpenItineraryDay(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    type: Literal["open_itinerary_day"]
    day_number: int = Field(ge=1, le=5)


class OpenSlot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    type: Literal["open_slot"]
    slot_id: str = Field(min_length=1, max_length=64)


CompanionAction = Annotated[OpenItineraryDay | OpenSlot, Field(discriminator="type")]


class CompanionCitation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    evidence_id: str = Field(min_length=1, max_length=255)
    source_type: Literal["trip_context", "weather", "route", "poi", "knowledge"]
    section: str = Field(min_length=1, max_length=255)
    quote: str = Field(min_length=1, max_length=2000)
    source_url: HttpUrl | None = None


class CompanionActionDraft(BaseModel):
    """Flat action shape for strict JSON Schema providers; the server maps it to CompanionAction."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    type: Literal["open_itinerary_day", "open_slot"]
    day_number: int | None = None
    slot_id: str | None = Field(default=None, max_length=64)


class CompanionKnowledgeArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    poi_id: str = Field(min_length=1)


class CompanionDecision(BaseModel):
    """One structured model step: call one read-only tool, or answer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    scope: Literal[
        "greeting",
        "thanks",
        "trip_advice",
        "trip_qa",
        "place_knowledge",
        "replacement_knowledge",
        "clarification",
        "out_of_scope",
    ] = "trip_qa"
    update_intent: ItineraryUpdateIntent | None = None
    action: Literal["call_tool", "answer", "prepare_update"]
    tool: CompanionToolName | None = None
    args_json: str = Field(default="{}", max_length=1000)
    answer: str | None = Field(default=None, max_length=2000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=8)
    actions: list[CompanionActionDraft] = Field(default_factory=list, max_length=3)
