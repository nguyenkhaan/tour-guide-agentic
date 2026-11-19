"""Serializable LangGraph state for one UC-06 reviewer round."""

from typing import NotRequired, TypedDict

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.review.contract import ReviewRequest, ReviewWorkflowResult
from src.shared.review_dto import ReviewReportResponse


class ReviewWorkflowState(TypedDict):
    request: ReviewRequest
    local_expert_report: NotRequired[ReviewReportResponse]
    budget_checker_report: NotRequired[ReviewReportResponse]
    safety_reviewer_report: NotRequired[ReviewReportResponse]
    local_expert_error: NotRequired[ToolError]
    budget_checker_error: NotRequired[ToolError]
    safety_reviewer_error: NotRequired[ToolError]
    result: NotRequired[ReviewWorkflowResult]
