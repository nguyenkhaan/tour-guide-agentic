"""Read-only reviewer nodes and safe coordination trace events."""

from time import perf_counter

from src.agentic.state.review import validate_finding_slot_refs
from src.agentic.state.review_workflow import ReviewWorkflowState
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.review.contract import ReviewerGenerator, ReviewerPromptInput
from src.shared.review_dto import ReviewerName, ReviewReportResponse


def create_reviewer_node(
    reviewer: ReviewerName,
    generator: ReviewerGenerator,
    trace: TraceRecorder | None = None,
):
    """Create a node that returns a report or explicit missing-reviewer error."""

    async def review(state: ReviewWorkflowState) -> dict[str, object]:
        started = perf_counter()
        request = state["request"]
        try:
            report = await generator.review(
                reviewer,
                ReviewerPromptInput(
                    reviewer=reviewer,
                    destination_id=request.destination_id,
                    itinerary=request.itinerary,
                    verified_facts=request.verified_facts,
                    review_round=request.review_round,
                ),
            )
            if report.reviewer != reviewer:
                raise ToolError("invalid_data", reviewer)
            validate_finding_slot_refs((report,), request.itinerary)
        except ToolError as tool_error:
            if trace is not None:
                await trace.record(
                    node=reviewer,
                    event_type="workflow_step",
                    started=started,
                    status="unavailable" if tool_error.retryable else "error",
                    metadata={
                        "action": "review",
                        "code": tool_error.code,
                        "retryable": tool_error.retryable,
                    },
                )
            return {f"{reviewer}_error": tool_error}
        except ValueError:
            invalid_output_error = ToolError("invalid_data", reviewer)
            if trace is not None:
                await trace.record(
                    node=reviewer,
                    event_type="workflow_step",
                    started=started,
                    status="error",
                    metadata={"action": "review", "code": invalid_output_error.code},
                )
            return {f"{reviewer}_error": invalid_output_error}

        if trace is not None:
            await _record_review_trace(trace, reviewer, report, started)
        return {f"{reviewer}_report": report}

    return review


async def _record_review_trace(
    trace: TraceRecorder,
    reviewer: ReviewerName,
    report: ReviewReportResponse,
    started: float,
) -> None:
    if not report.findings:
        await trace.record(
            node=reviewer,
            event_type="review_finding",
            started=started,
            status="success",
            metadata={"decision": report.verdict, "action": "review"},
        )
        return
    for finding in report.findings:
        await trace.record(
            node=reviewer,
            event_type="review_finding",
            started=started,
            status="success",
            metadata={
                "decision": report.verdict,
                "rule": finding.rule,
                "violation_refs": (finding.slot_ref,),
                "action": "review",
            },
        )
