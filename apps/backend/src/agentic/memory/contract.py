from collections.abc import Callable
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, PrivateAttr

from src.shared.destination_dto import DestinationId
from src.shared.memory_dto import MemoryKind as MemoryKind
from src.shared.memory_dto import MemoryScope as MemoryScope
from src.shared.memory_dto import MemorySensitivity as MemorySensitivity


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
    updated_at: AwareDatetime | None = None


class UserPreferenceSnapshot(BaseModel):
    """Read-only snapshot of user profile defaults and active consented memories."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    default_budget_vnd: int | None = None
    locale: str | None = None
    profile_preferences: dict[str, Any] = Field(default_factory=dict)
    active_memories: tuple[UserPreferenceMemoryItem, ...] = ()
    visited_poi_ids: tuple[str, ...] = ()
    dietary_tags: tuple[str, ...] = ()
    trip_only_constraints: tuple[UserPreferenceMemoryItem, ...] = ()
    session_expires_at: datetime | None = None
    _session_check: Callable[[], bool] | None = PrivateAttr(default=None)

    def bind_session_check(self, check: Callable[[], bool]) -> None:
        self._session_check = check

    def session_is_active(self) -> bool:
        return self._session_check is None or self._session_check()
