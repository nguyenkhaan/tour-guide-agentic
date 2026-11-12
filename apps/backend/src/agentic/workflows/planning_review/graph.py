"""LangGraph loop: validate → review → planner revision → review, at most twice."""

from time import perf_counter
from typing import Literal

from langgraph.graph import END, START, StateGraph

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.state.planning import PlanningReviewState
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.planning_review.contract import (
    ItineraryValidation,
    PlannerRevision,
    PlanningDraft,
    PlanningReviewResult,
    ReviewRoundRunner,
)
from src.agentic.workflows.review.contract import ReviewRequest, ReviewWorkflowResult
from src.agentic.workflows.review.graph import ReviewAgent, create_review_agent
from src.api.dtos.itinerary import ValidationResult
from src.services.itinerary_validator import ItineraryValidator


class PlanningReviewAgent:
    """Coordinates a pre-existing planner with the independent UC-06 board.

    This graph does not generate a first itinerary. UC-02 supplies the first
    ``PlanningDraft`` and implements ``PlannerRevision`` to repair the planner
    output between reviewer rounds.
    """

    def __init__(
        self,
        planner: PlannerRevision,
        reviewer: ReviewRoundRunner,
        validator: ItineraryValidation,
        trace: TraceRecorder | None = None,
    ) -> None:
        self._planner = planner
        self._reviewer = reviewer
        self._validator = validator
        self._trace = trace

        graph = StateGraph(PlanningReviewState)
        graph.add_node("validate_itinerary", self._validate_itinerary)
        graph.add_node("run_review_board", self._run_review_board)
        graph.add_node("revise_for_reviews", self._revise_for_reviews)
        graph.add_node("assemble_result", self._assemble_result)
        graph.add_edge(START, "validate_itinerary")
        graph.add_conditional_edges(
            "validate_itinerary",
            self._after_validation,
            {"review": "run_review_board", "finish": "assemble_result"},
        )
        graph.add_conditional_edges(
            "run_review_board",
            self._after_review,
            {"revise": "revise_for_reviews", "finish": "assemble_result"},
        )
        graph.add_edge("revise_for_reviews", "validate_itinerary")
        graph.add_edge("assemble_result", END)
        self._graph = graph.compile()

    async def coordinate(self, draft: PlanningDraft) -> PlanningReviewResult:
        state = await self._graph.ainvoke(
            {"current_draft": draft, "review_round": 1, "review_results": ()}
        )
        return state["result"]

    async def _validate_itinerary(self, state: PlanningReviewState) -> dict[str, object]:
        started = perf_counter()
        validation = self._validator.validate(state["current_draft"].itinerary)
        if self._trace is not None:
            await self._trace.record(
                node="validator",
                event_type="validator_run",
                started=started,
                status="success",
                metadata={
                    "decision": "valid" if validation.is_valid else "invalid",
                    "violation_refs": tuple(
                        violation.slot_ref
                        for violation in validation.violations
                        if violation.slot_ref is not None
                    ),
                },
            )
        return {"validation": validation}

    @staticmethod
    def _after_validation(state: PlanningReviewState) -> Literal["review", "finish"]:
        return "review" if _require_validation(state).is_valid else "finish"

    async def _run_review_board(self, state: PlanningReviewState) -> dict[str, object]:
        draft = state["current_draft"]
        request = ReviewRequest(
            destination_id=draft.itinerary.destination_id,
            itinerary=draft.itinerary.model_dump(mode="json"),
            verified_facts=draft.verified_facts,
            review_round=state["review_round"],
        )
        latest_review = await self._reviewer.review(request)
        return {
            "latest_review": latest_review,
            "review_results": (*state["review_results"], latest_review),
        }

    @staticmethod
    def _after_review(state: PlanningReviewState) -> Literal["revise", "finish"]:
        latest = _require_latest_review(state)
        has_change_request = any(report.verdict == "request_changes" for report in latest.reports)
        if latest.missing_reviewers or not has_change_request or state["review_round"] >= 2:
            return "finish"
        return "revise"

    async def _revise_for_reviews(self, state: PlanningReviewState) -> dict[str, object]:
        latest = _require_latest_review(state)
        revised = await self._planner.revise_for_review_findings(
            state["current_draft"],
            latest.reports,
            next_review_round=state["review_round"] + 1,
        )
        return {"current_draft": revised, "review_round": state["review_round"] + 1}

    @staticmethod
    def _assemble_result(state: PlanningReviewState) -> dict[str, object]:
        validation = _require_validation(state)
        reviews = state["review_results"]
        latest: ReviewWorkflowResult | None = reviews[-1] if reviews else None
        unresolved_high_findings = bool(
            latest
            and any(
                finding.severity == "high"
                for report in latest.reports
                for finding in report.findings
            )
        )
        review_complete = bool(latest and not latest.missing_reviewers)
        requires_user_attention = (
            not validation.is_valid or not review_complete or unresolved_high_findings
        )
        return {
            "result": PlanningReviewResult(
                draft=state["current_draft"],
                validation=validation,
                review_results=reviews,
                review_rounds_completed=len(reviews),
                review_complete=review_complete,
                requires_user_attention=requires_user_attention,
                unresolved_high_findings=unresolved_high_findings,
            )
        }


def _require_validation(state: PlanningReviewState) -> ValidationResult:
    validation = state.get("validation")
    if validation is None:
        raise RuntimeError("Planning review graph reached a validation-dependent node too early")
    return validation


def _require_latest_review(state: PlanningReviewState) -> ReviewWorkflowResult:
    latest_review = state.get("latest_review")
    if latest_review is None:
        raise RuntimeError("Planning review graph reached a review-dependent node too early")
    return latest_review


def create_planning_review_agent(
    runtime: AgentRuntime,
    planner: PlannerRevision,
    *,
    validator: ItineraryValidation | None = None,
) -> PlanningReviewAgent:
    """Production factory; planner remains injected from the UC-02 workflow."""

    review_agent: ReviewAgent = create_review_agent(runtime)
    return PlanningReviewAgent(
        planner,
        review_agent,
        validator or ItineraryValidator(),
        runtime.trace,
    )
