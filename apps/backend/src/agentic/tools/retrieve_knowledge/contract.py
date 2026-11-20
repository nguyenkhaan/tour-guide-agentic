from datetime import date
from typing import Annotated, Literal

from pydantic import Field, HttpUrl, StringConstraints

from src.agentic.tools.shared.contract import ToolPayload
from src.shared.destination_dto import DestinationId

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
PoiId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]+:poi:[a-zA-Z0-9_-]+$")]


class RetrieveKnowledgeArguments(ToolPayload):
    query: Annotated[NonEmptyText, Field(max_length=500)]
    poi_id: PoiId | None = None


class KnowledgeFilters(ToolPayload):
    destination_id: DestinationId
    poi_id: PoiId | None = None


class RetrieveKnowledgeRequest(RetrieveKnowledgeArguments, KnowledgeFilters):
    pass


class KnowledgeHit(ToolPayload):
    destination_id: DestinationId
    poi_id: PoiId | None = None
    chunk_id: NonEmptyText
    doc_id: NonEmptyText
    title: NonEmptyText
    section: NonEmptyText
    text: str = Field(min_length=1)
    lang: Literal["vi", "en"]
    source_id: NonEmptyText
    source_url: HttpUrl
    license: NonEmptyText
    retrieved_at: date
    source_start: int = Field(ge=0)
    source_end: int = Field(gt=0)
    collection_version: NonEmptyText
    score: float


class RetrieveKnowledgeOutput(ToolPayload):
    filters: KnowledgeFilters
    status: Literal["ok", "no_evidence"]
    retryable: bool
    hits: tuple[KnowledgeHit, ...] = Field(max_length=5)
