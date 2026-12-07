"""Contracts for connecting a UC-02 planner to the UC-06 review board."""

from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from src.agentic.workflows.review.contract import ReviewRequest, ReviewWorkflowResult
from src.shared.itinerary_dto import ItineraryDTO, ValidationResult
from src.shared.review_dto import MAX_REVIEW_ROUNDS, ReviewReportResponse


class PlanningDraft(BaseModel):
    """Planner-owned itinerary and source-backed facts for one review attempt."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    itinerary: ItineraryDTO
    verified_facts: dict[str, Any] = Field(default_factory=dict)


class PlannerRevision(Protocol):
    """The narrow adapter required from UC-02's planner implementation."""

    async def revise_for_review_findings(
        self,
        draft: PlanningDraft,
        reports: tuple[ReviewReportResponse, ...],
        *,
        next_review_round: int,
    ) -> PlanningDraft: ...


class ItineraryValidation(Protocol):
    """Deterministic validator boundary; never delegated to a model."""

    def validate(self, itinerary: ItineraryDTO) -> ValidationResult: ...


class ReviewRoundRunner(Protocol):
    """Narrow surface of the UC-06 graph needed by this coordinator."""

    async def review(self, request: ReviewRequest) -> ReviewWorkflowResult: ...


class PlanningReviewResult(BaseModel):
    """Outcome after zero, one, or two reviewer rounds.

    It remains an in-memory workflow result. The FastAPI workflow facade is
    responsible for persisting its final reports through TripReviewService.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    draft: PlanningDraft
    validation: ValidationResult
    review_results: tuple[ReviewWorkflowResult, ...] = ()
    review_rounds_completed: int = Field(ge=0, le=MAX_REVIEW_ROUNDS)
    review_complete: bool
    requires_user_attention: bool
    unresolved_high_findings: bool
