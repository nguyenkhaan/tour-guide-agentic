import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base_model import Base


class TraceEventModel(Base):
    """Append-only agent execution trace (observability, eval runner); mirrors
    ``trace_events``. Payload must be redacted before insert (no PII, raw
    approval tokens, secrets, or precise coordinates)."""

    __tablename__ = "trace_events"

    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id"], ["users.user_id"], ondelete="CASCADE", name="fk_trace_events_user"
        ),
        CheckConstraint(
            "event_type IN ("
            "'workflow_step', 'model_call', 'tool_call', 'skill_call', "
            "'validator_run', 'review_finding', 'approval_decision', "
            "'checkpoint', 'compaction', 'guardrail', 'error')",
            name="ck_trace_event_type",
        ),
        # 0007: a trace attached to a trip always has an owner.
        CheckConstraint(
            "trip_id IS NULL OR user_id IS NOT NULL",
            name="ck_trace_events_trip_owner",
        ),
        CheckConstraint(
            "feature IN ('chatbot', 'trip_assistant', 'trip_companion', "
            "'trip_profile', 'trip_suggestions', 'itinerary', 'narration', "
            "'incident', 'booking', 'memory', 'unknown')",
            name="ck_trace_events_feature",
        ),
        Index("idx_trace_events_run", "run_id", text("created_at ASC")),
        Index(
            "idx_trace_events_trip",
            "trip_id",
            text("created_at ASC"),
            postgresql_where=text("trip_id IS NOT NULL"),
        ),
        Index(
            "idx_trace_events_user_dest",
            "user_id",
            "destination_id",
            text("created_at DESC"),
        ),
        Index("idx_trace_events_expiry", "expires_at"),
        Index(
            "idx_trace_events_owner_feature_created",
            "user_id",
            "feature",
            text("created_at DESC"),
            text("event_id DESC"),
        ),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    run_id: Mapped[str] = mapped_column(String(128), nullable=False)
    feature: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'unknown'")
    )
    trip_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[str | None] = mapped_column(String(128))
    destination_id: Mapped[str | None] = mapped_column(String(64))
    node: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now() + interval '14 days'"),
    )
