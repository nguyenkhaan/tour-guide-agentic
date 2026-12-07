from enum import StrEnum

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Declarative base for all persistence models.

    Constraint and index names are declared explicitly on every model so they
    match the DDL in docs/design/database.md and migrations/0001_init.sql
    exactly; no automatic naming convention is layered on top.
    """


class UserRole(StrEnum):
    USER = "user"
    OPERATOR = "operator"
    ADMIN = "admin"


class UserStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"
    BANNED = "banned"


class AgentSessionStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


class TripStateStatus(StrEnum):
    DRAFT = "draft"
    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class MemoryScope(StrEnum):
    GLOBAL = "global"
    DESTINATION = "destination"


class MemorySensitivity(StrEnum):
    NORMAL = "normal"
    SENSITIVE = "sensitive"


class MemoryKind(StrEnum):
    DIETARY_ALLERGY = "dietary_allergy"
    FOOD_PREFERENCE = "food_preference"
    PACE = "pace"
    MOBILITY = "mobility"
    VISITED_POI = "visited_poi"
    GENERAL_NOTE = "general_note"


class ApprovalAction(StrEnum):
    CONFIRM = "confirm"
    CANCEL = "cancel"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    CONSUMED = "consumed"
    EXPIRED = "expired"
    REVOKED = "revoked"


class TraceEventType(StrEnum):
    WORKFLOW_STEP = "workflow_step"
    MODEL_CALL = "model_call"
    TOOL_CALL = "tool_call"
    SKILL_CALL = "skill_call"
    VALIDATOR_RUN = "validator_run"
    REVIEW_FINDING = "review_finding"
    APPROVAL_DECISION = "approval_decision"
    CHECKPOINT = "checkpoint"
    COMPACTION = "compaction"
    GUARDRAIL = "guardrail"
    ERROR = "error"


class TripAlertSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class TripAlertStatus(StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class PlaceReviewStatus(StrEnum):
    PRIVATE = "private"
    PENDING = "pending"
    PUBLIC = "public"
    REJECTED = "rejected"
    HIDDEN = "hidden"


class ReviewReportReason(StrEnum):
    SPAM = "spam"
    ABUSE = "abuse"
    IRRELEVANT = "irrelevant"
    FALSE_INFORMATION = "false_information"
    OTHER = "other"


class ReviewReportStatus(StrEnum):
    OPEN = "open"
    REVIEWING = "reviewing"
    RESOLVED = "resolved"
    REJECTED = "rejected"


class ReviewModerationAction(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    HIDE = "hide"
    RESTORE = "restore"


class OperatorProposalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class AuditOutcome(StrEnum):
    ALLOWED = "allowed"
    DENIED = "denied"
    ERROR = "error"


class PoiImageStatus(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    UNAVAILABLE = "unavailable"
