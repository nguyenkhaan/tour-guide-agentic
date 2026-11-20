"""Serializable UC-06 review-state helpers."""

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.shared.review_dto import (
    MAX_REVIEW_ROUNDS,
    REVIEWER_NAMES,
    ReviewerName,
    ReviewReportResponse,
)


class ReviewBoardState(BaseModel):
    """Serializable review snapshot stored with an itinerary state."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    review_round: int = Field(default=0, ge=0, le=MAX_REVIEW_ROUNDS)
    review_reports: tuple[ReviewReportResponse, ...] = ()

    @model_validator(mode="after")
    def _one_report_per_reviewer(self) -> "ReviewBoardState":
        reviewers = [report.reviewer for report in self.review_reports]
        if len(reviewers) != len(set(reviewers)):
            raise ValueError("A review round can contain only one report per reviewer")
        return self

    @property
    def missing_reviewers(self) -> tuple[ReviewerName, ...]:
        reported = {report.reviewer for report in self.review_reports}
        return tuple(reviewer for reviewer in REVIEWER_NAMES if reviewer not in reported)

    @property
    def is_complete(self) -> bool:
        return self.review_round > 0 and not self.missing_reviewers

    @property
    def has_high_findings(self) -> bool:
        return any(
            finding.severity == "high"
            for report in self.review_reports
            for finding in report.findings
        )


def itinerary_slot_refs(itinerary: Mapping[str, Any]) -> frozenset[str]:
    days = itinerary.get("days")
    if not isinstance(days, list):
        return frozenset()
    return frozenset(
        slot["slot_id"]
        for day in days
        if isinstance(day, Mapping) and isinstance(day.get("slots"), list)
        for slot in day["slots"]
        if isinstance(slot, Mapping)
        and isinstance(slot.get("slot_id"), str)
        and bool(slot["slot_id"])
    )


def validate_finding_slot_refs(
    reports: tuple[ReviewReportResponse, ...], itinerary: Mapping[str, Any]
) -> None:
    valid_refs = itinerary_slot_refs(itinerary)
    for report in reports:
        for finding in report.findings:
            if finding.slot_ref not in valid_refs:
                raise ValueError(f"Unknown review slot_ref: {finding.slot_ref}")
