"""Read-only UC-01 destination suggestions API contract."""

from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from src.shared.destination_dto import DestinationId

SuggestionStatus = Literal[
    "available", "none", "needs_clarification", "unsupported", "temporarily_unavailable"
]


class CreateTripSuggestionsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    expected_version: int = Field(ge=1, strict=True)


class TripSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    poi_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    reason: str = Field(min_length=1, max_length=240)
    source_url: HttpUrl | None = None


class TripSuggestionsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    run_id: UUID
    profile_version: int = Field(ge=1, strict=True)
    destination_id: DestinationId | None
    status: SuggestionStatus
    message: str = Field(min_length=1)
    items: list[TripSuggestion] = Field(max_length=3)

    @model_validator(mode="after")
    def consistent_items(self) -> Self:
        if (self.status == "available") != bool(self.items):
            raise ValueError("Only available responses contain suggestions")
        if len({item.poi_id for item in self.items}) != len(self.items):
            raise ValueError("Duplicate suggestion POI ID")
        return self
