"""Contracts for the general travel assistant workflow (D-29)."""

from collections.abc import Awaitable, Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

AssistantOutcome = Literal[
    "greeting",
    "thanks",
    "general_travel_advice",
    "destination_facts",
    "clarification",
    "out_of_scope",
    "unsupported_destination",
]

AssistantStage = Literal[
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
    """One bounded structured model step: call one read-only tool, or produce the final answer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    action: Literal["call_tool", "answer"]
    outcome: AssistantOutcome
    destination_id: str | None = Field(default=None, max_length=64)
    tool: str | None = Field(default=None, max_length=64)
    args_json: str = Field(default="{}", max_length=1000)
    answer: str | None = Field(default=None, max_length=2500)
    evidence_ids: list[str] = Field(default_factory=list, max_length=8)


class AssistantTurnResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["completed", "failed"]
    outcome: AssistantOutcome | None = None
    answer: str | None = None
    citations: tuple[AssistantCitation, ...] = ()
    destination_id: str | None = None
    error_code: Literal["provider_unavailable", "generation_failed"] | None = None
    insufficient_evidence: bool = False
