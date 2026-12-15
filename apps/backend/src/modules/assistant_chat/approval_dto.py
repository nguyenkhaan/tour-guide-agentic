"""Public Chat tong approval and trip-selection contracts."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from src.modules.narration.narration_dto import PlanBoardCardDTO
from src.shared.destination_dto import DestinationId
from src.shared.memory_dto import MemoryItemResponse

ApprovalActionType = Literal["create_itinerary", "adjust_itinerary", "memory_save"]
ApprovalStatus = Literal["pending", "approved", "cancelled", "superseded", "expired", "conflict"]
TripSelectionStatus = Literal["active", "selected", "superseded", "expired"]
PriceStatus = Literal["verified", "unverified"]
OpeningHoursStatus = Literal["verified", "unverified"]


class _ApprovalDto(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ApprovalReferenceDTO(_ApprovalDto):
    destination_id: DestinationId | None = None
    trip_id: UUID | None = None
    expected_version: int | None = Field(default=None, ge=1)
    memory_proposal_id: UUID | None = None


class ApprovalItinerarySlotDTO(_ApprovalDto):
    slot_id: str = Field(min_length=1, max_length=100)
    poi_id: str | None = None
    poi_name: str | None = None
    destination_id: DestinationId | None = None
    start_time: str
    end_time: str
    cost_vnd: int | None = Field(default=None, ge=0)
    cost_source: str | None = None
    price_status: PriceStatus = "unverified"
    opening_hours_status: OpeningHoursStatus = "unverified"


class ApprovalItineraryDayDTO(_ApprovalDto):
    day_number: int = Field(ge=1)
    date: date
    slots: tuple[ApprovalItinerarySlotDTO, ...] = ()


class ApprovalCostsDTO(_ApprovalDto):
    total_cost_vnd: int | None = Field(default=None, ge=0)
    unverified_cost_vnd: int | None = Field(default=None, ge=0)
    has_incomplete_budget: bool = False
    has_unverified_cost: bool = False


class AdjustmentDiffItemDTO(_ApprovalDto):
    day_number: int | None = Field(default=None, ge=1)
    change: Literal["added", "removed", "changed", "budget"]
    slot_ref: str | None = None
    before: str | None = None
    after: str | None = None


class ItineraryApprovalPreviewDTO(_ApprovalDto):
    days: tuple[ApprovalItineraryDayDTO, ...] = ()
    costs: ApprovalCostsDTO = Field(default_factory=ApprovalCostsDTO)
    warnings: tuple[str, ...] = ()
    review_findings: tuple[str, ...] = ()


class AdjustmentApprovalPreviewDTO(_ApprovalDto):
    days: tuple[ApprovalItineraryDayDTO, ...] = ()
    diff: tuple[AdjustmentDiffItemDTO, ...] = ()
    costs: ApprovalCostsDTO = Field(default_factory=ApprovalCostsDTO)
    warnings: tuple[str, ...] = ()
    review_findings: tuple[str, ...] = ()


class MemoryApprovalPreviewDTO(_ApprovalDto):
    statement: str = Field(min_length=1, max_length=2000)
    requires_sensitive_consent: bool = False


class ApprovalRequestDTO(_ApprovalDto):
    approval_id: UUID
    action_type: ApprovalActionType
    status: ApprovalStatus
    title: str = Field(min_length=1, max_length=255)
    summary: str = Field(min_length=1, max_length=2000)
    references: ApprovalReferenceDTO = Field(default_factory=ApprovalReferenceDTO)
    itinerary_preview: ItineraryApprovalPreviewDTO | None = None
    adjustment_preview: AdjustmentApprovalPreviewDTO | None = None
    memory_preview: MemoryApprovalPreviewDTO | None = None
    expires_at: datetime


class TripSelectionItemDTO(_ApprovalDto):
    trip_id: UUID
    title: str | None = None
    destination_id: DestinationId | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: str


class TripSelectionDTO(_ApprovalDto):
    selection_id: UUID
    status: TripSelectionStatus
    selected_trip_id: UUID | None = None
    items: tuple[TripSelectionItemDTO, ...] = ()


class ConfirmAssistantApprovalRequest(_ApprovalDto):
    idempotency_key: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{8,64}$")]
    consent_to_sensitive_storage: bool = False


class CancelAssistantApprovalRequest(_ApprovalDto):
    """Cancellation carries no authority; the path and JWT own the decision."""


class SelectAssistantTripRequest(_ApprovalDto):
    trip_id: UUID


class AssistantApprovalDecisionResponse(_ApprovalDto):
    approval: ApprovalRequestDTO
    created_plans: tuple[PlanBoardCardDTO, ...] = ()
    memory_item: MemoryItemResponse | None = None
