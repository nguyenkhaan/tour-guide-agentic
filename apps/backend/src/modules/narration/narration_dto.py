from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, HttpUrl, StringConstraints

from src.agentic.tools.retrieve_knowledge.contract import PoiId
from src.shared.destination_dto import DestinationId

Language = Literal["vi", "en"]
NarrationMode = Literal["short", "detailed"]
NarrationStatus = Literal["completed", "insufficient_evidence", "provider_unavailable"]
NarrationStage = Literal["retrieving", "generating", "checking_citation", "responding"]


class NarrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destination_id: DestinationId
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    poi_id: PoiId | None = None
    agent_session_id: UUID | None = None
    language: Language
    mode: NarrationMode = "short"


class CitationResponse(BaseModel):
    chunk_id: str
    doc_id: str
    section: str
    source_url: HttpUrl
    quote: str


class NarrationProgress(BaseModel):
    stage: NarrationStage


class NarrationResponse(BaseModel):
    run_id: UUID
    destination_id: DestinationId
    language: Language
    status: NarrationStatus
    answer: str | None
    citations: tuple[CitationResponse, ...]
    insufficient_evidence: bool
    retryable: bool
    progress: tuple[NarrationProgress, ...]
