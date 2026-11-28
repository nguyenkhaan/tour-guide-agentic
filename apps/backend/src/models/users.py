from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base_model import Base


class UserModel(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'operator', 'admin')", name="ck_users_role"),
        CheckConstraint("status IN ('active', 'disabled', 'banned')", name="ck_users_status"),
        CheckConstraint(
            "email = lower(btrim(email)) AND char_length(email) >= 3 "
            "AND position('@' IN email) > 1",
            name="ck_users_email_normalized",
        ),
        CheckConstraint("char_length(password_hash) >= 32", name="ck_users_password_hash_length"),
        CheckConstraint("updated_at >= created_at", name="ck_users_timestamps"),
        Index("idx_users_email", "email"),
    )

    user_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text(), nullable=False)
    role: Mapped[str] = mapped_column(
        String(32), nullable=False, default="user", server_default=text("'user'")
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="active", server_default=text("'active'")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    password_reset_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
