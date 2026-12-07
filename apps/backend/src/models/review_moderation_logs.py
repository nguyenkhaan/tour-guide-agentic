import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base_model import Base


class ReviewModerationLogModel(Base):
    __tablename__ = "review_moderation_logs"
    __table_args__ = (
        CheckConstraint(
            "action IN ('approve', 'reject', 'hide', 'restore')",
            name="ck_review_moderation_logs_action",
        ),
        Index(
            "idx_review_moderation_logs_review_created",
            "place_review_id",
            "created_at",
        ),
        Index(
            "idx_review_moderation_logs_moderator_created",
            "moderator_user_id",
            text("created_at DESC"),
        ),
    )

    review_moderation_log_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True
    )
    place_review_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("place_reviews.place_review_id", ondelete="CASCADE"),
        nullable=False,
    )
    moderator_user_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("users.user_id"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
