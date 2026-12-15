"""Short-lived, owner-scoped approval staging for Chat tong.

Preview artefacts and the user decision stay in process memory. The store never
contains a database session or a provider payload, so a paused approval cannot
hold a transaction open.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from threading import RLock
from typing import Any, Protocol, runtime_checkable
from uuid import UUID

from src.modules.assistant_chat.assistant_chat_dto import (
    ApprovalRequestDTO,
    TripSelectionDTO,
    TripSelectionItemDTO,
)

APPROVAL_TTL = timedelta(minutes=15)
SELECTION_TTL = timedelta(minutes=15)


@dataclass(slots=True)
class StagedApprovalRecord:
    approval_id: UUID
    user_id: str
    session_id: UUID
    action_type: str
    status: str
    expires_at: datetime
    request: ApprovalRequestDTO
    payload: Any = None
    idempotency_keys: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class ApprovalStageStore(Protocol):
    def put(self, entry: Any) -> None: ...

    def get(
        self, approval_id: UUID, user_id: str, session_id: UUID, now: datetime
    ) -> Any | None: ...

    def supersede_pending(
        self, user_id: str, session_id: UUID, action_types: tuple[str, ...]
    ) -> list[UUID]: ...

    def pending_ids(
        self, user_id: str, session_id: UUID, action_types: tuple[str, ...], now: datetime
    ) -> tuple[UUID, ...]: ...

    def find(
        self, approval_id: UUID, user_id: str, session_id: UUID, now: datetime
    ) -> Any | None: ...

    def mark(
        self, approval_id: UUID, status: str, *, request: ApprovalRequestDTO | None = None
    ) -> None: ...


class InMemoryApprovalStageStore:
    """Thread-safe staging with a hard 15-minute owner/session-bound TTL."""

    def __init__(self, *, ttl: timedelta = APPROVAL_TTL) -> None:
        self._ttl = ttl
        self._entries: dict[UUID, Any] = {}
        self._lock = RLock()

    def put(self, entry: Any) -> None:
        with self._lock:
            self._prune(datetime.now(UTC))
            self._entries[entry.approval_id] = entry

    def get(self, approval_id: UUID, user_id: str, session_id: UUID, now: datetime) -> Any | None:
        with self._lock:
            entry = self._entries.get(approval_id)
            if entry is None:
                return None
            if entry.expires_at <= now:
                self._set_status(entry, "expired")
                self._entries.pop(approval_id, None)
                return None
            if (
                entry.user_id != user_id
                or entry.session_id != session_id
                or entry.status != "pending"
            ):
                return None
            return entry

    def find(self, approval_id: UUID, user_id: str, session_id: UUID, now: datetime) -> Any | None:
        """Return an owner/session record regardless of status for decision handling."""
        with self._lock:
            entry = self._entries.get(approval_id)
            if entry is None:
                return None
            if entry.expires_at <= now:
                self._set_status(entry, "expired")
                self._entries.pop(approval_id, None)
                return None
            if entry.user_id != user_id or entry.session_id != session_id:
                return None
            return entry

    def mark(
        self, approval_id: UUID, status: str, *, request: ApprovalRequestDTO | None = None
    ) -> None:
        with self._lock:
            entry = self._entries.get(approval_id)
            if entry is None:
                return
            self._set_status(entry, status)
            if request is not None:
                entry.request = request

    def supersede_pending(
        self, user_id: str, session_id: UUID, action_types: tuple[str, ...]
    ) -> list[UUID]:
        with self._lock:
            superseded: list[UUID] = []
            for approval_id, entry in list(self._entries.items()):
                if (
                    entry.user_id == user_id
                    and entry.session_id == session_id
                    and entry.action_type in action_types
                    and entry.status == "pending"
                ):
                    self._set_status(entry, "superseded")
                    request = getattr(entry, "request", None)
                    if request is not None and hasattr(request, "model_copy"):
                        entry.request = request.model_copy(update={"status": "superseded"})
                    superseded.append(approval_id)
            return superseded

    def pending_ids(
        self, user_id: str, session_id: UUID, action_types: tuple[str, ...], now: datetime
    ) -> tuple[UUID, ...]:
        with self._lock:
            return tuple(
                approval_id
                for approval_id, entry in self._entries.items()
                if entry.user_id == user_id
                and entry.session_id == session_id
                and entry.action_type in action_types
                and entry.status == "pending"
                and entry.expires_at > now
            )

    def _prune(self, now: datetime) -> None:
        for approval_id, entry in list(self._entries.items()):
            if entry.expires_at <= now:
                self._set_status(entry, "expired")
                self._entries.pop(approval_id, None)

    @staticmethod
    def _set_status(entry: Any, status: str) -> None:
        try:
            entry.status = status
        except (AttributeError, TypeError):
            return


@dataclass(slots=True)
class TripSelectionRecord:
    selection_id: UUID
    user_id: str
    session_id: UUID
    status: str
    expires_at: datetime
    items: tuple[TripSelectionItemDTO, ...]
    selected_trip_id: UUID | None = None

    def dto(self) -> TripSelectionDTO:
        return TripSelectionDTO(
            selection_id=self.selection_id,
            status=self.status,  # type: ignore[arg-type]
            selected_trip_id=self.selected_trip_id,
            items=self.items,
        )


@runtime_checkable
class TripSelectionStore(Protocol):
    def put(
        self,
        selection_id: UUID,
        user_id: str,
        session_id: UUID,
        items: tuple[TripSelectionItemDTO, ...],
        *,
        now: datetime | None = None,
    ) -> TripSelectionRecord: ...

    def get(
        self, selection_id: UUID, user_id: str, session_id: UUID, now: datetime
    ) -> TripSelectionRecord | None: ...

    def select(
        self, selection_id: UUID, user_id: str, session_id: UUID, trip_id: UUID, now: datetime
    ) -> TripSelectionRecord: ...

    def bind_active(
        self, user_id: str, session_id: UUID, trip_id: UUID, now: datetime
    ) -> tuple[UUID, ...]: ...

    def active_selection_ids(
        self, user_id: str, session_id: UUID, now: datetime
    ) -> tuple[UUID, ...]: ...

    def active_trip(self, user_id: str, session_id: UUID, now: datetime) -> UUID | None: ...


class InMemoryTripSelectionStore:
    """Server-tracked chips; a superseded or expired selection cannot be replayed."""

    def __init__(self, *, ttl: timedelta = SELECTION_TTL) -> None:
        self._ttl = ttl
        self._entries: dict[UUID, TripSelectionRecord] = {}
        self._active: dict[tuple[str, UUID], tuple[UUID, datetime]] = {}
        self._active_selection: dict[tuple[str, UUID], UUID] = {}
        self._lock = RLock()

    def put(
        self,
        selection_id: UUID,
        user_id: str,
        session_id: UUID,
        items: tuple[TripSelectionItemDTO, ...],
        *,
        now: datetime | None = None,
    ) -> TripSelectionRecord:
        issued = now or datetime.now(UTC)
        with self._lock:
            self._prune_active(issued)
            self._supersede_active(user_id, session_id, issued)
            record = TripSelectionRecord(
                selection_id=selection_id,
                user_id=user_id,
                session_id=session_id,
                status="active",
                expires_at=issued + self._ttl,
                items=items,
            )
            self._entries[selection_id] = record
            return record

    def get(
        self, selection_id: UUID, user_id: str, session_id: UUID, now: datetime
    ) -> TripSelectionRecord | None:
        with self._lock:
            record = self._entries.get(selection_id)
            if record is None:
                return None
            if record.expires_at <= now:
                record.status = "expired"
                self._entries.pop(selection_id, None)
                return None
            if record.user_id != user_id or record.session_id != session_id:
                return None
            return record

    def select(
        self, selection_id: UUID, user_id: str, session_id: UUID, trip_id: UUID, now: datetime
    ) -> TripSelectionRecord:
        from fastapi import HTTPException

        with self._lock:
            record = self.get(selection_id, user_id, session_id, now)
            if record is None:
                raise HTTPException(404, "Trip selection not found")
            if record.status != "active" or record.expires_at <= now:
                raise HTTPException(409, "Trip selection is no longer active")
            if trip_id not in {item.trip_id for item in record.items}:
                raise HTTPException(404, "Trip not found")
            record.status = "selected"
            record.selected_trip_id = trip_id
            self._active[(user_id, session_id)] = (trip_id, record.expires_at)
            self._active_selection[(user_id, session_id)] = selection_id
            return record

    def active_trip(self, user_id: str, session_id: UUID, now: datetime) -> UUID | None:
        with self._lock:
            key = (user_id, session_id)
            active = self._active.get(key)
            if active is None:
                return None
            trip_id, expires_at = active
            selection_id = self._active_selection.get(key)
            if selection_id is not None:
                record = self._entries.get(selection_id)
                if record is None or record.expires_at <= now:
                    self._active.pop(key, None)
                    self._active_selection.pop(key, None)
                    return None
            if expires_at <= now:
                self._active.pop(key, None)
                self._active_selection.pop(key, None)
                return None
            return trip_id

    def active_selection_ids(
        self, user_id: str, session_id: UUID, now: datetime
    ) -> tuple[UUID, ...]:
        with self._lock:
            return tuple(
                selection_id
                for selection_id, entry in self._entries.items()
                if entry.user_id == user_id
                and entry.session_id == session_id
                and entry.status == "active"
                and entry.expires_at > now
            )

    def _supersede_active(self, user_id: str, session_id: UUID, now: datetime) -> tuple[UUID, ...]:
        superseded = self.active_selection_ids(user_id, session_id, now)
        for selection_id in superseded:
            self._entries[selection_id].status = "superseded"
        return superseded

    def bind_active(
        self, user_id: str, session_id: UUID, trip_id: UUID, now: datetime
    ) -> tuple[UUID, ...]:
        with self._lock:
            self._prune_active(now)
            self._active[(user_id, session_id)] = (trip_id, now + self._ttl)
            self._active_selection.pop((user_id, session_id), None)
            return self._supersede_active(user_id, session_id, now)

    def _prune_active(self, now: datetime) -> None:
        for key, (_trip_id, expires_at) in list(self._active.items()):
            if expires_at <= now:
                self._active.pop(key, None)
                self._active_selection.pop(key, None)


ASSISTANT_APPROVALS = InMemoryApprovalStageStore()
ASSISTANT_TRIP_SELECTIONS = InMemoryTripSelectionStore()


__all__ = [
    "APPROVAL_TTL",
    "ASSISTANT_APPROVALS",
    "ASSISTANT_TRIP_SELECTIONS",
    "ApprovalStageStore",
    "InMemoryApprovalStageStore",
    "InMemoryTripSelectionStore",
    "SELECTION_TTL",
    "StagedApprovalRecord",
    "TripSelectionRecord",
    "TripSelectionStore",
]
