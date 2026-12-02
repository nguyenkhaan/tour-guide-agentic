"""UC-07 public contracts; ownership, provenance and writes remain server-owned."""

import re
from datetime import date, timedelta
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
    model_validator,
)

from src.shared.destination_dto import DestinationId
from src.shared.trip_profile_dto import TripPace

MemoryScope = Literal["global", "destination"]
MemoryKind = Literal[
    "dietary_allergy", "food_preference", "pace", "mobility", "visited_poi", "general_note"
]
MemorySensitivity = Literal["normal", "sensitive"]
PlanningMemoryStatus = Literal[
    "eligible",
    "trip_override",
    "trip_preference",
    "destination_preference",
    "needs_confirmation",
    "unverified",
]
NORMAL_MEMORY_RETENTION_DAYS = 90
SENSITIVE_MEMORY_RETENTION_DAYS = 30

_COORDINATE_PAIR = re.compile(
    r"(?<![\w.])[+-]?\d{1,2}\.\d{4,}\s*[,;]\s*[+-]?\d{1,3}\.\d{4,}(?![\w.])"
)
_NAMED_COORDINATE = re.compile(
    r"\b(?:lat(?:itude)?|lon(?:gitude)?|lng)\s*[:=]\s*[+-]?\d{1,3}\.\d{4,}",
    re.IGNORECASE,
)


def _reject_coordinates(value: str) -> str:
    if _COORDINATE_PAIR.search(value) or _NAMED_COORDINATE.search(value):
        raise ValueError("Precise coordinates must not be stored in memory")
    return value


MemoryText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=2_000),
    AfterValidator(_reject_coordinates),
]


