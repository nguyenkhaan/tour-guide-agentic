"""Bounded validate → review → revise → review coordination."""

from asyncio import CancelledError
from collections.abc import Awaitable, Callable
from inspect import isawaitable
from time import perf_counter
from typing import Any, Literal, NotRequired, Protocol, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, Field

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.state.review import itinerary_slot_refs
from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.review.contract import ReviewerError
from src.agentic.workflows.review.graph import (
    ReviewAgent,
    ReviewRequest,
    ReviewWorkflowResult,
    create_review_agent,
)
from src.services.itinerary_validator import ItineraryValidator
from src.shared.itinerary_dto import ItineraryDTO, ValidationResult
from src.shared.review_dto import MAX_REVIEW_ROUNDS, ReviewReportResponse
from src.shared.trip_profile_dto import TripProfile


class PlanningDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    itinerary: ItineraryDTO
    trip_profile: TripProfile | None = None
    planner_validation: ValidationResult | None = None
    verified_facts: dict[str, Any] = Field(default_factory=dict)


class PlannerRevision(Protocol):
    async def revise_for_review_findings(
        self,
        draft: PlanningDraft,
        reports: tuple[ReviewReportResponse, ...],
        *,
        next_review_round: int,
    ) -> PlanningDraft: ...


ReviewProgressPhase = Literal["review_started", "review_finished", "revision_started"]
ReviewProgressCallback = Callable[[ReviewProgressPhase, int], Awaitable[None]]


class PlanningReviewResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    draft: PlanningDraft
    validation: ValidationResult
    review_results: tuple[ReviewWorkflowResult, ...]
    review_rounds_completed: int = Field(ge=0, le=MAX_REVIEW_ROUNDS)
    requires_user_attention: bool
    unresolved_high_findings: bool


class _State(TypedDict):
    current: PlanningDraft
    review_round: int
    results: tuple[ReviewWorkflowResult, ...]
    validation: NotRequired[ValidationResult]
    latest: NotRequired[ReviewWorkflowResult]
    result: NotRequired[PlanningReviewResult]


