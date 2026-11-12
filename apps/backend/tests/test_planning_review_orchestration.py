import unittest
from datetime import date, time

from src.agentic.workflows.planning_review.contract import PlanningDraft
from src.agentic.workflows.planning_review.graph import PlanningReviewAgent
from src.agentic.workflows.review.contract import ReviewerError, ReviewWorkflowResult
from src.api.dtos.itinerary import (
    ItineraryDTO,
    SlotDTO,
    ValidationResult,
    ValidationSummary,
)
from src.api.dtos.review import ReviewReportResponse


def _validation(*, is_valid: bool = True) -> ValidationResult:
    return ValidationResult(
        is_valid=is_valid,
        status="valid" if is_valid else "invalid",
        violations=(),
        summary=ValidationSummary(
            total_cost_vnd=0,
            has_incomplete_budget=False,
            total_activity_minutes={1: 60},
            total_walking_distance_m={1: 0},
            unverified_walking_legs=0,
        ),
    )


def _draft(slot_id: str = "slot-1") -> PlanningDraft:
    return PlanningDraft(
        itinerary=ItineraryDTO(
            destination_id="da-lat",
            days=(
                {
                    "day_number": 1,
                    "date": date(2026, 12, 1),
                    "slots": (
                        SlotDTO(
                            slot_id=slot_id,
                            poi_id="da-lat:poi:test",
                            destination_id="da-lat",
                            start_time=time(9),
                            end_time=time(10),
                        ),
                    ),
                },
            ), # type: ignore
        ),
        verified_facts={"facts_status": "verified"},
    )


def _report(
    reviewer: str, verdict: str = "approve", *, high_finding: bool = False
) -> ReviewReportResponse:
    return ReviewReportResponse.model_validate(
        {
            "reviewer": reviewer,
            "verdict": verdict,
            "findings": (
                [
                    {
                        "slot_ref": "slot-1",
                        "severity": "high",
                        "rule": "restricted_area",
                        "message": "The restricted area remains active.",
                        "suggestion": "Replace this slot.",
                    }
                ]
                if high_finding
                else []
            ),
        }
    )


def _review_result(
    *, change_requested: bool = False, timeout: bool = False
) -> ReviewWorkflowResult:
    reports = (
        _report("local_expert"),
        _report("budget_checker", "request_changes" if change_requested else "approve"),
        _report("safety_reviewer"),
    )
    if timeout:
        reports = (_report("local_expert"), _report("safety_reviewer"))
        return ReviewWorkflowResult(
            review_round=1,
            reports=reports,
            missing_reviewers=("budget_checker",),
            errors={
                "budget_checker": ReviewerError(
                    code="timeout", source="budget_checker", retryable=True
                )
            },
        )
    return ReviewWorkflowResult(
        review_round=1,
        reports=reports,
        missing_reviewers=(),
        errors={},
    )


class FakeValidator:
    def __init__(self, results: list[ValidationResult]) -> None:
        self._results = results
        self.calls = 0

    def validate(self, itinerary: ItineraryDTO) -> ValidationResult:
        self.calls += 1
        return self._results.pop(0)


class FakeReviewer:
    def __init__(self, results: list[ReviewWorkflowResult]) -> None:
        self._results = results
        self.requests: list[object] = []

    async def review(self, request: object) -> ReviewWorkflowResult:
        self.requests.append(request)
        return self._results.pop(0)


class FakePlanner:
    def __init__(self, revised: PlanningDraft) -> None:
        self.revised = revised
        self.calls: list[tuple[PlanningDraft, tuple[ReviewReportResponse, ...], int]] = []

    async def revise_for_review_findings(
        self,
        draft: PlanningDraft,
        reports: tuple[ReviewReportResponse, ...],
        *,
        next_review_round: int,
    ) -> PlanningDraft:
        self.calls.append((draft, reports, next_review_round))
        return self.revised


class PlanningReviewAgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_change_request_revises_then_runs_a_second_review_round(self) -> None:
        planner = FakePlanner(_draft("slot-2"))
        reviewer = FakeReviewer(
            [_review_result(change_requested=True), _review_result(change_requested=False)]
        )
        agent = PlanningReviewAgent(
            planner, reviewer, FakeValidator([_validation(), _validation()])
        )

        result = await agent.coordinate(_draft())

        self.assertEqual(len(reviewer.requests), 2)
        self.assertEqual(len(planner.calls), 1)
        self.assertEqual(planner.calls[0][2], 2)
        self.assertEqual(result.review_rounds_completed, 2)
        self.assertTrue(result.review_complete)
        self.assertFalse(result.requires_user_attention)

    async def test_timeout_stops_without_planner_revision_and_requires_attention(self) -> None:
        planner = FakePlanner(_draft("slot-2"))
        reviewer = FakeReviewer([_review_result(timeout=True)])
        agent = PlanningReviewAgent(planner, reviewer, FakeValidator([_validation()]))

        result = await agent.coordinate(_draft())

        self.assertEqual(len(planner.calls), 0)
        self.assertEqual(result.review_rounds_completed, 1)
        self.assertFalse(result.review_complete)
        self.assertTrue(result.requires_user_attention)

    async def test_invalid_validator_result_never_reaches_reviewers(self) -> None:
        planner = FakePlanner(_draft("slot-2"))
        reviewer = FakeReviewer([])
        agent = PlanningReviewAgent(planner, reviewer, FakeValidator([_validation(is_valid=False)]))

        result = await agent.coordinate(_draft())

        self.assertEqual(reviewer.requests, [])
        self.assertEqual(result.review_rounds_completed, 0)
        self.assertFalse(result.review_complete)
        self.assertTrue(result.requires_user_attention)

    async def test_high_finding_after_final_round_requires_user_attention(self) -> None:
        high_review = ReviewWorkflowResult(
            review_round=2,
            reports=(
                _report("local_expert"),
                _report("budget_checker"),
                _report("safety_reviewer", "request_changes", high_finding=True),
            ),
            missing_reviewers=(),
            errors={},
        )
        planner = FakePlanner(_draft("slot-2"))
        reviewer = FakeReviewer([_review_result(change_requested=True), high_review])
        agent = PlanningReviewAgent(
            planner, reviewer, FakeValidator([_validation(), _validation()])
        )

        result = await agent.coordinate(_draft())

        self.assertEqual(result.review_rounds_completed, 2)
        self.assertTrue(result.review_complete)
        self.assertTrue(result.unresolved_high_findings)
        self.assertTrue(result.requires_user_attention)
