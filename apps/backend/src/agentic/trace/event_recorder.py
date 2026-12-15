# Gắn correlation fields đã xác thực và chuyển sự kiện đến trace sink.
from collections.abc import Mapping
from datetime import UTC, datetime
from time import perf_counter
from typing import Protocol
from uuid import UUID, uuid4

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.trace.events import (
    TraceEvent,
    TraceEventType,
    TraceStatus,
)
from src.agentic.trace.payload_filter import build_trace_payload, require_trace_scope


class TraceSink(Protocol):
    async def __call__(self, event: TraceEvent) -> None: ...


class TraceRecorder:
    def __init__(
        self,
        context: AuthenticatedRunContext,
        sink: TraceSink,
    ) -> None:
        self._context = context
        self._sink = sink

    async def record(
        self,
        *,
        node: str,
        event_type: TraceEventType,
        started: float,
        status: TraceStatus,
        parent_event_id: UUID | None = None,
        metadata: Mapping[str, object] | None = None,
        event_id: UUID | None = None,
        started_at: datetime | None = None,
    ) -> UUID:
        """Record one event; ``event_id``/``started_at`` let a parent span keep its start order."""
        payload = build_trace_payload(
            status=status,
            duration_ms=0,
            metadata=metadata or {},
        )
        require_trace_scope(
            event_type=event_type,
            destination_id=self._context.destination_id,
            tool_name=payload.tool_name,
        )
        payload = payload.model_copy(
            update={"duration_ms": max((perf_counter() - started) * 1000, 0.0)}
        )

        event = TraceEvent(
            event_id=event_id or uuid4(),
            timestamp=started_at or datetime.now(UTC),
            run_id=self._context.run_id,
            trip_id=self._context.trip_id,
            user_id=self._context.user_id,
            destination_id=self._context.destination_id,
            parent_event_id=parent_event_id,
            node=node,
            event_type=event_type,
            payload=payload,
        )

        await self._sink(event)
        return event.event_id
