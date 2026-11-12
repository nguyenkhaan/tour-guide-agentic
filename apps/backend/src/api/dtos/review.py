"""Public DTOs for the UC-06 itinerary review board.

These contracts deliberately describe agent findings, not the unrelated
community-review moderation models in :mod:`src.models.review_reports`.
"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.api.dtos.destination import DestinationId

ReviewerName = Literal["local_expert", "budget_checker", "safety_reviewer"]
ReviewVerdict = Literal["approve", "request_changes"]
FindingSeverity = Literal["low", "medium", "high"]
ReviewCompletionStatus = Literal["complete", "incomplete"]

REVIEWER_NAMES: tuple[ReviewerName, ...] = (
    "local_expert",
    "budget_checker",
    "safety_reviewer",
)
MAX_REVIEW_ROUNDS = 2


class ReviewFindingResponse(BaseModel):
    """One reviewer finding tied to a concrete itinerary slot."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    slot_ref: str = Field(min_length=1, max_length=128)
    severity: FindingSeverity
    rule: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=2_000)
    suggestion: str = Field(min_length=1, max_length=2_000)


class ReviewReportResponse(BaseModel):
    """Validated output from exactly one read-only reviewer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    reviewer: ReviewerName
    verdict: ReviewVerdict
    findings: tuple[ReviewFindingResponse, ...] = ()


class ReviewStatusResponse(BaseModel):
    """Safe UC-06 status returned for one owner-scoped trip."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    destination_id: DestinationId
    version: int = Field(ge=1)
    review_round: int = Field(ge=0, le=MAX_REVIEW_ROUNDS)
    completion_status: ReviewCompletionStatus
    reports: tuple[ReviewReportResponse, ...] = ()
    missing_reviewers: tuple[ReviewerName, ...] = ()
    has_high_findings: bool
