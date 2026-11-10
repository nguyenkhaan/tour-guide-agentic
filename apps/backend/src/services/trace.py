from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from time import perf_counter
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.tools.contracts import ToolError


class RunContext(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: UUID = Field(default_factory=uuid4)
    trip_id: UUID
    destination_id: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class TraceEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: UUID
    trip_id: UUID
    destination_id: str
    event_id: UUID = Field(default_factory=uuid4)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    duration_ms: float = Field(ge=0)
    node: Literal["harness"] = "harness"
    event_type: Literal["model", "tool", "skill"]
    status: Literal["success", "error"]
    code: (
        Literal[
            "timeout",
            "unavailable",
            "not_found",
            "invalid_data",
            "permission_denied",
            "conflict",
            "approval_required",
        ]
        | None
    ) = None
    tool_name: Literal["search_poi", "get_weather_forecast", "denied"] | None = None
    skill_name: Literal["itinerary-planning", "denied"] | None = None
    skill_version: str | None = None
    provider: Literal["gemini"] | None = None
    model: Literal["gemini-3.1-flash-lite"] | None = None
    model_config_version: Literal["1.0.0"] | None = None
    operation: Literal["generate"] | None = None
    input_tokens: int | None = Field(default=None, ge=0)
    cached_input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    token_source: Literal["provider", "unavailable"] | None = None
    source: Literal["open-meteo"] | None = None
    cache_at: datetime | None = None
    fallback_used: bool | None = None
    data_status: Literal["available"] | None = None


TraceSink = Callable[[TraceEvent], Awaitable[None]]


class DatabaseTraceSink:
    def __init__(self, session: AsyncSession, authenticated_subject: str) -> None:
        if not authenticated_subject.strip():
            raise ValueError("Authenticated subject is required")
        self._session = session
        self._subject = authenticated_subject

    async def __call__(self, event: TraceEvent) -> None:
        result = await self._session.execute(
            text(
                "INSERT INTO trace_events (run_id, trip_id, user_id, destination_id, event_json, expires_at) "
                "SELECT :run_id, :trip_id, :user_id, :destination_id, CAST(:event_json AS jsonb), :expires_at "
                "WHERE EXISTS (SELECT 1 FROM trip_states WHERE trip_id = :trip_id "
                "AND user_id = :user_id AND destination_id = :destination_id AND expires_at > now())"
            ),
            {
                "run_id": str(event.run_id),
                "trip_id": str(event.trip_id),
                "user_id": self._subject,
                "destination_id": event.destination_id,
                "event_json": event.model_dump_json(),
                "expires_at": event.timestamp + timedelta(days=14),
            },
        )
        if getattr(result, "rowcount", None) != 1:
            raise ToolError("permission_denied", "trace")


class TraceRecorder:
    def __init__(self, context: RunContext, sink: TraceSink) -> None:
        self.context = context
        self._sink = sink

    async def record(
        self,
        event_type: Literal["model", "tool", "skill"],
        started: float,
        status: Literal["success", "error"],
        **metadata: Any,
    ) -> None:
        event = TraceEvent(
            **self.context.model_dump(),
            event_type=event_type,
            status=status,
            duration_ms=(perf_counter() - started) * 1000,
            **metadata,
        )
        await self._sink(event)
