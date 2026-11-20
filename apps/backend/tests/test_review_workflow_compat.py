import unittest
from uuid import uuid4

from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.runnables import RunnableLambda

from src.agentic.model.contract import Output, StructuredRunnable
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.review.contract import ReviewerPromptInput, ReviewRequest
from src.agentic.workflows.review.generator import LangChainReviewerGenerator
from src.agentic.workflows.review.graph import ReviewAgent
from src.shared.review_dto import ReviewReportResponse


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


class FakeStructuredReviewModel:
    """Returns reviewer-specific structured outputs without a provider call."""

    def __init__(self, *, timeout_reviewer: str | None = None) -> None:
        self.timeout_reviewer = timeout_reviewer
        self.inputs: list[list[BaseMessage]] = []

    def structured(self, schema: type[Output]) -> StructuredRunnable:
        async def invoke(messages: list[BaseMessage]) -> dict[str, object]:
            self.inputs.append(messages)
            system = str(messages[0].content)
            reviewer = next(
                name
                for name in ("local_expert", "budget_checker", "safety_reviewer")
                if f"assigned role is {name}" in system
            )
            if reviewer == self.timeout_reviewer:
                raise TimeoutError()
            findings: list[dict[str, str]] = []
            if reviewer == "safety_reviewer":
                findings.append(
                    {
                        "slot_ref": "slot-1",
                        "severity": "high",
                        "rule": "restricted_area",
                        "message": "Restricted area is active.",
                        "suggestion": "Choose another slot.",
                    }
                )
            return {
                "raw": AIMessage(content=""),
                "parsed": {
                    "reviewer": reviewer,
                    "verdict": "request_changes" if findings else "approve",
                    "findings": findings,
                },
                "parsing_error": None,
            }

        return RunnableLambda(invoke)


def _traced_agent(
    model: FakeStructuredReviewModel,
) -> tuple[ReviewAgent, list[TraceEvent]]:
    context = AuthenticatedRunContext(
        user_id="user-a",
        trip_id=uuid4(),
        destination_id="da-lat",
    )
    events: list[TraceEvent] = []

    async def sink(event: TraceEvent) -> None:
        events.append(event)

    runtime = AgentRuntime(
        context=context,
        model=model,
        trace=TraceRecorder(context, sink),
        model_provider="test-provider",
        model_name="test-model",
    )
    return ReviewAgent(LangChainReviewerGenerator(runtime), runtime), events


def _request() -> ReviewRequest:
    return ReviewRequest(
        destination_id="da-lat",
        itinerary={"destination_id": "da-lat", "days": [{"slots": [{"slot_id": "slot-1"}]}]},
        verified_facts={"source_status": "verified"},
        review_round=1,
    )


def _request_with_private_fact() -> ReviewRequest:
    return ReviewRequest(
        destination_id="da-lat",
        itinerary={"destination_id": "da-lat", "days": [{"slots": [{"slot_id": "slot-1"}]}]},
        verified_facts={"private_marker": "PRIVATE_FACT_MUST_NOT_APPEAR_IN_TRACE"},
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

        with self.assertRaisesRegex(ValueError, "cross-destination POI"):
            ReviewRequest(
                destination_id="da-lat",
                itinerary={
                    "destination_id": "da-lat",
                    "days": [
                        {
                            "slots": [
                                {
                                    "slot_id": "slot-1",
                                    "poi_id": "nha-trang:poi:001",
                                    "destination_id": "nha-trang",
                                }
                            ]
                        }
                    ],
                },
                review_round=1,
            )

    async def test_reviewer_inputs_are_role_scoped_and_keep_null_cost_unverified(self) -> None:
        generator = FakeReviewerGenerator(
            {
                "local_expert": _report("local_expert"),
                "budget_checker": _report("budget_checker"),
                "safety_reviewer": _report("safety_reviewer"),
            }
        )
        request = ReviewRequest(
            destination_id="da-lat",
            itinerary={
                "destination_id": "da-lat",
                "days": [
                    {
                        "slots": [
                            {
                                "slot_id": "slot-1",
                                "poi_id": "da-lat:poi:002",
                                "cost_vnd": None,
                                "price_status": "unverified",
                                "travel_status": "unverified",
                                "is_outdoor": True,
                            }
                        ]
                    }
                ],
            },
            verified_facts={
                "knowledge": {"status": "no_evidence"},
                "restrictions": {"da-lat:poi:002": "unknown"},
                "mobility": "avoid steep steps",
                "weather_status": {"2026-12-01": "unavailable"},
            },
            review_round=1,
        )

        await ReviewAgent(generator).review(request)
        inputs = {item.reviewer: item.verified_facts for item in generator.inputs}
        self.assertEqual(inputs["budget_checker"]["costs"][0]["cost_vnd"], None)
        self.assertEqual(inputs["budget_checker"]["null_cost_semantics"], "unverified_not_zero")
        self.assertIn("poi_and_travel", inputs["local_expert"])
        self.assertNotIn("costs", inputs["local_expert"])
        self.assertEqual(inputs["safety_reviewer"]["mobility"], "avoid steep steps")
        self.assertEqual(inputs["safety_reviewer"]["restrictions"]["da-lat:poi:002"], "unknown")

    async def test_successful_reviewers_record_model_and_finding_traces_without_raw_facts(
        self,
    ) -> None:
        agent, events = _traced_agent(FakeStructuredReviewModel())

        result = await agent.review(_request_with_private_fact())

        self.assertEqual(result.missing_reviewers, ())
        self.assertEqual(
            sorted(event.node for event in events if event.event_type == "model_call"),
            ["budget_checker", "local_expert", "safety_reviewer"],
        )
        self.assertEqual(
            sorted(event.node for event in events if event.event_type == "review_finding"),
            ["budget_checker", "local_expert", "safety_reviewer"],
        )
        self.assertTrue(all(event.destination_id == "da-lat" for event in events))
        self.assertNotIn(
            "PRIVATE_FACT_MUST_NOT_APPEAR_IN_TRACE",
            "\n".join(event.model_dump_json() for event in events),
        )

    async def test_timeout_records_model_and_workflow_error_without_approval(self) -> None:
        agent, events = _traced_agent(FakeStructuredReviewModel(timeout_reviewer="budget_checker"))

        result = await agent.review(_request())

        self.assertEqual(result.missing_reviewers, ("budget_checker",))
        self.assertEqual(result.errors["budget_checker"].code, "timeout")
        budget_events = [event for event in events if event.node == "budget_checker"]
        self.assertEqual(
            [event.event_type for event in budget_events], ["model_call", "workflow_step"]
        )
        self.assertEqual(budget_events[0].payload.status, "error")
        self.assertEqual(budget_events[0].payload.code, "timeout")
        self.assertEqual(budget_events[1].payload.status, "unavailable")
        self.assertEqual(budget_events[1].payload.code, "timeout")
