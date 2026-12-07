import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base_model import Base


class UserSessionModel(Base):
    __tablename__ = "user_sessions"
    __table_args__ = (
        CheckConstraint(
            "char_length(refresh_token_hash) >= 32",
            name="ck_user_sessions_refresh_token_hash_length",
        ),
        CheckConstraint("expires_at > created_at", name="ck_user_sessions_expiry"),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at", name="ck_user_sessions_revoked"
        ),
        CheckConstraint(
            "last_used_at IS NULL OR last_used_at >= created_at",
            name="ck_user_sessions_last_used",
        ),
        Index("idx_user_sessions_user_expiry", "user_id", "expires_at"),
        Index("idx_user_sessions_expiry", "expires_at"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    refresh_token_hash: Mapped[str] = mapped_column(Text(), nullable=False, unique=True)
    device_label: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
