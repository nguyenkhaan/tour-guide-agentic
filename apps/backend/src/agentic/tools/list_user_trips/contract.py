from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.agentic.runtime.context import DestinationId


class ListUserTripsInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: DestinationId | None = Field(
        default=None,
        description=(
            "Optional enabled destination_id used only to narrow the traveler's own trips. "
            "Omit it to inspect every active trip; never guess or reuse a foreign destination."
        ),
    )


class UserTripSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    title: str | None = None
    destination_id: DestinationId | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: str
    version: int = Field(ge=1)
    itinerary_confirmation: str | None = None
    day_count: int | None = Field(default=None, ge=0)
    stop_count: int | None = Field(default=None, ge=0)
    budget_total_vnd: int | None = Field(default=None, ge=0)


class ListUserTripsOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: str = "ok"
    items: tuple[UserTripSummary, ...] = ()
    count: int = Field(ge=0)
    destination_id: DestinationId | None = None


class GetUserTripDetailInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID = Field(
        description=(
            "Server-issued UUID of one own active trip returned by list_user_trips. "
            "Never invent a trip UUID and never query a trip that belongs to another traveler."
        )
    )
    destination_id: DestinationId | None = Field(
        default=None,
        description=(
            "Optional enabled destination_id that must match the owned trip. "
            "Do not supply a destination to probe trips outside the authenticated owner."
        ),
    )


class UserTripDetail(UserTripSummary):
    created_at: str | None = None
    updated_at: str | None = None
    itinerary: dict[str, object] | None = None
    validation_status: str | None = None
    completed_slot_ids: tuple[str, ...] = ()


class GetUserTripDetailOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: str = "ok"
    trip: UserTripDetail
