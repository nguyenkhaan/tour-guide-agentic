import unittest
from datetime import date, time

from src.agentic.workflows.planning_review.graph import PlanningDraft, PlanningReviewAgent
from src.agentic.workflows.review.graph import ReviewWorkflowResult
from src.api.dtos.itinerary import (
    DayPlanDTO,
    ItineraryDTO,
    SlotDTO,
    ValidationResult,
    ValidationSummary,
)
from src.api.dtos.review import ReviewReportResponse


def _validation() -> ValidationResult:
    return ValidationResult(
        is_valid=True,
        status="valid",
        violations=(),
        summary=ValidationSummary(
            total_cost_vnd=0,
            has_incomplete_budget=False,
            total_activity_minutes={1: 60},
            total_walking_distance_m={1: 0},
            unverified_walking_legs=0,
        ),
    )


def _draft(slot_id: str) -> PlanningDraft:
    return PlanningDraft(
        itinerary=ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 12, 1),
                    slots=(
                        SlotDTO(
                            slot_id=slot_id,
                            poi_id="da-lat:poi:test",
                            destination_id="da-lat",
                            start_time=time(9),
                            end_time=time(10),
                        ),
                    ),
                ),
            ),
        )
    )


def _report(reviewer: str, verdict: str = "approve") -> ReviewReportResponse:
    findings = (
        ()
        if verdict == "approve"
        else (
            {
                "slot_ref": "slot-1",
                "severity": "medium",
                "rule": "budget",
                "message": "Budget needs revision.",
                "suggestion": "Replace the slot.",
            },
        )
    )
    return ReviewReportResponse.model_validate(
        {"reviewer": reviewer, "verdict": verdict, "findings": findings}
    )


class _Reviewer:
    def __init__(self) -> None:
        self.calls = 0

    async def review(self, _request) -> ReviewWorkflowResult:
        self.calls += 1
        reports = (
            _report("local_expert"),
            _report("budget_checker", "request_changes" if self.calls == 1 else "approve"),
            _report("safety_reviewer"),
        )
        return ReviewWorkflowResult(
            review_round=self.calls, reports=reports, missing_reviewers=(), errors={}
        )


class _Planner:
    def __init__(self) -> None:
        self.calls = 0

    async def revise_for_review_findings(self, draft, _reports, *, next_review_round: int):
        self.calls += 1
        self.assert_round = next_review_round
        return _draft("slot-2")


class _Validator:
    def validate(self, _itinerary) -> ValidationResult:
        return _validation()


class PlanningReviewOrchestrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_revises_once_then_runs_bounded_second_review(self) -> None:
        planner, reviewer = _Planner(), _Reviewer()
        result = await PlanningReviewAgent(planner, reviewer, _Validator()).coordinate(
            _draft("slot-1")
        )

        self.assertEqual(planner.calls, 1)
        self.assertEqual(planner.assert_round, 2)
        self.assertEqual(reviewer.calls, 2)
        self.assertEqual(result.review_rounds_completed, 2)
        self.assertFalse(result.requires_user_attention)