class _MemoryDto(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class PlanningMemoryReference(_MemoryDto):
    """Revision of a saved memory used by the planner, without its private contents."""

    memory_id: UUID
    updated_at: AwareDatetime


class PlanningMemoryItem(_MemoryDto):
    memory_id: UUID
    kind: MemoryKind
    scope: MemoryScope
    destination_id: DestinationId | None = None
    sensitivity: MemorySensitivity
    label: str


class PlanningMemoryCandidate(PlanningMemoryItem):
    status: PlanningMemoryStatus


class TripPlanningMemoriesResponse(_MemoryDto):
    trip_id: UUID
    destination_id: DestinationId
    trip_version: int = Field(ge=1)
    trip_pace: TripPace | None = None
    candidates: tuple[PlanningMemoryCandidate, ...] = ()
    applied: tuple[PlanningMemoryItem, ...] = ()
    overridden: tuple[PlanningMemoryItem, ...] = ()
    unavailable_applied_count: int = Field(default=0, ge=0)


class DietaryAllergyMemoryValue(_MemoryDto):
    item: MemoryText
    label_vi: MemoryText
    severity: Literal["low", "medium", "high"] | None = None
    note: MemoryText | None = None


class FoodPreferenceMemoryValue(_MemoryDto):
    preference: Literal["like", "dislike"]
    cuisine_or_dish: MemoryText
    note: MemoryText | None = None


class PaceMemoryValue(_MemoryDto):
    preferred_pace: TripPace
    max_walking_km_per_day: float | None = Field(default=None, gt=0, strict=True)


class MobilityMemoryValue(_MemoryDto):
    """Personal accessibility/health notes require sensitive-storage consent."""

    note: MemoryText
    requires_step_free_access: bool | None = Field(default=None, strict=True)
    max_walking_km_per_day: float | None = Field(default=None, gt=0, strict=True)


class VisitedPoiMemoryValue(_MemoryDto):
    poi_id: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*:poi:[A-Za-z0-9_-]+$")
    visited_date: date
    city_name: MemoryText | None = None


class GeneralNoteMemoryValue(_MemoryDto):
    note: MemoryText


MemoryValue = (
    DietaryAllergyMemoryValue
    | FoodPreferenceMemoryValue
    | PaceMemoryValue
    | MobilityMemoryValue
    | VisitedPoiMemoryValue
    | GeneralNoteMemoryValue
)
_VALUE_MODELS: dict[MemoryKind, type[_MemoryDto]] = {
    "dietary_allergy": DietaryAllergyMemoryValue,
    "food_preference": FoodPreferenceMemoryValue,
    "pace": PaceMemoryValue,
    "mobility": MobilityMemoryValue,
    "visited_poi": VisitedPoiMemoryValue,
    "general_note": GeneralNoteMemoryValue,
}


class MemoryContent(_MemoryDto):
    """Shared public content, not an authorization or provider-safe prompt."""

    kind: MemoryKind
    scope: MemoryScope
    destination_id: DestinationId | None = None
    sensitivity: MemorySensitivity = "normal"
    value: MemoryValue
    source: MemoryText

    @field_validator("value", mode="before")
    @classmethod
    def validate_value_kind(cls, value: Any, info: ValidationInfo) -> Any:
        kind = info.data.get("kind")
        if kind in _VALUE_MODELS:
            return _VALUE_MODELS[kind].model_validate(value)
        return value

    @model_validator(mode="after")
    def validate_scope_and_sensitivity(self) -> Self:
        if (self.scope == "destination") != (self.destination_id is not None):
            raise ValueError("Only destination-scoped memories must carry destination_id")
        if self.kind in ("dietary_allergy", "mobility") and self.sensitivity != "sensitive":
            raise ValueError("Allergy and personal mobility memories must be sensitive")
        if isinstance(self.value, VisitedPoiMemoryValue):
            if self.scope != "destination" or not self.value.poi_id.startswith(
                f"{self.destination_id}:poi:"
            ):
                raise ValueError("A visited POI must belong to the memory destination")
        return self


class CreateMemoryRequest(MemoryContent):
    """An explicit user save action; the server verifies provenance and sets timestamps."""

    consent_to_sensitive_storage: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def validate_sensitive_consent(self) -> Self:
        if self.sensitivity == "sensitive" and not self.consent_to_sensitive_storage:
            raise ValueError("Sensitive storage requires separate explicit consent")
        return self


class UpdateMemoryRequest(CreateMemoryRequest):
    """Full replacement, guarded by the last server-issued updated_at timestamp."""

    expected_updated_at: AwareDatetime


class ConfirmMemoryProposalRequest(_MemoryDto):
    """The proposal ID is in the path; its content and owner are resolved by the server."""

    consent_to_sensitive_storage: bool = Field(default=False, strict=True)
    replace_memory_id: UUID | None = None
    expected_updated_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def validate_replacement(self) -> Self:
        if (self.replace_memory_id is None) != (self.expected_updated_at is None):
            raise ValueError("Replacing a conflicting memory requires its last updated_at")
        return self


class ApplyMemoryProposalToTripRequest(_MemoryDto):
    expected_version: int = Field(ge=1, strict=True)


class TripOnlyMemoryResponse(_MemoryDto):
    """RAM-only decision receipt; never contains private content or a storage consent."""

    constraint_id: UUID
    trip_id: UUID
    destination_id: DestinationId
    expires_at: AwareDatetime
    storage: Literal["session_only"] = "session_only"


class CreateMemoryProposalRequest(_MemoryDto):
    """An authenticated user's statement, never an agent-authored memory payload."""

    statement: MemoryText
    scope: MemoryScope = "global"
    destination_id: DestinationId | None = None
    trip_id: UUID | None = None

    @model_validator(mode="after")
    def validate_context(self) -> Self:
        if self.scope == "global" and self.destination_id is not None:
            raise ValueError("Global scope must not carry destination_id")
        if self.scope == "destination" and self.destination_id is None and self.trip_id is None:
            raise ValueError("Destination scope requires a destination or an owned trip")
        return self


class MemoryItemResponse(MemoryContent):
    memory_id: UUID
    consent_at: AwareDatetime | None = None
    created_at: AwareDatetime
    updated_at: AwareDatetime
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def validate_timestamps(self) -> Self:
        if not self.created_at <= self.updated_at < self.expires_at:
            raise ValueError("Memory timestamps must be ordered")
        if self.sensitivity == "sensitive":
            if self.consent_at is None or self.consent_at > self.updated_at:
                raise ValueError("Sensitive memory must carry a server-recorded consent time")
            maximum_expiry = self.consent_at + timedelta(days=SENSITIVE_MEMORY_RETENTION_DAYS)
        else:
            maximum_expiry = self.updated_at + timedelta(days=NORMAL_MEMORY_RETENTION_DAYS)
        if self.expires_at > maximum_expiry:
            raise ValueError("Memory expiry exceeds its retention policy")
        return self


class MemoryPageResponse(_MemoryDto):
    items: tuple[MemoryItemResponse, ...] = ()
    next_cursor: Annotated[str, StringConstraints(min_length=1, max_length=512)] | None = None
    has_more: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def validate_cursor(self) -> Self:
        if self.has_more != (self.next_cursor is not None):
            raise ValueError("Pagination cursor must agree with has_more")
        return self


class ListMemoriesQuery(_MemoryDto):
    destination_id: DestinationId | None = None
    cursor: Annotated[str, StringConstraints(min_length=1, max_length=512)] | None = None
    limit: int = Field(default=20, ge=1, le=100)


class MemoryProposalResponse(MemoryContent):
    """Pending, server-bound suggestion; never an active or persisted memory item."""

    proposal_id: UUID
    created_at: AwareDatetime
    retention_days: Literal[30, 90]
    proposed_expires_at: AwareDatetime
    confirmation_expires_at: AwareDatetime
    requires_sensitive_consent: bool = Field(strict=True)
    conflicting_memory_ids: tuple[UUID, ...] = ()
    conflicting_memories: tuple[MemoryItemResponse, ...] = ()
    trip_id: UUID | None = None
    trip_version: int | None = Field(default=None, ge=1)
    available_actions: tuple[Literal["save", "trip_only", "discard"], ...] = Field(
        default_factory=lambda: ("save", "discard")
    )

    @model_validator(mode="after")
    def validate_retention_preview(self) -> Self:
        sensitive = self.sensitivity == "sensitive"
        expected_days = (
            SENSITIVE_MEMORY_RETENTION_DAYS if sensitive else NORMAL_MEMORY_RETENTION_DAYS
        )
        if self.retention_days != expected_days or self.requires_sensitive_consent != sensitive:
            raise ValueError("Proposal must display the applicable consent and retention policy")
        if self.proposed_expires_at != self.created_at + timedelta(days=expected_days):
            raise ValueError("Proposal expiry preview must agree with its retention period")
        if self.confirmation_expires_at <= self.created_at:
            raise ValueError("Proposal confirmation must expire after creation")
        if (self.trip_id is None) != (self.trip_version is None):
            raise ValueError("Trip-bound proposals must carry a trip version")
        if self.conflicting_memory_ids != tuple(
            item.memory_id for item in self.conflicting_memories
        ):
            raise ValueError("Conflict identities must match the displayed memories")
        return self


class MemoryProposalResultResponse(_MemoryDto):
    status: Literal["proposed", "needs_clarification", "unavailable"]
    proposals: tuple[MemoryProposalResponse, ...] = Field(default=(), max_length=5)
    message: str = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def validate_status(self) -> Self:
        if (self.status == "proposed") != bool(self.proposals):
            raise ValueError("Only proposed results contain pending proposals")
        return self
