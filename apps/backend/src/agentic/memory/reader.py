from typing import Any, cast
from uuid import UUID

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.memory.contract import (
    MemoryKind,
    MemoryScope,
    MemorySensitivity,
    UserPreferenceMemoryItem,
    UserPreferenceSnapshot,
)
from src.agentic.runtime.context import AuthenticatedRunContext
from src.models.memory_items import MemoryItemModel
from src.models.user_profiles import UserProfileModel


def _sanitize_dict(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    return {str(k): v for k, v in raw.items() if str(k) != "user_id"}


def _extract_dietary_tags(items: tuple[UserPreferenceMemoryItem, ...]) -> tuple[str, ...]:
    tags: list[str] = []
    for item in items:
        if item.kind != "food_preference" or item.value.get("preference") != "like":
            continue
        val = item.value.get("cuisine_or_dish")
        if isinstance(val, str) and val.strip() and val.strip() not in tags:
            tags.append(val.strip())
    return tuple(tags)


def _extract_visited_pois(
    items: tuple[UserPreferenceMemoryItem, ...],
    destination_id: str | None,
) -> tuple[str, ...]:
    visited: list[str] = []
    for item in items:
        if item.kind != "visited_poi":
            continue
        poi_id = item.value.get("poi_id")
        if not isinstance(poi_id, str) or not poi_id:
            continue
        if destination_id is not None and not poi_id.startswith(f"{destination_id}:poi:"):
            continue
        if poi_id not in visited:
            visited.append(poi_id)
    return tuple(visited)


class MemoryReader:
    """Owner-scoped, destination-isolated, consent-checked read-only memory reader."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def read_user_preferences(
        self, context: AuthenticatedRunContext
    ) -> UserPreferenceSnapshot:
        """Load profile defaults and active, consented memories for the run context."""
        profile_stmt = select(UserProfileModel).where(UserProfileModel.user_id == context.user_id)
        profile_row = (await self._session.execute(profile_stmt)).scalar_one_or_none()

        scope_filter: ColumnElement[bool]
        if context.destination_id is not None:
            scope_filter = or_(
                MemoryItemModel.scope == "global",
                and_(
                    MemoryItemModel.scope == "destination",
                    MemoryItemModel.destination_id == context.destination_id,
                ),
            )
        else:
            scope_filter = MemoryItemModel.scope == "global"

        memory_stmt = select(MemoryItemModel).where(
            MemoryItemModel.user_id == context.user_id,
            MemoryItemModel.expires_at > func.now(),
            scope_filter,
            or_(
                MemoryItemModel.sensitivity == "normal",
                MemoryItemModel.consent_at.is_not(None),
            ),
        )
        memory_rows = (await self._session.scalars(memory_stmt)).all()

        active_items: list[UserPreferenceMemoryItem] = []
        for row in memory_rows:
            if row.user_id != context.user_id:
                continue
            if row.sensitivity == "sensitive" and row.consent_at is None:
                continue
            if row.scope == "destination" and row.destination_id != context.destination_id:
                continue
            active_items.append(
                UserPreferenceMemoryItem(
                    memory_id=row.memory_id,
                    scope=cast(MemoryScope, row.scope),
                    destination_id=row.destination_id,
                    kind=cast(MemoryKind, row.kind),
                    sensitivity=cast(MemorySensitivity, row.sensitivity),
                    value=_sanitize_dict(row.value),
                    source=row.source,
                    updated_at=row.updated_at,
                )
            )

        active_tuple = tuple(active_items)
        return UserPreferenceSnapshot(
            default_budget_vnd=profile_row.default_budget_vnd if profile_row else None,
            locale=profile_row.locale if profile_row else None,
            profile_preferences=_sanitize_dict(profile_row.preferences_json) if profile_row else {},
            active_memories=active_tuple,
            visited_poi_ids=_extract_visited_pois(active_tuple, context.destination_id),
            dietary_tags=_extract_dietary_tags(active_tuple),
        )


def exclude_saved_memories(
    snapshot: UserPreferenceSnapshot, excluded: set[UUID], destination_id: str | None
) -> UserPreferenceSnapshot:
    items = tuple(item for item in snapshot.active_memories if item.memory_id not in excluded)
    return snapshot.model_copy(
        update={
            "active_memories": items,
            "visited_poi_ids": _extract_visited_pois(items, destination_id),
            "dietary_tags": _extract_dietary_tags(items),
        }
    )
