import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base_model import Base


class TripAlertModel(Base):
    __tablename__ = "trip_alerts"
    __table_args__ = (
        # 0007: alert belongs to a trip of the same owner and destination.
        ForeignKeyConstraint(
            ["trip_id", "user_id", "destination_id"],
            ["trip_states.trip_id", "trip_states.user_id", "trip_states.destination_id"],
            ondelete="CASCADE",
            name="fk_trip_alerts_trip_owner",
        ),
        CheckConstraint(
            "severity IN ('info', 'warning', 'critical')",
            name="ck_trip_alerts_severity",
        ),
        CheckConstraint(
            "status IN ('open', 'resolved', 'dismissed')",
            name="ck_trip_alerts_status",
        ),
        CheckConstraint(
            "(status = 'open' AND resolved_at IS NULL) OR "
            "(status IN ('resolved', 'dismissed') "
            "AND resolved_at IS NOT NULL AND resolved_at >= created_at)",
            name="ck_trip_alerts_resolved",
        ),
        Index("idx_trip_alerts_trip_created", "trip_id", text("created_at DESC")),
        Index(
            "idx_trip_alerts_owner_status",
            "user_id",
            "destination_id",
            "status",
        ),
    )

    trip_alert_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    trip_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    destination_id: Mapped[str] = mapped_column(String(64), nullable=False)
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    message: Mapped[str] = mapped_column(Text(), nullable=False)
    source_ref: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="open", server_default=text("'open'")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
