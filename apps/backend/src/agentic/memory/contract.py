from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.shared.destination_dto import DestinationId

MemoryScope = Literal["global", "destination"]
MemoryKind = Literal[
    "dietary_allergy",
    "food_preference",
    "pace",
    "mobility",
    "visited_poi",
    "general_note",
]
MemorySensitivity = Literal["normal", "sensitive"]


class UserPreferenceMemoryItem(BaseModel):
    """Sanitized active preference memory item; never carries user_id."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    memory_id: UUID
    scope: MemoryScope
    destination_id: DestinationId | None = None
    kind: MemoryKind
    sensitivity: MemorySensitivity = "normal"
    value: dict[str, Any]
    source: str


class UserPreferenceSnapshot(BaseModel):
    """Read-only snapshot of user profile defaults and active consented memories."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    default_budget_vnd: int | None = None
    locale: str | None = None
    profile_preferences: dict[str, Any] = Field(default_factory=dict)
    active_memories: tuple[UserPreferenceMemoryItem, ...] = ()
    visited_poi_ids: tuple[str, ...] = ()
    dietary_tags: tuple[str, ...] = ()
