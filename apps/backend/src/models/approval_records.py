import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base_model import Base


class ApprovalRecordModel(Base):
    """Single-use mock-booking approval token (Human Approval Gate); mirrors
    ``approval_records`` with a cascade delete on the owning trip."""

    __tablename__ = "approval_records"

    __table_args__ = (
        # 0007: approval belongs to a trip of the same owner and destination.
        ForeignKeyConstraint(
            ["trip_id", "user_id", "destination_id"],
            ["trip_states.trip_id", "trip_states.user_id", "trip_states.destination_id"],
            ondelete="CASCADE",
            name="fk_approval_records_trip_owner",
        ),
        ForeignKeyConstraint(
            ["user_id"], ["users.user_id"], ondelete="CASCADE", name="fk_approval_records_user"
        ),
        UniqueConstraint("user_id", "idempotency_key", name="uq_approval_idempotency"),
        CheckConstraint("action IN ('confirm', 'cancel')", name="ck_approval_action"),
        CheckConstraint(
            "(action = 'confirm' AND hold_id IS NOT NULL) OR "
            "(action = 'cancel' AND (booking_id IS NOT NULL OR hold_id IS NOT NULL))",
            name="ck_approval_target",
        ),
        CheckConstraint("displayed_price_vnd >= 0", name="ck_approval_price_non_negative"),
        CheckConstraint(
            "status IN ('pending', 'consumed', 'expired', 'revoked')",
            name="ck_approval_status",
        ),
        CheckConstraint(
            "(status = 'consumed') = (used_at IS NOT NULL)",
            name="ck_approval_records_used_at",
        ),
        CheckConstraint(
            "expires_at > created_at "
            "AND (used_at IS NULL OR (used_at >= created_at AND used_at <= expires_at))",
            name="ck_approval_records_lifetime",
        ),
        Index(
            "idx_approval_records_verify",
            "approval_id",
            "user_id",
            "destination_id",
            "status",
        ),
        Index(
            "idx_approval_records_trip",
            "trip_id",
            text("created_at DESC"),
        ),
        Index("idx_approval_records_expiry", "expires_at", "status"),
    )

    approval_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    trip_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    destination_id: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    hold_id: Mapped[str | None] = mapped_column(String(128))
    booking_id: Mapped[str | None] = mapped_column(String(128))
    displayed_price_vnd: Mapped[int] = mapped_column(BigInteger(), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", server_default=text("'pending'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now() + interval '10 minutes'"),
    )
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
