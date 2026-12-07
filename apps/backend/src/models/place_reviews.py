import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base_model import Base


class PlaceReviewModel(Base):
    __tablename__ = "place_reviews"
    __table_args__ = (
        CheckConstraint(
            "rating IS NULL OR rating BETWEEN 1 AND 5",
            name="ck_place_reviews_rating",
        ),
        CheckConstraint(
            "status IN ('private', 'pending', 'public', 'rejected', 'hidden')",
            name="ck_place_reviews_status",
        ),
        Index(
            "idx_place_reviews_public_lookup",
            "destination_id",
            "poi_id",
            "status",
            text("created_at DESC"),
        ),
        Index("idx_place_reviews_user_created", "user_id", text("created_at DESC")),
    )

    place_review_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    destination_id: Mapped[str] = mapped_column(String(64), nullable=False)
    poi_id: Mapped[str] = mapped_column(String(128), nullable=False)
    rating: Mapped[int | None] = mapped_column(SmallInteger())
    body: Mapped[str] = mapped_column(Text(), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", server_default=text("'pending'")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
