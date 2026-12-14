"""Apply confirmed memory locally; only bounded planning defaults enter graph state."""

import math
import unicodedata
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal, cast
from uuid import UUID

from src.agentic.memory.contract import UserPreferenceMemoryItem, UserPreferenceSnapshot
from src.agentic.tools.search_poi.contract import PoiSummary
from src.agentic.tools.shared.contract import ToolError
from src.services.itinerary_validator import PACE_MAX_ACTIVITY_MINUTES, PACE_MAX_WALKING_METERS
from src.shared.itinerary_dto import ItineraryDTO, PlannerMemoryContext, ValidationResult, Violation
from src.shared.memory_dto import PlanningMemoryReference, PlanningMemoryStatus
from src.shared.trip_profile_dto import TripPace, TripProfile


def _token(value: object) -> str:
    return " ".join(unicodedata.normalize("NFKC", str(value)).casefold().split())


def public_preferences(snapshot: UserPreferenceSnapshot | None) -> UserPreferenceSnapshot | None:
    if snapshot is None:
        return None
    return UserPreferenceSnapshot(
        default_budget_vnd=snapshot.default_budget_vnd,
        locale=snapshot.locale if snapshot.locale in ("vi", "en") else None,
    )


@dataclass
class PlannerMemoryPolicy:
    """Per-invocation private policy. Never checkpointed, traced, or sent to the model."""

    profile: TripProfile
    snapshot: UserPreferenceSnapshot | None = None
    effective_profile: TripProfile = field(init=False)
    summary: PlannerMemoryContext = field(init=False)
    candidate_facts: tuple[PoiSummary, ...] | None = field(init=False, default=None)
    _items: tuple[UserPreferenceMemoryItem, ...] = field(init=False, default=())
    _applied: set[UUID] = field(default_factory=set)
    _overridden: set[UUID] = field(default_factory=set)
    _selected_pace_ids: set[UUID] = field(default_factory=set)
    _excluded: set[str] = field(default_factory=set)
    _deprioritized: set[str] = field(default_factory=set)
    _walking_cap_m: float | None = None
    _unverified: bool = False
    _needs_confirmation: bool = False
    _session_ids: set[UUID] = field(default_factory=set)

    def __post_init__(self) -> None:
        self.load_preferences(self.snapshot)

    def load_preferences(self, snapshot: UserPreferenceSnapshot | None) -> None:
        self.snapshot = snapshot
        self.ensure_session_active()
        self._applied.clear()
        self._overridden.clear()
        self._excluded.clear()
        self._deprioritized.clear()
        self._walking_cap_m = None
        self._unverified = False
        self.candidate_facts = None
        self.effective_profile = self.profile
        self._items = tuple(
            item
            for item in (
                (*self.snapshot.active_memories, *self.snapshot.trip_only_constraints)
                if self.snapshot
                else ()
            )
            if (item.scope == "global" and item.destination_id is None)
            or (item.scope == "destination" and item.destination_id == self.profile.destination_id)
        )
        self._session_ids = {
            item.memory_id for item in (snapshot.trip_only_constraints if snapshot else ())
        }
        pace_items = [
            item
            for item in self._items
            if item.kind == "pace"
            and item.sensitivity == "normal"
            and item.value.get("preferred_pace") in ("relaxed", "moderate", "packed")
        ]
        scoped = [item for item in pace_items if item.scope == "destination"]
        session_pace = [item for item in pace_items if item.memory_id in self._session_ids]
        selected = session_pace or scoped or pace_items
        self._selected_pace_ids = {item.memory_id for item in selected}
        values = {item.value["preferred_pace"] for item in selected}
        self._needs_confirmation = len(values) > 1
        source: Literal["trip", "memory", "session", "unset"] = (
            "trip" if self.profile.pace is not None else "unset"
        )
        if self.profile.pace is not None:
            self._overridden.update(
                item.memory_id
                for item in selected
                if item.value["preferred_pace"] != self.profile.pace
            )
            self._needs_confirmation = bool(self._overridden)
        elif len(values) == 1:
            remembered = cast(TripPace, next(iter(values)))
            self.effective_profile = self.profile.model_copy(update={"pace": remembered})
            self._applied.update(self._selected_pace_ids)
            source = "session" if session_pace else "memory"

        remembered_walking_limit_m: float | None = None
        for item in self._items:
            if item.kind == "pace" and item.sensitivity == "sensitive":
                self._unverified = True
            if item.kind in ("pace", "mobility"):
                cap = item.value.get("max_walking_km_per_day")
                if (
                    isinstance(cap, (float, int))
                    and not isinstance(cap, bool)
                    and math.isfinite(cap)
                    and cap > 0
                ):
                    # An explicit current-trip pace overrides ordinary pace defaults.
                    if item.kind == "mobility" or (
                        item in selected and len(values) == 1 and self.profile.pace is None
                    ):
                        meters = float(cap) * 1000
                        self._walking_cap_m = min(self._walking_cap_m or meters, meters)
                        if item.kind == "pace" and item.memory_id not in self._session_ids:
                            remembered_walking_limit_m = min(
                                remembered_walking_limit_m or meters, meters
                            )
                        self._applied.add(item.memory_id)
                if item.kind == "mobility":
                    # POI tags cannot prove step-free access or satisfy a private free-text note.
                    self._unverified = True
            elif item.kind == "general_note":
                # Never infer instructions from private free text.
                self._unverified = True
        pace = self.effective_profile.pace
        self.summary = PlannerMemoryContext(
            effective_pace=pace,
            pace_source=source,
            max_activity_minutes_per_day=PACE_MAX_ACTIVITY_MINUTES.get(pace) if pace else None,
            max_walking_distance_m_per_day=PACE_MAX_WALKING_METERS.get(pace) if pace else None,
            remembered_walking_limit_m_per_day=remembered_walking_limit_m,
        )
        self._refresh_summary()

    def dependency_items(self) -> tuple[UserPreferenceMemoryItem, ...]:
        """Return scope-matching memory items evaluated locally (opaque ID/revision extracted by caller)."""
        return self._items

    def preview_status(self, item: UserPreferenceMemoryItem) -> PlanningMemoryStatus:
        if item.kind == "pace":
            if item.sensitivity != "normal" or item.value.get("preferred_pace") not in (
                "relaxed",
                "moderate",
                "packed",
            ):
                return "unverified"
            if self.profile.pace is not None:
                return "trip_override" if item.memory_id in self._overridden else "trip_preference"
            if item.memory_id not in self._selected_pace_ids:
                return "destination_preference"
            if self._needs_confirmation:
                return "needs_confirmation"
        if item.kind == "general_note" or (
            item.kind == "mobility"
            and not item.value.get("max_walking_km_per_day")
            and item.value.get("requires_step_free_access") is not True
        ):
            return "unverified"
        return "eligible"

    def _saved_references(self, ids: set[UUID]) -> tuple[PlanningMemoryReference, ...]:
        saved_ids = ids - self._session_ids
        return tuple(
            PlanningMemoryReference(memory_id=item.memory_id, updated_at=item.updated_at)
            for item in self._items
            if item.memory_id in saved_ids and item.updated_at is not None
        )

    def _refresh_summary(self) -> None:
        self.summary = self.summary.model_copy(
            update={
                "applied_memory_count": len(self._applied - self._session_ids),
                "applied_memories": self._saved_references(self._applied),
                "overridden_memories": self._saved_references(self._overridden),
                "session_constraint_count": len(self._session_ids),
                "excluded_candidate_count": len(self._excluded),
                "deprioritized_candidate_count": len(self._deprioritized),
                "requires_preference_confirmation": self._needs_confirmation,
                "has_unverified_constraints": self._unverified,
            }
        )

    def ensure_session_active(self) -> None:
        snapshot = self.snapshot
        if snapshot and snapshot.trip_only_constraints:
            if (
                not snapshot.session_is_active()
                or snapshot.session_expires_at is None
                or snapshot.session_expires_at <= datetime.now(UTC)
            ):
                raise ToolError("conflict", "session_constraints")

    def rank_candidates(
        self,
        candidates: tuple[PoiSummary, ...],
        *,
        must_include: tuple[str, ...] = (),
    ) -> tuple[PoiSummary, ...]:
        self.candidate_facts = candidates
        liked: set[str] = set()
        disliked: set[str] = set()
        visited: set[str] = set()
        required = set(must_include) | set(self.profile.preferred_poi_ids)
        for item in self._items:
            if item.kind == "visited_poi":
                poi_id = item.value.get("poi_id")
                if isinstance(poi_id, str) and poi_id.startswith(
                    f"{self.profile.destination_id}:poi:"
                ):
                    visited.add(poi_id)
                    if any(poi.poi_id == poi_id and poi_id not in required for poi in candidates):
                        self._applied.add(item.memory_id)
            elif item.kind in ("food_preference", "dietary_allergy"):
                value = item.value.get(
                    "cuisine_or_dish" if item.kind == "food_preference" else "item"
                )
                if not isinstance(value, str) or not value.strip():
                    self._unverified = True
                    continue
                matches = {
                    poi.poi_id
                    for poi in candidates
                    if _token(value)
                    in {_token(tag) for tag in (*poi.tags, poi.name_vi, poi.name_en or "")}
                }
                if item.kind == "dietary_allergy":
                    self._excluded.update(matches)
                    # Absence of a tag is not proof that a restaurant is allergy-safe.
                    self._unverified = True
                elif item.value.get("preference") == "like":
                    liked.update(matches)
                elif item.value.get("preference") == "dislike":
                    disliked.update(matches)
                else:
                    self._unverified = True
                    continue
                if matches:
                    self._applied.add(item.memory_id)
                else:
                    self._unverified = True
            elif item.kind == "mobility" and item.value.get("requires_step_free_access") is True:
                incompatible = {
                    poi.poi_id
                    for poi in candidates
                    if {"stairs-required", "not-wheelchair-accessible"} & set(poi.tags)
                }
                self._excluded.update(incompatible)
                if incompatible:
                    self._applied.add(item.memory_id)

        # Legacy snapshots may contain only derived IDs; keep namespace checks.
        if self.snapshot:
            visited.update(
                poi_id
                for poi_id in self.snapshot.visited_poi_ids
                if poi_id.startswith(f"{self.profile.destination_id}:poi:")
            )
        self._deprioritized.update((visited | disliked) - required)
        self._deprioritized.intersection_update(poi.poi_id for poi in candidates)
        must = set(must_include)
        preferred = set(self.profile.preferred_poi_ids)
        eligible = [
            poi
            for poi in candidates
            if poi.poi_id not in self._excluded
            and poi.destination_id == self.profile.destination_id
            and poi.poi_id.startswith(f"{self.profile.destination_id}:poi:")
        ]
        eligible.sort(
            key=lambda poi: (
                poi.poi_id not in must,
                poi.poi_id not in preferred,
                poi.poi_id in disliked,
                poi.poi_id in visited,
                poi.poi_id not in liked,
            )
        )
        self._refresh_summary()
        return tuple(eligible)

    def validate(self, itinerary: ItineraryDTO, result: ValidationResult) -> ValidationResult:
        extra: list[Violation] = []
        if self._needs_confirmation:
            extra.append(
                Violation(
                    rule="memory_preference_confirmation_required",
                    severity="warning",
                    slot_ref=None,
                    message="Stored defaults conflict with each other or with current-trip preferences. Current-trip preferences take priority.",
                    suggestion="Confirm the preference for this trip and whether to update the stored default.",
                )
            )
        for day in itinerary.days:
            for slot in day.slots:
                if slot.poi_id in self._excluded:
                    extra.append(
                        Violation(
                            rule="memory_constraint_conflict",
                            severity="error",
                            slot_ref=slot.slot_id,
                            message="This stop conflicts with a confirmed private constraint.",
                            suggestion="Replace this stop with an eligible candidate.",
                        )
                    )
            known_walk = result.summary.total_walking_distance_m.get(day.day_number, 0)
            if self._walking_cap_m is not None and known_walk > self._walking_cap_m:
                extra.append(
                    Violation(
                        rule="memory_walking_limit_exceeded",
                        severity="error",
                        slot_ref=None,
                        message=f"Day {day.day_number} exceeds a confirmed private walking limit.",
                        suggestion="Reduce walking legs or select another transport mode.",
                    )
                )
        if self._walking_cap_m is not None and result.summary.unverified_walking_legs:
            self._unverified = True
        if self._unverified:
            extra.append(
                Violation(
                    rule="memory_constraint_unverified",
                    severity="warning",
                    slot_ref=None,
                    message="Some confirmed preferences or private constraints lack verified supporting facts.",
                    suggestion="Check these requirements with the venues before relying on the plan.",
                )
            )
        self._refresh_summary()
        if not extra:
            return result
        invalid = result.status == "invalid" or any(v.severity == "error" for v in extra)
        return result.model_copy(
            update={
                "violations": (*result.violations, *extra),
                "is_valid": not invalid,
                "status": "invalid" if invalid else "warning",
            }
        )


planning_memory_policy: ContextVar[PlannerMemoryPolicy | None] = ContextVar(
    "planning_memory_policy", default=None
)
