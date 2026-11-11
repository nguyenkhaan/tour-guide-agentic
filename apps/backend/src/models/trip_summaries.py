import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base_model import Base


class TripSummaryModel(Base):
    __tablename__ = "trip_summaries"
    __table_args__ = (
        CheckConstraint(
            "generated_from_version >= 1", name="ck_trip_summaries_version"
        ),
        Index(
            "idx_trip_summaries_owner_created",
            "user_id",
            "destination_id",
            text("created_at DESC"),
        ),
    )

    trip_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trip_states.trip_id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    destination_id: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(Text(), nullable=False)
    generated_from_version: Mapped[int] = mapped_column(Integer(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
