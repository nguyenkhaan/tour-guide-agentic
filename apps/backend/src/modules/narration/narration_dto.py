from collections.abc import Iterable
from datetime import date, datetime
from typing import Annotated, Literal, TypedDict
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator

from src.agentic.tools.retrieve_knowledge.contract import PoiId
from src.shared.destination_dto import DestinationId
from src.shared.itinerary_dto import LODGING_ROLES, ItineraryDTO
from src.shared.memory_dto import MemoryProposalResultResponse

Language = Literal["vi", "en"]
NarrationMode = Literal["short", "detailed"]
NarrationOutcome = Literal["knowledge", "clarification", "out_of_scope"]
NarrationStatus = Literal[
    "completed",
    "insufficient_evidence",
    "provider_unavailable",
    "generation_failed",
    "needs_clarification",
    "unsupported",
]
NarrationStage = Literal[
    "resolving",
    "retrieving",
    "retrieving_preferences",
    "clarifying",
    "proposing_plan",
    "planning_itinerary",
    "reviewing_itinerary",
    "generating",
    "checking_citation",
    "responding",
]


class PlanProposalSpecDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_index: int = Field(ge=1, le=3)
    title: str | None = None
    destination_id: DestinationId
    destination_name: str
    start_date: date
    end_date: date
    adults: int
    children_ages: tuple[int, ...] = ()
    child_heights_cm: tuple[int | None, ...] = ()
    budget_total_vnd: int
    budget_includes: tuple[str, ...] = ()
    pace: str | None = None
    transport: str | None = None
    interests: tuple[str, ...] = ()
    preferred_poi_ids: tuple[str, ...] = ()
    lodging_mode: Literal["auto", "none", "selected"] | None = None
    accommodation_poi_id: str | None = None
    notes: str | None = None
    variation_focus: str | None = None
    defaulted_fields: tuple[str, ...] = ()
    overridden_fields: tuple[str, ...] = ()


class PlanProposalDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: UUID
    status: Literal["awaiting_approval", "approved", "cancelled", "superseded", "expired"]
    plan_count: int = Field(ge=1, le=3)
    plans: tuple[PlanProposalSpecDTO, ...] = Field(min_length=1, max_length=3)


class PlanBoardStopPreviewDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slot_id: str
    poi_name: str | None = None
    completed: bool = False


class _PlanBoardPreview(TypedDict):
    day_count: int | None
    stop_count: int | None
    preview_stops: tuple[PlanBoardStopPreviewDTO, ...]


def plan_board_preview(
    itinerary: ItineraryDTO | None, completed_slot_ids: Iterable[str] = ()
) -> _PlanBoardPreview:
    if itinerary is None:
        return {"day_count": None, "stop_count": None, "preview_stops": ()}
    stops = [
        slot for day in itinerary.days for slot in day.slots if slot.slot_role not in LODGING_ROLES
    ]
    completed = set(completed_slot_ids)
    return {
        "day_count": len(itinerary.days),
        "stop_count": len(stops),
        "preview_stops": tuple(
            PlanBoardStopPreviewDTO(
                slot_id=slot.slot_id,
                poi_name=slot.poi_name,
                completed=slot.slot_id in completed,
            )
            for slot in stops[:4]
        ),
    }


class PlanBoardCardDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trip_id: UUID
    title: str | None = None
    destination_id: DestinationId
    requested_destination: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: Literal["draft", "planned", "in_progress", "completed", "cancelled"]
    itinerary_confirmation: Literal["draft", "confirmed"] | None = None
    budget_total_vnd: int | None = None
    day_count: int | None = None
    stop_count: int | None = None
    preview_stops: tuple[PlanBoardStopPreviewDTO, ...] = ()
    created_at: datetime
    is_deleted: bool = False
    error_message: str | None = None
    validation_status: Literal["valid", "warning", "invalid"] | None = None
    review_complete: bool | None = None
    requires_user_attention: bool | None = None


