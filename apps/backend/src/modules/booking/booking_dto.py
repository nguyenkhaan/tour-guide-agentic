"""Booking request/response DTOs; owner comes from the JWT, never from a body."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

BookingStatus = Literal["held", "confirmed", "cancelled"]
PriceChanged = Literal["none", "increased", "decreased"]


class SearchAvailabilityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # Mock booking exposes one synthetic stay per destination; the field is kept
    # so the contract can grow without breaking the generated client.
    service_type: Literal["stay"] = "stay"


class BookingOptionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    option_id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=255)
    price_vnd: int = Field(ge=0)
    cancellation_policy: str = Field(min_length=1, max_length=255)


class SearchAvailabilityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    destination_id: str
    items: list[BookingOptionResponse]
    budget_remaining_vnd: int | None = Field(default=None, ge=0)
    total_planned_cost_vnd: int | None = Field(default=None, ge=0)


class HoldBookingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    option_id: str = Field(min_length=1, max_length=128)
    idempotency_key: str = Field(min_length=1, max_length=128)


class HoldBookingResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    destination_id: str
    hold_id: str = Field(min_length=1, max_length=128)
    option_id: str = Field(min_length=1, max_length=128)
    price_vnd: int = Field(ge=0)
    cancellation_policy: str = Field(min_length=1, max_length=255)
    total_planned_cost_vnd: int = Field(ge=0)
    budget_remaining_vnd: int | None = Field(default=None, ge=0)
    over_budget: bool
    price_changed: PriceChanged
    expires_at: datetime


class IssueApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    action: Literal["confirm", "cancel"]
    hold_id: str | None = Field(default=None, min_length=1, max_length=128)
    booking_id: str | None = Field(default=None, min_length=1, max_length=128)
    displayed_price_vnd: int = Field(ge=0)
    displayed_total_planned_cost_vnd: int | None = Field(default=None, ge=0)
    idempotency_key: str = Field(min_length=1, max_length=128)


class ApprovalResponse(BaseModel):
    """The approval_id is the short-lived single-use token; it is only issued
    after this explicit request from the authenticated owner."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    approval_id: UUID
    action: Literal["confirm", "cancel"]
    hold_id: str | None
    booking_id: str | None
    displayed_price_vnd: int = Field(ge=0)
    displayed_total_planned_cost_vnd: int | None = Field(default=None, ge=0)
    expires_at: datetime


class RefreshHoldRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    hold_id: str = Field(min_length=1, max_length=128)


class ReleaseHoldRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    hold_id: str = Field(min_length=1, max_length=128)


class ReleaseHoldResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    destination_id: str
    hold_id: str = Field(min_length=1, max_length=128)
    released: bool = True


class ConfirmBookingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    hold_id: str = Field(min_length=1, max_length=128)
    approval_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=128)


class CancelBookingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    booking_id: str = Field(min_length=1, max_length=128)
    approval_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=128)


class BookingRecordResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    destination_id: str
    booking_id: str = Field(min_length=1, max_length=128)
    hold_id: str = Field(min_length=1, max_length=128)
    status: BookingStatus
    price_vnd: int = Field(ge=0)
    total_planned_cost_vnd: int = Field(ge=0)
    budget_remaining_vnd: int | None = Field(default=None, ge=0)
    over_budget: bool


class BookingHistoryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    destination_id: str
    items: list[BookingRecordResponse]
