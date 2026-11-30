from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator

from src.agentic.tools.retrieve_knowledge.contract import PoiId
from src.shared.destination_dto import DestinationId
from src.shared.memory_dto import MemoryProposalResultResponse

Language = Literal["vi", "en"]
NarrationMode = Literal["short", "detailed"]
NarrationStatus = Literal[
    "completed",
    "insufficient_evidence",
    "provider_unavailable",
    "generation_failed",
    "needs_clarification",
]
NarrationStage = Literal["resolving", "retrieving", "generating", "checking_citation", "responding"]


class NarrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destination_id: DestinationId
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    poi_id: PoiId | None = None
    agent_session_id: UUID | None = None
    language: Literal["auto", "vi", "en"] = "auto"
    preferred_language: Language = "vi"
    poi_ids: tuple[PoiId, ...] = Field(default=(), max_length=3)
    intent: Literal["auto", "knowledge"] = "auto"
    client_turn_id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{8,64}$")] | None = None
    mode: NarrationMode = "short"

    @model_validator(mode="after")
    def validate_scope(self) -> "NarrationRequest":
        if self.poi_id and self.poi_ids and self.poi_ids != (self.poi_id,):
            raise ValueError("Use one POI scope representation")
        return self


class NarrationPoiOption(BaseModel):
    poi_id: PoiId
    title: str


class CitationResponse(BaseModel):
    chunk_id: str
    doc_id: str
    section: str
    source_url: HttpUrl | None
    quote: str
    source_type: Annotated[str, StringConstraints(pattern=r"^knowledge$")] = Field(
        default="knowledge", json_schema_extra={"enum": ["knowledge"]}
    )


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
    poi_ids: tuple[PoiId, ...] = ()
    clarification_options: tuple[NarrationPoiOption, ...] = ()
    suggested_destination_id: DestinationId | None = None


class NarrationRunResponse(BaseModel):
    run_id: UUID
    destination_id: DestinationId
    status: Literal["running", "completed", "failed", "cancelled"]
    current_stage: NarrationStage | None = None
    progress: tuple[NarrationProgress, ...] = ()
    result: NarrationResponse | None = None
    memory_suggestion: MemoryProposalResultResponse | None = None
