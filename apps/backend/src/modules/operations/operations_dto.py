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
