import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base_model import Base


class AuditAccessLogModel(Base):
    __tablename__ = "audit_access_logs"
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('allowed', 'denied', 'error')",
            name="ck_audit_access_logs_outcome",
        ),
        Index(
            "idx_audit_access_logs_actor_created",
            "actor_user_id",
            text("created_at DESC"),
        ),
        Index(
            "idx_audit_access_logs_subject_created",
            "subject_user_id",
            text("created_at DESC"),
        ),
        Index(
            "idx_audit_access_logs_resource_created",
            "resource_type",
            "resource_id",
            text("created_at DESC"),
        ),
    )

    audit_access_log_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True
    )
    actor_user_id: Mapped[str | None] = mapped_column(String(128))
    subject_user_id: Mapped[str | None] = mapped_column(String(128))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(128))
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
