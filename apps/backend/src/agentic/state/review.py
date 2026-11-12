"""Serializable UC-06 review state and validation helpers."""

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.api.dtos.review import (
    MAX_REVIEW_ROUNDS,
    REVIEWER_NAMES,
    ReviewerName,
    ReviewReportResponse,
)


class ReviewBoardState(BaseModel):
    """The review-shaped portion of ``TripStateModel.state_json``.

    The itinerary itself remains owned by UC-02.  This model only stores a
    serializable snapshot of reviewer outputs and never carries capabilities,
    raw model responses, or database/session objects.
    """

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
    """Return slot IDs from the documented ``Itinerary.days[].slots[]`` shape.

    A malformed itinerary produces no valid references; callers consequently
    reject every incoming finding rather than accepting an unverified pointer.
    """

    days = itinerary.get("days")
    if not isinstance(days, list):
        return frozenset()

    slot_refs: set[str] = set()
    for day in days:
        if not isinstance(day, Mapping):
            continue
        slots = day.get("slots")
        if not isinstance(slots, list):
            continue
        for slot in slots:
            if not isinstance(slot, Mapping):
                continue
            slot_id = slot.get("slot_id")
            if isinstance(slot_id, str) and slot_id:
                slot_refs.add(slot_id)
    return frozenset(slot_refs)


def validate_finding_slot_refs(
    reports: tuple[ReviewReportResponse, ...], itinerary: Mapping[str, Any]
) -> None:
    """Reject reports whose findings do not point at a persisted itinerary slot."""

    valid_refs = itinerary_slot_refs(itinerary)
    for report in reports:
        for finding in report.findings:
            if finding.slot_ref not in valid_refs:
                raise ValueError(
                    f"Finding slot_ref does not exist in itinerary: {finding.slot_ref}"
                )
