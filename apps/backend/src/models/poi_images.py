import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base_model import Base, PoiImageStatus


class PoiImageModel(Base):
    """Verified POI image metadata stored per destination and POI."""

    __tablename__ = "poi_images"
    __table_args__ = (
        CheckConstraint(
            "image_status IN ('verified', 'unverified', 'unavailable')",
            name="ck_poi_images_status",
        ),
        CheckConstraint(
            "image_status <> 'verified' OR ("
            "(image_url IS NOT NULL OR object_key IS NOT NULL) "
            "AND source_url IS NOT NULL "
            "AND license IS NOT NULL "
            "AND verified_at IS NOT NULL"
            ")",
            name="ck_poi_images_verified_requires_source",
        ),
        CheckConstraint("display_order >= 0", name="ck_poi_images_display_order"),
        Index(
            "idx_poi_images_dest_poi",
            "destination_id",
            "poi_id",
            text("is_primary DESC"),
            text("display_order ASC"),
        ),
        Index(
            "uq_poi_images_primary_per_poi",
            "destination_id",
            "poi_id",
            unique=True,
            postgresql_where=text("is_primary = TRUE"),
        ),
    )

    poi_image_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    destination_id: Mapped[str] = mapped_column(String(64), nullable=False)
    poi_id: Mapped[str] = mapped_column(String(128), nullable=False)
    image_url: Mapped[str | None] = mapped_column(Text())
    object_key: Mapped[str | None] = mapped_column(String(500))
    caption_vi: Mapped[str | None] = mapped_column(Text())
    caption_en: Mapped[str | None] = mapped_column(Text())
    source_url: Mapped[str | None] = mapped_column(Text())
    license: Mapped[str | None] = mapped_column(String(128))
    attribution: Mapped[str | None] = mapped_column(String(255))
    image_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=PoiImageStatus.UNVERIFIED.value,
        server_default=text("'unverified'"),
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_primary: Mapped[bool] = mapped_column(
        Boolean(), nullable=False, default=False, server_default=text("false")
    )
    display_order: Mapped[int] = mapped_column(
        Integer(), nullable=False, default=0, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
