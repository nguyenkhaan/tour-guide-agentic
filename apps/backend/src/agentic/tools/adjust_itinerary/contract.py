from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.agentic.runtime.context import DestinationId
from src.agentic.tools.create_itinerary.contract import ChatbotItineraryDaySummary
from src.shared.trip_profile_dto import LodgingMode


class AdjustItineraryToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    target_days: tuple[int, ...] = Field(
        default=(),
        description=(
            "Numbered itinerary days to revise, 1 to 5. Leave empty to revise all days; "
            "a no-op change must not be claimed as a persisted revision."
        ),
    )
    feedback: tuple[str, ...] = Field(
        default=(),
        description=(
            "Short public adjustment feedback, such as fewer stops or indoor options. "
            "Do not include health details, precise coordinates or duration changes."
        ),
    )
    must_include_poi_ids: tuple[str, ...] = Field(
        default=(),
        description=(
            "Reviewed POI ids that must be present after the adjustment. "
            "Use only catalog ids from the trip destination and never guess a place."
        ),
    )
    must_exclude_poi_ids: tuple[str, ...] = Field(
        default=(),
        description=(
            "Reviewed POI ids to remove from the adjusted draft. "
            "Keep it disjoint from includes and never exclude a completed slot POI."
        ),
    )
    expected_version: int | None = Field(
        default=None,
        ge=1,
        description=(
            "Known trip version for optimistic conflict detection. Omit it when unknown; "
            "never guess a version or retry the same request after a conflict."
        ),
    )
    lodging_mode: LodgingMode | None = Field(
        default=None,
        description=(
            'Lodging policy to apply: auto, selected or none. Use lodging_mode="none" '
            "only when the traveler explicitly excludes lodging; otherwise omit it."
        ),
    )
    accommodation_poi_id: str | None = Field(
        default=None,
        description=(
            "One reviewed accommodation POI id when changing to selected lodging. "
            "Omit it for none or auto and never use a non-accommodation POI."
        ),
    )
    budget_total_vnd: int | None = Field(
        default=None,
        ge=1,
        description=(
            "New total trip budget in integer Vietnamese dong. Use it only when the traveler "
            "states a budget; never guess a ballpark price or convert currency silently."
        ),
    )


class AdjustItineraryChatbotToolInput(AdjustItineraryToolInput):
    """Unpinned Chat tong input; the model must name the owned trip to revise."""

    trip_id: UUID = Field(
        description=(
            "Server-issued UUID of one own active trip from list_user_trips. "
            "Never invent the trip id and never target another owner's trip."
        )
    )


class AdjustItineraryToolOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal[
        "preview_ready",
        "draft_adjusted",
        "needs_clarification",
        "conflict",
        "validation_failed",
    ]
    destination_id: DestinationId | None
    trip_id: str | None = None
    version: int | None = None
    trip_status: Literal["draft"] | None = None
    preserved_completed_slots: bool = False
    missing_fields: tuple[str, ...] = ()
    issues: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    days: tuple[ChatbotItineraryDaySummary, ...] = ()
    approval_id: str | None = None
    expires_at: datetime | None = None
