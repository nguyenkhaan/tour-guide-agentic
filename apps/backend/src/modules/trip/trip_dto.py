from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.api.dtos.destination import DestinationId

TripStatus = Literal["draft", "planned", "in_progress", "completed", "cancelled"]
TripAlertSeverity = Literal["info", "warning", "critical"]
TripAlertStatus = Literal["open", "resolved", "dismissed"]
TripAlertClosingStatus = Literal["resolved", "dismissed"]
ApprovalAction = Literal["confirm", "cancel"]

DEFAULT_TRIP_LIST_LIMIT = 20
MAX_TRIP_LIST_LIMIT = 50


class ResolveTripAlertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: TripAlertClosingStatus


class TripResponse(BaseModel):
    """Trip metadata for mobile; never carries user_id or raw state_json."""

    model_config = ConfigDict(extra="forbid", frozen=True, from_attributes=True)

    trip_id: UUID
    destination_id: DestinationId | None
    requested_destination: str | None
    title: str | None
    start_date: date | None
    end_date: date | None
    status: TripStatus
    version: int = Field(ge=1)
    created_at: datetime
    updated_at: datetime
    expires_at: datetime


class TripListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[TripResponse]


class TripAlertResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, from_attributes=True)

    trip_alert_id: UUID
    trip_id: UUID
    destination_id: DestinationId
    alert_type: str
    severity: TripAlertSeverity
    message: str
    source_ref: str | None
    status: TripAlertStatus
    created_at: datetime
    resolved_at: datetime | None


class TripAlertListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[TripAlertResponse]


class TripSummaryResponse(BaseModel):
    """Derived snapshot; trip_states.state_json stays the source of truth."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    destination_id: DestinationId
    summary: str
    generated_from_version: int = Field(ge=1)
    current_version: int = Field(ge=1)
    is_stale: bool
    created_at: datetime
