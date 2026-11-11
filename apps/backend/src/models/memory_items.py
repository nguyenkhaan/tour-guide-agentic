import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base_model import Base


class MemoryItemModel(Base):
    """Long-term preference memory (UC-07); mirrors ``memory_items``."""

    __tablename__ = "memory_items"

    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id"], ["users.user_id"], ondelete="CASCADE", name="fk_memory_items_user"
        ),
        CheckConstraint(
            "(scope = 'global' AND destination_id IS NULL) OR "
            "(scope = 'destination' AND destination_id IS NOT NULL)",
            name="ck_memory_scope",
        ),
        CheckConstraint(
            "(sensitivity = 'normal') OR (sensitivity = 'sensitive' AND consent_at IS NOT NULL)",
            name="ck_memory_sensitivity",
        ),
        CheckConstraint(
            "kind IN ('dietary_allergy', 'food_preference', 'pace', "
            "'mobility', 'visited_poi', 'general_note')",
            name="ck_memory_kind",
        ),
        Index(
            "idx_memory_items_active_lookup",
            "user_id",
            "scope",
            "destination_id",
            "expires_at",
        ),
        Index("idx_memory_items_user_kind", "user_id", "kind"),
        Index("idx_memory_items_expiry", "expires_at"),
    )

    memory_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    scope: Mapped[str] = mapped_column(String(32), nullable=False)
    destination_id: Mapped[str | None] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(64), nullable=False)
    sensitivity: Mapped[str] = mapped_column(
        String(32), nullable=False, default="normal", server_default=text("'normal'")
    )
    value: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    source: Mapped[str] = mapped_column(Text(), nullable=False)
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
