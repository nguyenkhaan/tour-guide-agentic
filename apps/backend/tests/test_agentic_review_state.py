import unittest

from pydantic import ValidationError

from src.agentic.state.review import (
    ReviewBoardState,
    itinerary_slot_refs,
    validate_finding_slot_refs,
)
from src.shared.review_dto import ReviewFindingResponse, ReviewReportResponse


def _finding(slot_ref: str = "slot-1", severity: str = "high") -> ReviewFindingResponse:
    return ReviewFindingResponse(
        slot_ref=slot_ref,
        severity=severity,
        rule="restricted_area",
        message="The slot is in an active restricted area.",
        suggestion="Choose a verified alternative.",
    )


class ReviewDtoTests(unittest.TestCase):
    def test_rejects_an_unknown_reviewer(self) -> None:
        with self.assertRaises(ValidationError):
            ReviewReportResponse(
                reviewer="unknown_reviewer",
                verdict="approve",
            )

    def test_board_reports_missing_reviewers_and_high_finding(self) -> None:
        report = ReviewReportResponse(
            reviewer="safety_reviewer",
            verdict="request_changes",
            findings=(_finding(),),
        )
        board = ReviewBoardState(review_round=1, review_reports=(report,))
        self.assertEqual(board.missing_reviewers, ("local_expert", "budget_checker"))
        self.assertFalse(board.is_complete)
        self.assertTrue(board.has_high_findings)

    def test_duplicate_reviewer_is_rejected(self) -> None:
        report = ReviewReportResponse(
            reviewer="local_expert",
            verdict="request_changes",
            findings=(_finding(severity="low"),),
        )
        with self.assertRaises(ValidationError):
            ReviewBoardState(review_round=1, review_reports=(report, report))

    def test_findings_must_reference_existing_itinerary_slots(self) -> None:
        itinerary = {"days": [{"slots": [{"slot_id": "slot-1"}]}]}
        report = ReviewReportResponse(
            reviewer="local_expert",
            verdict="request_changes",
            findings=(_finding("unknown-slot", "medium"),),
        )
        self.assertEqual(itinerary_slot_refs(itinerary), frozenset({"slot-1"}))
        with self.assertRaisesRegex(ValueError, "unknown-slot"):
            validate_finding_slot_refs((report,), itinerary)
