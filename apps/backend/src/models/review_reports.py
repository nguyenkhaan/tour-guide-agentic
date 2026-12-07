import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base_model import Base


class ReviewReportModel(Base):
    __tablename__ = "review_reports"
    __table_args__ = (
        CheckConstraint(
            "reason IN ('spam', 'abuse', 'irrelevant', 'false_information', 'other')",
            name="ck_review_reports_reason",
        ),
        CheckConstraint(
            "status IN ('open', 'reviewing', 'resolved', 'rejected')",
            name="ck_review_reports_status",
        ),
        UniqueConstraint(
            "place_review_id",
            "reporter_user_id",
            name="uq_review_reports_review_reporter",
        ),
        Index("idx_review_reports_status_created", "status", "created_at"),
    )

    review_report_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    place_review_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("place_reviews.place_review_id", ondelete="CASCADE"),
        nullable=False,
    )
    reporter_user_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(32), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text())
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="open", server_default=text("'open'")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
