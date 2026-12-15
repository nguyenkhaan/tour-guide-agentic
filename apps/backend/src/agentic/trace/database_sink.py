# Ghi trace đã lọc vào PostgreSQL với kiểm tra owner và destination tại database.
import json
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.events import TraceEvent

_TRACE_RETENTION_DAYS = 14
_TRACE_SCHEMA_VERSION = "1.0.0"


class DatabaseTraceSink:
    def __init__(
        self,
        session: AsyncSession,
        authenticated_subject: str,
    ) -> None:
        subject = authenticated_subject.strip()
        if not subject:
            raise ValueError("Authenticated subject is required")
        self._session = session
        self._subject = subject

    def _build_payload(self, event: TraceEvent) -> dict[str, object]:
        payload: dict[str, object] = event.payload.model_dump(
            mode="json",
            exclude_none=True,
        )
        payload["schema_version"] = _TRACE_SCHEMA_VERSION

        if event.parent_event_id is not None:
            payload["parent_event_id"] = str(event.parent_event_id)

        return payload

    async def __call__(self, event: TraceEvent) -> None:
        if event.user_id != self._subject:
            raise ToolError(
                "permission_denied",
                "trace",
            )

        payload = self._build_payload(event)

        if event.trip_id is None:
            await self._session.execute(
                text(
                    """
                    INSERT INTO trace_events (
                        event_id, run_id, feature, trip_id, user_id, destination_id,
                        node, event_type, payload, created_at, expires_at
                    ) VALUES (
                        CAST(:event_id AS uuid), :run_id, :feature, NULL, :user_id,
                        :destination_id, :node, :event_type,
                        CAST(:payload AS jsonb), :created_at, :expires_at
                    )
                    """
                ),
                self._parameters(event, payload),
            )
            return

        result = await self._session.execute(
            text(
                """
                INSERT INTO trace_events (
                    event_id,
                    run_id,
                    feature,
                    trip_id,
                    user_id,
                    destination_id,
                    node,
                    event_type,
                    payload,
                    created_at,
                    expires_at
                )
                SELECT
                    CAST(:event_id AS uuid),
                    :run_id,
                    :feature,
                    CAST(:trip_id AS uuid),
                    CAST(:user_id AS varchar(128)),
                    CAST(:destination_id AS varchar(64)),
                    :node,
                    :event_type,
                    CAST(:payload AS jsonb),
                    :created_at,
                    :expires_at
                WHERE EXISTS (
                    SELECT 1
                    FROM trip_states
                    WHERE trip_id = CAST(:trip_id AS uuid)
                      AND user_id = CAST(:user_id AS varchar(128))
                      AND destination_id IS NOT DISTINCT FROM CAST(:destination_id AS varchar(64))
                      AND deleted_at IS NULL
                      AND expires_at > now()
                )
                RETURNING event_id
                """
            ),
            self._parameters(event, payload),
        )

        if result.scalar_one_or_none() is None:
            raise ToolError("permission_denied", "trace")

    async def write_batch(self, events: Sequence[TraceEvent]) -> None:
        """Insert a batch of trace events in one SQL round-trip with per-row ownership checks."""
        if not events:
            return
        if len(events) == 1:
            await self(events[0])
            return

        for event in events:
            if event.user_id != self._subject:
                raise ToolError("permission_denied", "trace")

        rows = [self._batch_row(event) for event in events]
        params = {
            "user_id": self._subject,
            "rows": json.dumps(rows, ensure_ascii=False, separators=(",", ":")),
        }
        has_trip_events = any(event.trip_id is not None for event in events)
        if not has_trip_events:
            await self._session.execute(
                text(
                    """
                    INSERT INTO trace_events (
                        event_id,
                        run_id,
                        feature,
                        trip_id,
                        user_id,
                        destination_id,
                        node,
                        event_type,
                        payload,
                        created_at,
                        expires_at
                    )
                    SELECT
                        r.event_id,
                        r.run_id,
                        r.feature,
                        NULL,
                        CAST(:user_id AS varchar(128)),
                        r.destination_id,
                        r.node,
                        r.event_type,
                        r.payload,
                        r.created_at,
                        r.expires_at
                    FROM jsonb_to_recordset(CAST(:rows AS jsonb)) AS r(
                        event_id uuid,
                        run_id varchar(128),
                        feature varchar(32),
                        trip_id uuid,
                        destination_id varchar(64),
                        node varchar(64),
                        event_type varchar(64),
                        payload jsonb,
                        created_at timestamptz,
                        expires_at timestamptz
                    )
                    """
                ),
                params,
            )
            return

        result = await self._session.execute(
            text(
                """
                INSERT INTO trace_events (
                    event_id,
                    run_id,
                    feature,
                    trip_id,
                    user_id,
                    destination_id,
                    node,
                    event_type,
                    payload,
                    created_at,
                    expires_at
                )
                SELECT
                    r.event_id,
                    r.run_id,
                    r.feature,
                    r.trip_id,
                    CAST(:user_id AS varchar(128)),
                    r.destination_id,
                    r.node,
                    r.event_type,
                    r.payload,
                    r.created_at,
                    r.expires_at
                FROM jsonb_to_recordset(CAST(:rows AS jsonb)) AS r(
                    event_id uuid,
                    run_id varchar(128),
                    feature varchar(32),
                    trip_id uuid,
                    destination_id varchar(64),
                    node varchar(64),
                    event_type varchar(64),
                    payload jsonb,
                    created_at timestamptz,
                    expires_at timestamptz
                )
                WHERE r.trip_id IS NULL
                   OR EXISTS (
                       SELECT 1
                       FROM trip_states
                       WHERE trip_states.trip_id = r.trip_id
                         AND trip_states.user_id = CAST(:user_id AS varchar(128))
                         AND trip_states.destination_id IS NOT DISTINCT FROM r.destination_id
                         AND trip_states.deleted_at IS NULL
                         AND trip_states.expires_at > now()
                   )
                RETURNING event_id
                """
            ),
            params,
        )
        inserted = result.scalars().all()
        if len(inserted) != len(events):
            raise ToolError("permission_denied", "trace")

    def _batch_row(self, event: TraceEvent) -> dict[str, object]:
        return {
            "event_id": str(event.event_id),
            "run_id": str(event.run_id),
            "feature": event.feature,
            "trip_id": str(event.trip_id) if event.trip_id is not None else None,
            "destination_id": event.destination_id,
            "node": event.node,
            "event_type": event.event_type,
            "payload": self._build_payload(event),
            "created_at": event.timestamp.isoformat(),
            "expires_at": (event.timestamp + timedelta(days=_TRACE_RETENTION_DAYS)).isoformat(),
        }

    def _parameters(self, event: TraceEvent, payload: dict[str, object]) -> dict[str, object]:
        return {
            "event_id": str(event.event_id),
            "run_id": str(event.run_id),
            "feature": event.feature,
            "trip_id": str(event.trip_id),
            "user_id": self._subject,
            "destination_id": event.destination_id,
            "node": event.node,
            "event_type": event.event_type,
            "payload": json.dumps(
                payload,
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            "created_at": event.timestamp,
            "expires_at": event.timestamp + timedelta(days=_TRACE_RETENTION_DAYS),
        }


async def write_trace_events(sink: Any, events: Sequence[TraceEvent]) -> None:
    """Persist buffered trace events in a single DB round-trip when backed by DatabaseTraceSink."""
    if not events:
        return
    if isinstance(sink, DatabaseTraceSink):
        await sink.write_batch(events)
        return
    for event in events:
        await sink(event)
