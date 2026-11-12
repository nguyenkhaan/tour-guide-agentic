"""Serializable LangGraph state for planner ↔ reviewer coordination."""

from typing import NotRequired, TypedDict

from src.agentic.workflows.planning_review.contract import (
    PlanningDraft,
    PlanningReviewResult,
)
from src.agentic.workflows.review.contract import ReviewWorkflowResult
from src.api.dtos.itinerary import ValidationResult


class PlanningReviewState(TypedDict):
    current_draft: PlanningDraft
    review_round: int
    review_results: tuple[ReviewWorkflowResult, ...]
    validation: NotRequired[ValidationResult]
    latest_review: NotRequired[ReviewWorkflowResult]
    result: NotRequired[PlanningReviewResult]
