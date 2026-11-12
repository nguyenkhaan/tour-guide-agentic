"""Bounded LangGraph coordination for one UC-06 review round."""

from typing import Literal, cast

from langgraph.graph import END, START, StateGraph

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.state.review_workflow import ReviewWorkflowState
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.review.contract import (
    ReviewerError,
    ReviewerGenerator,
    ReviewRequest,
    ReviewWorkflowResult,
)
from src.agentic.workflows.review.generator import LangChainReviewerGenerator
from src.agentic.workflows.review.nodes import create_reviewer_node
from src.api.dtos.review import REVIEWER_NAMES, ReviewerName, ReviewReportResponse


class ReviewAgent:
    """Runs exactly one read-only review round and never writes trip state."""

    def __init__(self, generator: ReviewerGenerator, trace: TraceRecorder | None = None) -> None:
        graph = StateGraph(ReviewWorkflowState)
        graph.add_node("local_expert", create_reviewer_node("local_expert", generator, trace))
        graph.add_node("budget_checker", create_reviewer_node("budget_checker", generator, trace))
        graph.add_node("safety_reviewer", create_reviewer_node("safety_reviewer", generator, trace))
        graph.add_node("assemble_result", assemble_result)
        graph.add_edge(START, "local_expert")
        graph.add_edge(START, "budget_checker")
        graph.add_edge(START, "safety_reviewer")
        graph.add_edge("local_expert", "assemble_result")
        graph.add_edge("budget_checker", "assemble_result")
        graph.add_edge("safety_reviewer", "assemble_result")
        graph.add_edge("assemble_result", END)
        self._graph = graph.compile()

    async def review(self, request: ReviewRequest) -> ReviewWorkflowResult:
        state = await self._graph.ainvoke({"request": request})
        return state["result"]


def assemble_result(state: ReviewWorkflowState) -> dict[str, object]:
    reports: list[ReviewReportResponse] = []
    errors: dict[ReviewerName, ReviewerError] = {}
    for reviewer in REVIEWER_NAMES:
        report = cast(ReviewReportResponse | None, state.get(f"{reviewer}_report"))
        if report is not None:
            reports.append(report)
        error = cast(ToolError | None, state.get(f"{reviewer}_error"))
        if error is not None:
            errors[reviewer] = ReviewerError.from_tool_error(error)

    report_tuple = tuple(reports)
    missing_reviewers: tuple[Literal['local_expert'] | Literal['budget_checker'] | Literal['safety_reviewer'], ...] = tuple(
        reviewer
        for reviewer in REVIEWER_NAMES
        if reviewer not in {report.reviewer for report in report_tuple}
    )
    return {
        "result": ReviewWorkflowResult(
            review_round=state["request"].review_round,
            reports=report_tuple,
            missing_reviewers=missing_reviewers,
            errors=errors,
        )
    }


def create_review_agent(runtime: AgentRuntime) -> ReviewAgent:
    """Production factory: model and trace remain request-scoped in FastAPI."""

    return ReviewAgent(LangChainReviewerGenerator(runtime), runtime.trace)
