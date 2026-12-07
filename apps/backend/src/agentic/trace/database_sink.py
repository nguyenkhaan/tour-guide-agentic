# Ghi trace đã lọc vào PostgreSQL với kiểm tra owner và destination tại database.
import json
from datetime import timedelta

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

    async def __call__(self, event: TraceEvent) -> None:
        if event.user_id != self._subject:
            raise ToolError(
                "permission_denied",
                "trace",
            )

        payload = event.payload.model_dump(
            mode="json",
            exclude_none=True,
        )
        payload["schema_version"] = _TRACE_SCHEMA_VERSION

        if event.parent_event_id is not None:
            payload["parent_event_id"] = str(event.parent_event_id)

        if event.trip_id is None:
            await self._session.execute(
                text(
                    """
                    INSERT INTO trace_events (
                        event_id, run_id, trip_id, user_id, destination_id,
                        node, event_type, payload, created_at, expires_at
                    ) VALUES (
                        CAST(:event_id AS uuid), :run_id, NULL, :user_id,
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

    def _parameters(self, event: TraceEvent, payload: dict[str, object]) -> dict[str, object]:
        return {
            "event_id": str(event.event_id),
            "run_id": str(event.run_id),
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
