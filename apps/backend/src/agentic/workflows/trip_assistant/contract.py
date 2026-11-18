from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints
from typing_extensions import Annotated

TripAssistantLanguage = Literal["vi", "en"]
TripAssistantStatus = Literal["completed", "insufficient_evidence", "provider_unavailable"]
TripAssistantStage = Literal["loading_context", "retrieving", "generating", "responding"]


class TripAssistantInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    language: TripAssistantLanguage = "vi"


class TripAssistantCitation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    citation_id: str = Field(min_length=1, max_length=255)
    source_type: Literal["trip_context", "knowledge"]
    section: str = Field(min_length=1, max_length=255)
    quote: str = Field(min_length=1, max_length=2000)
    source_url: HttpUrl | None = None


class TripAssistantProgress(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    stage: TripAssistantStage


class TripAssistantOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: UUID
    answer: str | None = None
    status: TripAssistantStatus
    citations: tuple[TripAssistantCitation, ...] = ()
    retryable: bool = False
    progress: tuple[TripAssistantProgress, ...] = ()
