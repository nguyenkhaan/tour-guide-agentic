"""Community DTOs for place reviews, review reports, and moderation."""

from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from src.shared.trip_profile_dto import validate_non_blank

PlaceReviewStatusType = Literal["private", "pending", "public", "rejected", "hidden"]
ReviewReportReasonType = Literal["spam", "abuse", "irrelevant", "false_information", "other"]
ReviewReportStatusType = Literal["open", "reviewing", "resolved", "rejected"]
ModerationActionType = Literal["approve", "reject", "hide", "restore"]


class CreatePlaceReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: str = Field(min_length=1, max_length=64)
    poi_id: str = Field(min_length=1, max_length=128)
    rating: int | None = Field(default=None, ge=1, le=5, strict=True)
    body: str = Field(min_length=1, max_length=5000)

    @field_validator("destination_id", "poi_id", "body")
    @classmethod
    def validate_required_text(cls, value: str, info: ValidationInfo) -> str:
        field_name = info.field_name or "field"
        return validate_non_blank(value, field_name)


class UpdatePlaceReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    rating: int | None = Field(default=None, ge=1, le=5, strict=True)
    body: str | None = Field(default=None, min_length=1, max_length=5000)

    @field_validator("body")
    @classmethod
    def validate_optional_body(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "body")
        return value

    @model_validator(mode="after")
    def validate_update_fields(self) -> Self:
        if "body" not in self.model_fields_set and "rating" not in self.model_fields_set:
            raise ValueError("At least one of body or rating must be provided")
        if "body" in self.model_fields_set and self.body is None:
            raise ValueError("body must not be null")
        return self


class PlaceReviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    place_review_id: UUID
    user_id: str
    destination_id: str
    poi_id: str
    rating: int | None = None
    body: str
    status: PlaceReviewStatusType
    created_at: datetime
    updated_at: datetime


class PlaceReviewListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[PlaceReviewResponse] = Field(default_factory=list)


class CreateReviewReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    reason: ReviewReportReasonType
    detail: str | None = Field(default=None, min_length=1, max_length=2000)

    @field_validator("detail")
    @classmethod
    def validate_optional_detail(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "detail")
        return value


class ReviewReportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    review_report_id: UUID
    place_review_id: UUID
    reporter_user_id: str
    reason: ReviewReportReasonType
    detail: str | None = None
    status: ReviewReportStatusType
    created_at: datetime
    resolved_at: datetime | None = None


class ReviewReportListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[ReviewReportResponse] = Field(default_factory=list)


class UpdateReviewReportStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["reviewing", "resolved", "rejected"]


class ModerateReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    action: ModerationActionType
    reason: str | None = Field(default=None, min_length=1, max_length=1000)

    @field_validator("reason")
    @classmethod
    def validate_optional_reason(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "reason")
        return value


class ModerationLogResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    review_moderation_log_id: UUID
    place_review_id: UUID
    moderator_user_id: str
    action: ModerationActionType
    reason: str | None = None
    created_at: datetime


class ModerationLogListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[ModerationLogResponse] = Field(default_factory=list)