class PlanProgressDTO(BaseModel):
    plan_index: int = Field(ge=1, le=3)
    plan_count: int = Field(ge=1, le=3)


ChatPlanJobStatus = Literal["running", "completed", "failed", "cancelled"]
ChatPlanJobItemStatus = Literal[
    "queued", "planning_itinerary", "reviewing_itinerary", "completed", "failed", "cancelled"
]


class ChatPlanJobItemDTO(BaseModel):
    plan_index: int = Field(ge=1, le=3)
    destination_id: DestinationId
    destination_name: str
    title: str
    status: ChatPlanJobItemStatus
    card: PlanBoardCardDTO | None = None
    error_message: str | None = None


class ChatPlanJobDTO(BaseModel):
    job_id: UUID
    agent_session_id: UUID
    proposal_id: UUID
    status: ChatPlanJobStatus
    plan_count: int = Field(ge=1, le=3)
    completed_count: int = Field(ge=0, le=3)
    failed_count: int = Field(ge=0, le=3)
    items: tuple[ChatPlanJobItemDTO, ...]
    created_plans: tuple[PlanBoardCardDTO, ...] = Field(default_factory=tuple)
    result_message_id: UUID | None = None
    summary_answer: str | None = None
    created_at: datetime
    updated_at: datetime


class ChatPlanJobListResponse(BaseModel):
    items: tuple[ChatPlanJobDTO, ...] = Field(default_factory=tuple)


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
    action: Literal["approve_plan", "cancel_plan"] | None = None
    proposal_id: UUID | None = None

    @model_validator(mode="after")
    def validate_scope(self) -> "NarrationRequest":
        if self.poi_id and self.poi_ids and self.poi_ids != (self.poi_id,):
            raise ValueError("Use one POI scope representation")
        if (self.action is None) != (self.proposal_id is None):
            raise ValueError("Plan action and proposal identifier must be supplied together")
        if self.action and (self.intent != "auto" or self.agent_session_id is None or self.poi_id):
            raise ValueError("Plan actions require a general chat session")
        return self


class NarrationPoiOption(BaseModel):
    poi_id: PoiId
    title: str


CitationSourceType = Literal["knowledge", "poi_catalog"]


class CitationResponse(BaseModel):
    chunk_id: str
    doc_id: str
    section: str
    source_url: HttpUrl | None
    quote: str
    source_type: CitationSourceType = "knowledge"
    evidence_id: str | None = None
    field: str | None = None
    source_id: str | None = None
    source_label: str | None = None
    verified_at: str | None = None


class NarrationProgress(BaseModel):
    stage: NarrationStage


class NarrationResponse(BaseModel):
    run_id: UUID
    destination_id: DestinationId
    language: Language
    status: NarrationStatus
    outcome: NarrationOutcome | None = None
    answer: str | None
    citations: tuple[CitationResponse, ...]
    insufficient_evidence: bool
    retryable: bool
    error_code: Literal["timeout"] | None = None
    progress: tuple[NarrationProgress, ...]
    persisted: bool | None = None
    poi_ids: tuple[PoiId, ...] = ()
    clarification_options: tuple[NarrationPoiOption, ...] = ()
    suggested_destination_id: DestinationId | None = None
    plan_proposal: PlanProposalDTO | None = None
    created_plans: tuple[PlanBoardCardDTO, ...] = Field(default_factory=tuple)
    plan_job: ChatPlanJobDTO | None = None


class NarrationRunResponse(BaseModel):
    run_id: UUID
    destination_id: DestinationId
    status: Literal["running", "completed", "failed", "cancelled"]
    current_stage: NarrationStage | None = None
    progress: tuple[NarrationProgress, ...] = ()
    result: NarrationResponse | None = None
    memory_suggestion: MemoryProposalResultResponse | None = None
    plan_proposal: PlanProposalDTO | None = None
    created_plans: tuple[PlanBoardCardDTO, ...] = Field(default_factory=tuple)
    plan_progress: PlanProgressDTO | None = None
    plan_job: ChatPlanJobDTO | None = None
