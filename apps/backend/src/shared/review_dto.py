"""Public UC-06 itinerary-review contracts.

These models are intentionally separate from community moderation reports.
"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.shared.destination_dto import DestinationId

ReviewerName = Literal["local_expert", "budget_checker", "safety_reviewer"]
ReviewVerdict = Literal["approve", "request_changes"]
FindingSeverity = Literal["low", "medium", "high"]
REVIEWER_NAMES: tuple[ReviewerName, ...] = (
    "local_expert",
    "budget_checker",
    "safety_reviewer",
)
MAX_REVIEW_ROUNDS = 2


class ReviewFindingResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    slot_ref: str = Field(min_length=1, max_length=128)
    severity: FindingSeverity
    rule: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=2_000)
    suggestion: str = Field(min_length=1, max_length=2_000)


class ItineraryReviewReportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    reviewer: ReviewerName
    verdict: ReviewVerdict
    findings: tuple[ReviewFindingResponse, ...] = ()


ReviewReportResponse = ItineraryReviewReportResponse


class ReviewStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    destination_id: DestinationId
    version: int = Field(ge=1)
    review_round: int = Field(ge=0, le=MAX_REVIEW_ROUNDS)
    completion_status: Literal["complete", "incomplete"]
    reports: tuple[ReviewReportResponse, ...] = ()
    missing_reviewers: tuple[ReviewerName, ...] = ()
    has_high_findings: bool
