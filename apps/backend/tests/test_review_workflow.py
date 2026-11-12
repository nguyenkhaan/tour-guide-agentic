import unittest

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.review.contract import ReviewerPromptInput, ReviewRequest
from src.agentic.workflows.review.graph import ReviewAgent
from src.api.dtos.review import ReviewReportResponse


class FakeReviewerGenerator:
    def __init__(self, responses: dict[str, ReviewReportResponse | ToolError]) -> None:
        self._responses = responses
        self.inputs: list[ReviewerPromptInput] = []

    async def review(
        self, reviewer: str, prompt_input: ReviewerPromptInput
    ) -> ReviewReportResponse:
        self.inputs.append(prompt_input)
        response = self._responses[reviewer]
        if isinstance(response, ToolError):
            raise response
        return response


def _request() -> ReviewRequest:
    return ReviewRequest(
        destination_id="da-lat",
        itinerary={"destination_id": "da-lat", "days": [{"slots": [{"slot_id": "slot-1"}]}]},
        verified_facts={"source_status": "verified"},
        review_round=1,
    )


def _report(
    reviewer: str, *, with_finding: bool = False, slot_ref: str = "slot-1"
) -> ReviewReportResponse:
    return ReviewReportResponse.model_validate(
        {
            "reviewer": reviewer,
            "verdict": "request_changes" if with_finding else "approve",
            "findings": (
                [
                    {
                        "slot_ref": slot_ref,
                        "severity": "high",
                        "rule": "restricted_area",
                        "message": "Restricted area is active.",
                        "suggestion": "Choose another slot.",
                    }
                ]
                if with_finding
                else []
            ),
        }
    )


class ReviewWorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def test_runs_all_reviewers_and_returns_reports_in_canonical_order(self) -> None:
        generator = FakeReviewerGenerator(
            {
                "local_expert": _report("local_expert"),
                "budget_checker": _report("budget_checker"),
                "safety_reviewer": _report("safety_reviewer", with_finding=True),
            }
        )
        result = await ReviewAgent(generator).review(_request())

        self.assertEqual(
            [report.reviewer for report in result.reports],
            ["local_expert", "budget_checker", "safety_reviewer"],
        )
        self.assertEqual(result.missing_reviewers, ())
        self.assertEqual(result.errors, {})
        self.assertEqual(len(generator.inputs), 3)
        self.assertTrue(all(item.destination_id == "da-lat" for item in generator.inputs))

    async def test_timeout_is_explicit_not_an_approval(self) -> None:
        generator = FakeReviewerGenerator(
            {
                "local_expert": _report("local_expert"),
                "budget_checker": ToolError("timeout", "budget_checker", retryable=True),
                "safety_reviewer": _report("safety_reviewer"),
            }
        )
        result = await ReviewAgent(generator).review(_request())

        self.assertEqual(result.missing_reviewers, ("budget_checker",))
        self.assertEqual(result.errors["budget_checker"].code, "timeout")
        self.assertNotIn("budget_checker", [report.reviewer for report in result.reports])

    async def test_invalid_slot_reference_is_rejected_as_missing_review(self) -> None:
        invalid = _report("safety_reviewer", with_finding=True, slot_ref="unknown-slot")
        generator = FakeReviewerGenerator(
            {
                "local_expert": _report("local_expert"),
                "budget_checker": _report("budget_checker"),
                "safety_reviewer": invalid,
            }
        )
        result = await ReviewAgent(generator).review(_request())

        self.assertEqual(result.missing_reviewers, ("safety_reviewer",))
        self.assertEqual(result.errors["safety_reviewer"].code, "invalid_data")

    async def test_request_rejects_cross_destination_itinerary(self) -> None:
        with self.assertRaises(ValueError):
            ReviewRequest(
                destination_id="da-lat",
                itinerary={
                    "destination_id": "nha-trang",
                    "days": [{"slots": [{"slot_id": "slot-1"}]}],
                },
                review_round=1,
            )
