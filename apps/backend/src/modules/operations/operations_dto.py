"""Operations DTOs for operator proposals, system configs, and audit access logs."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from src.shared.trip_profile_dto import validate_non_blank

OperatorProposalStatusType = Literal["pending", "approved", "rejected", "withdrawn"]
ReviewProposalActionType = Literal["approved", "rejected"]
AuditOutcomeType = Literal["allowed", "denied", "error"]


class EvalSuiteSummary(BaseModel):
    suite_id: str
    uc: str
    title: str
    status: Literal["passed", "failed", "not_ready", "skipped"]
    metrics: dict[str, float | int]


class EvalDashboardResponse(BaseModel):
    finished_at: str | None = None
    mode: str | None = None
    cases_total: int = 0
    cases_passed: int = 0
    suites: list[EvalSuiteSummary] = Field(default_factory=list)


EvalModeType = Literal["offline", "live"]
EvalJobStatusType = Literal["queued", "running", "completed", "failed"]
EvalJobCaseStatusType = Literal["pending", "running", "pass", "fail", "error", "skipped"]


class EvalCaseCatalogItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: str
    destination_id: str | None = None


class EvalSuiteCatalogItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    suite_id: str
    uc: str
    title: str
    status: Literal["ready", "planned"]
    modes: list[str] = Field(default_factory=list)
    min_cases: int = Field(ge=0)
    cases: list[EvalCaseCatalogItem] = Field(default_factory=list)


class EvalCatalogResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    suites: list[EvalSuiteCatalogItem] = Field(default_factory=list)


class StartEvalRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: EvalModeType = "live"
    suite_id: str | None = Field(default=None, min_length=1, max_length=64)
    case_ids: list[str] | None = None
    write_report: bool = True

    @field_validator("suite_id")
    @classmethod
    def validate_suite_id(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "suite_id")
        return value

    @field_validator("case_ids")
    @classmethod
    def validate_case_ids(cls, value: list[str] | None) -> list[str] | None:
        if value is not None:
            if not value:
                raise ValueError("case_ids must not be empty when provided")
            for item in value:
                validate_non_blank(item, "case_ids")
        return value


class EvalJobCaseProgress(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    suite_id: str
    uc: str
    case_id: str
    destination_id: str | None = None
    status: EvalJobCaseStatusType
    tokens: int | None = None
    cost_usd: float | None = None
    latency_ms: float | None = None
    run_id: str | None = None
    failures: list[str] = Field(default_factory=list)
    started_at: str | None = None
    finished_at: str | None = None


class EvalJobStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    job_id: str
    status: EvalJobStatusType
    mode: EvalModeType
    suite_id: str | None = None
    requested_case_ids: list[str] = Field(default_factory=list)
    started_at: str
    finished_at: str | None = None
    total_cases: int = 0
    completed_cases: int = 0
    passed_cases: int = 0
    failed_cases: int = 0
    error_cases: int = 0
    total_tokens: int = 0
    total_cost_usd: float | None = None
    mean_latency_ms: float | None = None
    current_suite_id: str | None = None
    current_case_id: str | None = None
    report_file: str | None = None
    error: str | None = None
    cases: list[EvalJobCaseProgress] = Field(default_factory=list)


class EvalJobListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[EvalJobStatusResponse] = Field(default_factory=list)


class CreateOperatorProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    proposal_type: str = Field(min_length=1, max_length=64)
    destination_id: str | None = Field(default=None, min_length=1, max_length=64)
    payload: dict[str, Any]
    rationale: str = Field(min_length=1, max_length=5000)

    @field_validator("proposal_type", "destination_id", "rationale")
    @classmethod
    def validate_text_fields(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is not None:
            field_name = info.field_name or "field"
            validate_non_blank(value, field_name)
        return value


class ReviewOperatorProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    action: ReviewProposalActionType
    rationale: str | None = Field(default=None, min_length=1, max_length=5000)

    @field_validator("rationale")
    @classmethod
    def validate_optional_rationale(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "rationale")
        return value


class OperatorProposalResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    operator_proposal_id: UUID
    submitted_by_user_id: str
    destination_id: str | None = None
    proposal_type: str
    payload: dict[str, Any]
    rationale: str
    status: OperatorProposalStatusType
    reviewed_by_user_id: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class OperatorProposalListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[OperatorProposalResponse] = Field(default_factory=list)


class SystemConfigUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    value_json: dict[str, Any]
    description: str = Field(min_length=1, max_length=1000)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        return validate_non_blank(value, "description")


class SystemConfigResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    config_key: str
    value_json: dict[str, Any]
    description: str
    updated_by_user_id: str
    updated_at: datetime


class SystemConfigListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[SystemConfigResponse] = Field(default_factory=list)


class AuditAccessLogResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    audit_access_log_id: UUID
    actor_user_id: str | None = None
    subject_user_id: str | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    outcome: AuditOutcomeType
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class AuditAccessLogListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[AuditAccessLogResponse] = Field(default_factory=list)
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


TraceUseCaseType = Literal["UC-01", "UC-02", "UC-03", "UC-04", "UC-06", "UC-07", "other"]
AdminTraceStatusType = Literal["success", "error", "unavailable"]


class AdminTraceEventResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: UUID
    run_id: str
    trip_id: UUID | None = None
    user_id: str | None = None
    destination_id: str | None = None
    node: str
    event_type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    expires_at: datetime
    matched_use_cases: list[TraceUseCaseType] = Field(default_factory=list)


class AdminTraceRunGroup(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: str
    trip_id: UUID | None = None
    user_id: str | None = None
    destination_id: str | None = None
    use_cases: list[TraceUseCaseType] = Field(default_factory=list)
    started_at: datetime
    ended_at: datetime
    total_duration_ms: float = Field(ge=0)
    event_count: int = Field(ge=0)
    model_call_count: int = Field(ge=0)
    tool_call_count: int = Field(ge=0)
    error_count: int = Field(ge=0)
    total_input_tokens: int = Field(ge=0)
    total_output_tokens: int = Field(ge=0)
    total_cached_input_tokens: int = Field(ge=0)
    total_api_cost_usd: float | None = Field(default=None, ge=0)
    status: AdminTraceStatusType = "success"
    events: list[AdminTraceEventResponse] = Field(default_factory=list)


class AdminTraceListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    runs: list[AdminTraceRunGroup] = Field(default_factory=list)
    uc_counts: dict[str, int] = Field(default_factory=dict)
    total_runs: int = Field(ge=0)
    total_events: int = Field(ge=0)
