# Khai báo schema sự kiện trace và metadata được phép lưu.
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from src.agentic.trace.features import TraceFeature

ProviderName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
]
ModelName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=255),
]

TraceEventType = Literal[
    "workflow_step",
    "model_call",
    "tool_call",
    "skill_call",
    "validator_run",
    "review_finding",
    "approval_decision",
    "checkpoint",
    "compaction",
    "guardrail",
    "error",
]

TraceStatus = Literal["success", "error", "unavailable"]

TraceErrorCode = Literal[
    "timeout",
    "unavailable",
    "not_found",
    "invalid_data",
    "permission_denied",
    "conflict",
    "approval_required",
]


class TracePayload(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
    )

    status: TraceStatus
    duration_ms: float = Field(ge=0)

    code: TraceErrorCode | None = None
    retryable: bool | None = None

    tool_name: str | None = Field(default=None, min_length=1, max_length=64)
    permission: Literal["read", "write", "unknown"] | None = None
    arguments_redacted: dict[str, object] | None = Field(default=None, max_length=4)
    result_summary: dict[str, object] | None = Field(default=None, max_length=4)
    skill_name: str | None = Field(default=None, min_length=1, max_length=128)
    skill_version: str | None = Field(default=None, min_length=1, max_length=32)

    provider: ProviderName | None = None
    model: ModelName | None = None
    resolved_model: ModelName | None = None
    model_revision: str | None = Field(default=None, min_length=1, max_length=128)
    provider_request_id: str | None = Field(default=None, min_length=1, max_length=128)
    model_config_version: str | None = Field(
        default=None,
        min_length=1,
        max_length=32,
    )
    operation: str | None = Field(default=None, min_length=1, max_length=64)
    timeout_ms: int | None = Field(default=None, ge=1)
    retry_limit: int | None = Field(default=None, ge=0, le=1)
    attempt: int | None = Field(default=None, ge=1, le=2)
    retry_count: int | None = Field(default=None, ge=0, le=1)
    output_token_limit: int | None = Field(default=None, ge=1)
    prompt_chars: int | None = Field(default=None, ge=0)
    prompt_tokens: int | None = Field(default=None, ge=0)
    prompt_token_source: Literal["provider", "estimated"] | None = None
    round: int | None = Field(default=None, ge=0, le=4)

    input_tokens: int | None = Field(default=None, ge=0)
    cached_input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    token_source: Literal["provider", "estimated", "unavailable"] | None = None

    api_cost_usd: float | None = Field(default=None, ge=0)
    cost_status: Literal["provider", "estimated", "unavailable"] | None = None
    billing_tier: str | None = Field(default=None, min_length=1, max_length=64)
    price_card_version: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
    )

    source: str | None = Field(default=None, min_length=1, max_length=128)
    fetched_at: datetime | None = None
    cache_at: datetime | None = None
    fallback_used: bool | None = None
    data_status: str | None = Field(default=None, min_length=1, max_length=64)

    decision: str | None = Field(default=None, min_length=1, max_length=64)
    rule: str | None = Field(default=None, min_length=1, max_length=128)
    violation_refs: tuple[str, ...] | None = None
    citation_refs: tuple[str, ...] | None = None

    action: str | None = Field(default=None, min_length=1, max_length=64)
    state_version: int | None = Field(default=None, ge=1)
    checkpoint_ref: str | None = Field(default=None, min_length=1, max_length=128)

    tokens_before: int | None = Field(default=None, ge=0)
    tokens_after: int | None = Field(default=None, ge=0)
    summary_ref: str | None = Field(default=None, min_length=1, max_length=128)


class TraceEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: UUID = Field(default_factory=uuid4)
    parent_event_id: UUID | None = None
    run_id: UUID
    feature: TraceFeature = "unknown"
    trip_id: UUID | None = None
    user_id: str = Field(min_length=1, max_length=128)
    destination_id: str | None = Field(default=None, min_length=1, max_length=64)
    node: str = Field(min_length=1, max_length=64)
    event_type: TraceEventType
    payload: TracePayload
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
