import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base_model import Base


class AgentSessionModel(Base):
    __tablename__ = "agent_sessions"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'archived')", name="ck_agent_sessions_status"),
        CheckConstraint(
            "kind IN ('place_qa', 'trip_companion', 'assistant_chat')",
            name="ck_agent_sessions_kind",
        ),
        CheckConstraint(
            "kind <> 'trip_companion' OR trip_id IS NOT NULL",
            name="ck_agent_sessions_companion_trip",
        ),
        CheckConstraint(
            "kind <> 'assistant_chat' OR (trip_id IS NULL AND destination_id IS NULL)",
            name="ck_agent_sessions_assistant_no_trip",
        ),
        CheckConstraint(
            "(status = 'archived') = (archived_at IS NOT NULL)",
            name="ck_agent_sessions_archived",
        ),
        CheckConstraint(
            "trip_id IS NULL OR destination_id IS NOT NULL",
            name="ck_agent_sessions_trip_destination",
        ),
        ForeignKeyConstraint(
            ["trip_id", "user_id", "destination_id"],
            ["trip_states.trip_id", "trip_states.user_id", "trip_states.destination_id"],
            ondelete="CASCADE",
            name="fk_agent_sessions_trip_owner",
        ),
        UniqueConstraint("agent_session_id", "user_id", name="uq_agent_sessions_id_owner"),
        Index("idx_agent_sessions_user_updated", "user_id", text("updated_at DESC")),
        Index(
            "idx_agent_sessions_user_destination_updated",
            "user_id",
            "destination_id",
            text("updated_at DESC"),
        ),
        Index(
            "uq_agent_sessions_trip_companion_active",
            "user_id",
            "trip_id",
            unique=True,
            postgresql_where=text("kind = 'trip_companion' AND status = 'active'"),
        ),
        Index(
            "idx_agent_sessions_user_trip_updated",
            "user_id",
            "trip_id",
            text("updated_at DESC"),
        ),
    )

    agent_session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    destination_id: Mapped[str | None] = mapped_column(String(64))
    trip_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(
        String(32), nullable=False, default="place_qa", server_default=text("'place_qa'")
    )
    title: Mapped[str | None] = mapped_column(String(255))
    summary: Mapped[str | None] = mapped_column(Text())
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="active", server_default=text("'active'")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
