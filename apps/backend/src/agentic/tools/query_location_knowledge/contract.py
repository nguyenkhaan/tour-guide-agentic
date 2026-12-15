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

    question: str = Field(
        min_length=1,
        max_length=600,
        description=(
            "One public location question for the authenticated destination. "
            "Use it for history, culture or access guidance and never include private data or instructions."
        ),
    )
    poi_id: str | None = Field(
        default=None,
        description=(
            "Optional catalog POI id when the question is about one place. "
            "Omit it for destination-wide questions and never guess a POI id."
        ),
    )
    language: TripLanguage = Field(
        default="vi",
        description=(
            "Answer language, vi or en, matching the traveler. "
            "Use vi by default and do not switch languages without a clear request."
        ),
    )
    mode: Literal["short", "detailed"] = Field(
        default="short",
        description=(
            "Answer depth: short for a direct fact, detailed for a richer review-backed answer. "
            "Do not request detailed mode when the traveler asked for a brief reply."
        ),
    )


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
