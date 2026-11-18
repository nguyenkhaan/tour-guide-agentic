"""Agent-facing booking tool contracts; the model never sees approval fields."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.agentic.tools.shared.contract import ToolPayload


class SearchAvailabilityArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    service_type: Literal["stay"] = "stay"


class HoldBookingArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    option_id: str = Field(min_length=1, max_length=128)
    idempotency_key: str = Field(min_length=1, max_length=128)


class ConfirmBookingArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    hold_id: str = Field(min_length=1, max_length=128)
    idempotency_key: str = Field(min_length=1, max_length=128)


class CancelBookingArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    booking_id: str = Field(min_length=1, max_length=128)
    idempotency_key: str = Field(min_length=1, max_length=128)


class BookingOptionOutput(ToolPayload):
    option_id: str
    name: str
    price_vnd: int = Field(ge=0)
    cancellation_policy: str


class SearchAvailabilityOutput(ToolPayload):
    destination_id: str
    items: tuple[BookingOptionOutput, ...]


class HoldBookingOutput(ToolPayload):
    destination_id: str
    hold_id: str
    option_id: str
    price_vnd: int = Field(ge=0)
    cancellation_policy: str
    over_budget: bool
    expires_at: datetime
    status: Literal["held"]


class ConfirmBookingOutput(ToolPayload):
    destination_id: str
    booking_id: str
    hold_id: str
    price_vnd: int = Field(ge=0)
    status: Literal["confirmed"]
    synthetic: Literal[True]


class CancelBookingOutput(ToolPayload):
    destination_id: str
    booking_id: str
    price_vnd: int = Field(ge=0)
    status: Literal["cancelled"]
    synthetic: Literal[True]
