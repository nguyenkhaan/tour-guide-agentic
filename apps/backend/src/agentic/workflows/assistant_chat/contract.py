"""Contracts for the general travel assistant workflow (D-29)."""

from collections.abc import Awaitable, Callable
from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from src.modules.itinerary_proposal.itinerary_proposal_dto import ItineraryProposalResponse
from src.modules.trip.trip_dto import ItineraryUpdateIntent

AssistantOutcome = Literal[
    "planning",
    "itinerary_update",
    "greeting",
    "thanks",
    "general_travel_advice",
    "destination_facts",
    "trip_qa",
    "clarification",
    "out_of_scope",
    "unsupported_destination",
]

AssistantStage = Literal[
    "preparing_preview",
    "queued",
    "understanding",
    "searching_places",
    "looking_up_place",
    "checking_weather",
    "checking_route",
    "retrieving_knowledge",
    "checking_restrictions",
    "writing",
]

AssistantToolName = Literal[
    "search_poi",
    "get_poi",
    "get_opening_hours",
    "get_weather_forecast",
    "get_travel_time",
    "retrieve_knowledge",
    "check_restricted_area",
]

ASSISTANT_TOOL_NAMES: tuple[AssistantToolName, ...] = (
    "search_poi",
    "get_poi",
    "get_opening_hours",
    "get_weather_forecast",
    "get_travel_time",
    "retrieve_knowledge",
    "check_restricted_area",
)

TOOL_STAGE: dict[AssistantToolName, AssistantStage] = {
    "search_poi": "searching_places",
    "get_poi": "looking_up_place",
    "get_opening_hours": "looking_up_place",
    "get_weather_forecast": "checking_weather",
    "get_travel_time": "checking_route",
    "retrieve_knowledge": "retrieving_knowledge",
    "check_restricted_area": "checking_restrictions",
}

AssistantStageSink = Callable[[AssistantStage, str | None], Awaitable[None]]

NON_TOOL_OUTCOMES: frozenset[AssistantOutcome] = frozenset(
    {"greeting", "thanks", "out_of_scope", "unsupported_destination"}
)


class TripChoice(BaseModel):
    """Minimal summary item for owner trip selection (never includes itinerary details)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    title: str | None = None
    destination_id: str
    start_date: date | None = None
    end_date: date | None = None


class TripChoicePage(BaseModel):
    """Paginated owner trip choices bound to a single server-issued selection turn."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[TripChoice] = Field(default_factory=list)
    cursor: str | None = None
    selection_turn_id: UUID


class AssistantRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    content: str = Field(min_length=1, max_length=1000)
    language: Literal["auto", "vi", "en"] = "auto"
    client_turn_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("content must not be blank")
        return stripped


class AssistantCitation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    evidence_id: str = Field(min_length=1, max_length=255)
    source_type: Literal["knowledge", "poi_catalog", "weather", "route", "restriction"]
    section: str = Field(min_length=1, max_length=255)
    quote: str = Field(min_length=1, max_length=2000)
    source_url: HttpUrl | None = None
    source_id: str | None = Field(default=None, max_length=128)
    source_label: str | None = Field(default=None, max_length=255)
    verified_at: str | None = Field(default=None, max_length=64)
    field: str | None = Field(default=None, max_length=64)


class AssistantDecision(BaseModel):
    """One bounded structured model step: call one read-only tool, search trips, or answer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    update_intent: ItineraryUpdateIntent | None = None
    action: Literal["call_tool", "find_trips", "answer_place", "answer"]
    outcome: AssistantOutcome
    destination_id: str | None = Field(default=None, max_length=64)
    tool: str | None = Field(default=None, max_length=64)
    args_json: str = Field(default="{}", max_length=1000)
    trip_query: str | None = Field(default=None, max_length=120)
    # When the user names a trip by when it happens ("chuyến ngày mai"), the model puts that
    # date here (ISO, dd/mm, or today/tomorrow); the server resolves it and filters trips.
    trip_date: str | None = Field(default=None, max_length=32)
    answer: str | None = Field(default=None, max_length=2500)
    evidence_ids: list[str] = Field(default_factory=list, max_length=8)


class AssistantTurnResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["completed", "failed"]
    outcome: AssistantOutcome | None = None
    answer: str | None = None
    citations: tuple[AssistantCitation, ...] = ()
    destination_id: str | None = None
    trip_choices: TripChoicePage | None = None
    selected_trip: TripChoice | None = None
    error_code: Literal["provider_unavailable", "generation_failed"] | None = None
    insufficient_evidence: bool = False
    poi_ids: tuple[str, ...] = ()
    itinerary_proposal: ItineraryProposalResponse | None = None
    update_intent: ItineraryUpdateIntent | None = None