class PlanningReviewAgent:
    def __init__(
        self,
        planner: PlannerRevision,
        reviewer: ReviewAgent,
        validator: ItineraryValidator | None = None,
        *,
        runtime: AgentRuntime | None = None,
        progress_callback: ReviewProgressCallback | None = None,
    ) -> None:
        self._progress_callback = progress_callback
        self._planner, self._reviewer, self._validator = (
            planner,
            reviewer,
            validator or ItineraryValidator(),
        )
        self._runtime = runtime
        graph = StateGraph(_State)
        graph.add_node("validate", self._instrument("validate", self._validate))
        graph.add_node("review", self._instrument("review", self._review))
        graph.add_node("revise", self._instrument("revise", self._revise))
        graph.add_node("finish", self._instrument("finish", self._finish))
        graph.add_edge(START, "validate")
        graph.add_conditional_edges(
            "validate", self._after_validate, {"review": "review", "finish": "finish"}
        )
        graph.add_conditional_edges(
            "review", self._after_review, {"revise": "revise", "finish": "finish"}
        )
        graph.add_edge("revise", "validate")
        graph.add_edge("finish", END)
        self._graph = graph.compile()

    def _instrument(
        self,
        name: str,
        node: Callable[[_State], dict[str, object] | Awaitable[dict[str, object]]],
    ) -> Any:
        async def invoke(state: _State) -> dict[str, object]:
            started = perf_counter()
            metadata: dict[str, object] = {"operation": name, "round": state["review_round"]}
            try:
                pending = node(state)
                update = await pending if isawaitable(pending) else pending
            except (Exception, CancelledError) as exc:
                if self._runtime is not None:
                    await self._runtime.trace.record(
                        node=name,
                        event_type="validator_run" if name == "validate" else "workflow_step",
                        started=started,
                        status="error",
                        metadata={
                            **metadata,
                            "code": exc.code if isinstance(exc, ToolError) else "unavailable",
                        },
                    )
                raise
            if self._runtime is not None:
                metadata["round"] = update.get("review_round", state["review_round"])
                validation = update.get("validation")
                invalid = isinstance(validation, ValidationResult) and not validation.is_valid
                if invalid:
                    metadata["code"] = "invalid_data"
                await self._runtime.trace.record(
                    node=name,
                    event_type="validator_run" if name == "validate" else "workflow_step",
                    started=started,
                    status="error" if invalid else "success",
                    metadata=metadata,
                )
            return update

        return invoke

    async def coordinate(self, draft: PlanningDraft) -> PlanningReviewResult:
        return (await self._graph.ainvoke({"current": draft, "review_round": 1, "results": ()}))[
            "result"
        ]

    async def _report(self, phase: ReviewProgressPhase, review_round: int) -> None:
        if self._progress_callback is not None:
            await self._progress_callback(phase, review_round)

    def _validate(self, state: _State) -> dict[str, object]:
        draft = state["current"]
        if draft.planner_validation is not None:
            return {"validation": draft.planner_validation}
        validation = (
            self._validator.validate(draft.itinerary, draft.trip_profile)
            if draft.trip_profile is not None
            else self._validator.validate(draft.itinerary)
        )
        return {"validation": validation}

    @staticmethod
    def _after_validate(state: _State) -> str:
        return "review" if state["validation"].is_valid else "finish"

    async def _review(self, state: _State) -> dict[str, object]:
        draft = state["current"]
        if not itinerary_slot_refs(draft.itinerary.model_dump(mode="json")):
            result = ReviewWorkflowResult(
                review_round=state["review_round"],
                reports=(),
                missing_reviewers=("local_expert", "budget_checker", "safety_reviewer"),
                errors={
                    reviewer: ReviewerError(code="invalid_data", source=reviewer, retryable=False)
                    for reviewer in ("local_expert", "budget_checker", "safety_reviewer")
                },
            )
            return {"latest": result, "results": (*state["results"], result)}
        await self._report("review_started", state["review_round"])
        result = await self._reviewer.review(
            ReviewRequest(
                destination_id=draft.itinerary.destination_id,
                itinerary=draft.itinerary.model_dump(mode="json"),
                verified_facts=draft.verified_facts,
                review_round=state["review_round"],
            )
        )
        await self._report("review_finished", state["review_round"])
        return {"latest": result, "results": (*state["results"], result)}

    @staticmethod
    def _after_review(state: _State) -> str:
        latest = state["latest"]
        requested = any(
            report.verdict == "request_changes" and bool(report.findings)
            for report in latest.reports
        )
        return (
            "revise"
            if requested
            and not latest.missing_reviewers
            and state["review_round"] < MAX_REVIEW_ROUNDS
            else "finish"
        )

    async def _revise(self, state: _State) -> dict[str, object]:
        await self._report("revision_started", state["review_round"])
        revised = await self._planner.revise_for_review_findings(
            state["current"], state["latest"].reports, next_review_round=state["review_round"] + 1
        )
        return {"current": revised, "review_round": state["review_round"] + 1}

    @staticmethod
    def _finish(state: _State) -> dict[str, object]:
        latest = state.get("latest")
        high = bool(
            latest
            and any(f.severity == "high" for report in latest.reports for f in report.findings)
        )
        incomplete_review = bool(
            latest
            and any(
                report.verdict == "request_changes" and not report.findings
                for report in latest.reports
            )
        )
        attention = (
            not state["validation"].is_valid
            or latest is None
            or bool(latest.missing_reviewers)
            or incomplete_review
            or bool(
                latest and any(report.verdict == "request_changes" for report in latest.reports)
            )
            or high
        )
        return {
            "result": PlanningReviewResult(
                draft=state["current"],
                validation=state["validation"],
                review_results=state["results"],
                review_rounds_completed=len(state["results"]),
                requires_user_attention=attention,
                unresolved_high_findings=high,
            )
        }


def create_planning_review_agent(
    runtime: AgentRuntime,
    planner: PlannerRevision,
    *,
    progress_callback: ReviewProgressCallback | None = None,
) -> PlanningReviewAgent:
    return PlanningReviewAgent(
        planner,
        create_review_agent(runtime),
        runtime=runtime,
        progress_callback=progress_callback,
    )
