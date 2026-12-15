from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.agentic.runtime.context import DestinationId
from src.shared.trip_profile_dto import TripLanguage


class LocationCitationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    chunk_id: str
    doc_id: str
    section: str
    quote: str
    source_url: str | None = None


class QueryLocationKnowledgeInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    question: str = Field(min_length=1, max_length=600)
    poi_id: str | None = None
    language: TripLanguage = "vi"
    mode: Literal["short", "detailed"] = "short"


class QueryLocationKnowledgeChatbotInput(QueryLocationKnowledgeInput):
    """Unpinned Chat tong input; every retrieval is scoped to this destination."""

    destination_id: DestinationId


class QueryLocationKnowledgeOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["answered", "insufficient_evidence", "unavailable"]
    destination_id: DestinationId
    poi_id: str | None = None
    language: TripLanguage
    mode: Literal["short", "detailed"]
    answer: str
    citations: tuple[LocationCitationSummary, ...] = ()
    warnings: tuple[str, ...] = ()
    grounding_status: str = "unverified"
