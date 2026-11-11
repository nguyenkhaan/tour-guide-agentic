import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base_model import Base


class TripStateModel(Base):
    """Trip lifecycle record (UC-01, UC-02, UC-04, UC-06).

    Mirrors ``trip_states`` in docs/design/database.md; the full TripState
    payload lives in ``state_json`` and concurrency is guarded by ``version``
    (optimistic compare-and-swap at the service layer).
    """

    __tablename__ = "trip_states"

    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id"], ["users.user_id"], ondelete="CASCADE", name="fk_trip_states_user"
        ),
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR "
            "(end_date >= start_date AND (end_date - start_date) <= 4)",
            name="ck_trip_dates",
        ),
        CheckConstraint(
            "status IN ('draft', 'planned', 'in_progress', 'completed', 'cancelled')",
            name="ck_trip_status",
        ),
        CheckConstraint(
            "(status IN ('draft', 'cancelled')) OR "
            "(status IN ('planned', 'in_progress', 'completed') "
            "AND destination_id IS NOT NULL)",
            name="ck_trip_destination_by_status",
        ),
        CheckConstraint("version >= 1", name="ck_trip_version_positive"),
        # 0007: key for the same-owner/same-destination FKs of child tables.
        UniqueConstraint(
            "trip_id",
            "user_id",
            "destination_id",
            name="uq_trip_states_id_owner_destination",
        ),
        Index(
            "idx_trip_states_user_active",
            "user_id",
            text("updated_at DESC"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "idx_trip_states_user_dest",
            "user_id",
            "destination_id",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("idx_trip_states_expiry", "expires_at", "deleted_at"),
    )

    trip_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    destination_id: Mapped[str | None] = mapped_column(String(64))
    requested_destination: Mapped[str | None] = mapped_column(String(255))
    title: Mapped[str | None] = mapped_column(String(255))
    start_date: Mapped[date | None] = mapped_column(Date())
    end_date: Mapped[date | None] = mapped_column(Date())
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="draft", server_default=text("'draft'")
    )
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    state_json: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now() + interval '30 days'"),
    )
