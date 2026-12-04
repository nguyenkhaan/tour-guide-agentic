"""Paired report-only comparison of the production planner with and without UC-06 review."""

import asyncio
from datetime import date, timedelta
from time import perf_counter
from typing import Any, cast
from uuid import uuid4

from eval_harness.adapters.base import SuiteAdapter
from eval_harness.adapters.uc02_itinerary import _Registry, _Travel, _Weather
from eval_harness.adapters.uc06_review import review_error_sources
from eval_harness.contract import CaseExecution, CaseResult, Mode, SuiteSpec
from eval_harness.metrics import mean, rate
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.planning.graph import build_planner_agent
from src.agentic.workflows.planning.review_adapter import PlannerReviewAdapter
from src.agentic.workflows.planning_review.graph import PlanningReviewAgent
from src.agentic.workflows.review.graph import LangChainReviewerGenerator, ReviewAgent
from src.shared.itinerary_dto import ValidationResult
from src.shared.trip_profile_dto import TripProfile


class Uc06ReviewComparisonAdapter(SuiteAdapter):
    def __init__(self, spec: SuiteSpec, mode: Mode) -> None:
        super().__init__(spec, mode)
        self._cases: list[dict[str, Any]] = []

    def load_cases(self) -> list[dict[str, Any]]:
        self._cases = super().load_cases()
        return self._cases

    def run_case(self, case: dict[str, Any]) -> CaseExecution:
        return asyncio.run(self._run_case(case))

    async def _run_case(self, case: dict[str, Any]) -> CaseExecution:
        destination_id = case["destination_id"]
        data = case["input"]
        scenario = data["scenario"]
        start_date = date.fromisoformat(data["start_date"])
        profile = TripProfile.model_validate(
            {
                "destination_id": destination_id,
                "start_date": start_date,
                "end_date": start_date + timedelta(days=data["days"] - 1),
                "travelers": {
                    "adults": data.get("adults", 2),
                    "children": data.get("children", []),
                },
                "budget_vnd": {"total": data["budget_vnd"]},
                "interests": data["interests"],
                "pace": data["pace"],
                "transport": "motorbike",
                "lodging": {"mode": "none"},
                "missing_info": [],
                "route": "plan",
            }
        )
        context = AuthenticatedRunContext(
            user_id="synthetic-uc06-comparison",
            trip_id=uuid4(),
            destination_id=destination_id,
        )
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        runtime = create_agent_runtime(context=context, session=cast(Any, None), trace_sink=sink)
        registry = _Registry(None)
        tools = AgentToolRegistry(
            registry,
            PoiSearchTool(registry),
            _Weather(scenario, start_date),  # type: ignore[arg-type]
            travel=_Travel(scenario),  # type: ignore[arg-type]
        )
        planner = build_planner_agent(runtime, tools, SkillRegistry(), registry)

        async def plan_with_review() -> tuple[dict[str, Any], float, int | None]:
            before = len(events)
            started = perf_counter()
            planned = await planner.plan(profile, trip_id=context.trip_id)
            revision = PlannerReviewAdapter(planner, profile, context.trip_id)
            draft = revision.initial(planned)
            reviewed = await PlanningReviewAgent(
                revision,
                ReviewAgent(LangChainReviewerGenerator(runtime, tools), runtime),
                runtime=runtime,
            ).coordinate(draft)
            elapsed = (perf_counter() - started) * 1000
            tokens = _tokens(events[before:])
            # Use the UC-02 result for the final revision, as the itinerary API does.
            final_plan = revision.latest_result or planned
            latest_review = reviewed.review_results[-1] if reviewed.review_results else None
            return (
                {
                    **_validation_metrics(final_plan.validation),
                    "review_rounds": reviewed.review_rounds_completed,
                    "missing_reviewers": list(latest_review.missing_reviewers)
                    if latest_review
                    else [],
                    "review_errors": {
                        reviewer: error.code for reviewer, error in latest_review.errors.items()
                    }
                    if latest_review
                    else {},
                    "review_error_sources": review_error_sources(latest_review)
                    if latest_review
                    else {},
                    "requires_user_attention": reviewed.requires_user_attention,
                    "unresolved_high_findings": reviewed.unresolved_high_findings,
                },
                elapsed,
                tokens,
            )

        without_start = perf_counter()
        before = len(events)
        without = await planner.plan(profile, trip_id=context.trip_id)
        without_elapsed = (perf_counter() - without_start) * 1000
        without_metrics = _validation_metrics(without.validation)
        without_tokens = _tokens(events[before:])
        with_metrics, with_elapsed, with_tokens = await plan_with_review()
        return CaseExecution(
            actual={
                "complete_pair": not with_metrics["missing_reviewers"],
                "without_review": without_metrics,
                "with_review": with_metrics,
                "latency_without_ms": without_elapsed,
                "latency_with_ms": with_elapsed,
                "tokens_without": without_tokens,
                "tokens_with": with_tokens,
            },
            latency_ms=without_elapsed + with_elapsed,
            run_id=str(context.run_id),
            execution_kind="paired_planner_and_review_graphs",
            trace_event_count=len(events),
            tokens=sum(value for value in (without_tokens, with_tokens) if value is not None)
            or None,
        )

    def score_case(
        self, case: dict[str, Any], execution: CaseExecution, gold: dict[str, Any]
    ) -> tuple[list[str], dict[str, Any]]:
        actual = execution.actual
        without_review = actual.get("without_review")
        with_review = actual.get("with_review")
        if not isinstance(without_review, dict) or not isinstance(with_review, dict):
            return ["comparison_pair_incomplete"], {"complete_pair": False}
        review_state = {
            "review_rounds": with_review["review_rounds"],
            "missing_reviewers": with_review["missing_reviewers"],
            "review_errors": with_review["review_errors"],
            "review_error_sources": with_review.get("review_error_sources", {}),
            "validation_status_without_review": without_review["validation_status"],
            "validation_status_with_review": with_review["validation_status"],
        }
        if actual.get("complete_pair") is not True:
            return ["comparison_pair_incomplete"], {
                "complete_pair": False,
                **review_state,
            }
        return [], {
            "complete_pair": True,
            "destination_id": case["destination_id"],
            **review_state,
            "pass_without_review": without_review["validator_pass"],
            "pass_with_review": with_review["validator_pass"],
            "violations_without_review": without_review["remaining_violations"],
            "violations_with_review": with_review["remaining_violations"],
            "latency_without_ms": actual["latency_without_ms"],
            "latency_with_ms": actual["latency_with_ms"],
            "tokens_without": actual["tokens_without"],
            "tokens_with": actual["tokens_with"],
        }

    def summarize(self, results: list[CaseResult]) -> dict[str, Any]:
        complete = [result for result in results if result.scores.get("complete_pair") is True]
        return {
            **_comparison_metrics(complete),
            "complete_pair_count": len(complete),
            "incomplete_pair_count": len(results) - len(complete),
            "destination_metrics": {
                destination: _comparison_metrics(
                    [item for item in complete if item.scores["destination_id"] == destination]
                )
                for destination in sorted({case["destination_id"] for case in self._cases})
            },
        }


def _validation_metrics(validation: ValidationResult) -> dict[str, Any]:
    return {
        "validator_pass": validation.is_valid,
        "validation_status": validation.status,
        "remaining_violations": len(validation.violations),
    }


def _tokens(events: list[TraceEvent]) -> int | None:
    values = [
        (event.payload.input_tokens or 0) + (event.payload.output_tokens or 0)
        for event in events
        if event.event_type == "model_call"
        and (event.payload.input_tokens is not None or event.payload.output_tokens is not None)
    ]
    return sum(values) if values else None


def _comparison_metrics(results: list[CaseResult]) -> dict[str, Any]:
    count = len(results)
    pass_without = rate(
        sum(result.scores["pass_without_review"] is True for result in results), count
    )
    pass_with = rate(sum(result.scores["pass_with_review"] is True for result in results), count)
    violations_without = mean(result.scores["violations_without_review"] for result in results)
    violations_with = mean(result.scores["violations_with_review"] for result in results)
    latency_without = mean(result.scores["latency_without_ms"] for result in results)
    latency_with = mean(result.scores["latency_with_ms"] for result in results)
    tokens_without = mean(result.scores["tokens_without"] for result in results)
    tokens_with = mean(result.scores["tokens_with"] for result in results)
    return {
        "validator_pass_rate_without_review": pass_without,
        "validator_pass_rate_with_review": pass_with,
        "validator_pass_rate_delta": pass_with - pass_without
        if pass_with is not None and pass_without is not None
        else None,
        "mean_remaining_violations_without_review": violations_without,
        "mean_remaining_violations_with_review": violations_with,
        "mean_remaining_violations_delta": violations_with - violations_without
        if violations_with is not None and violations_without is not None
        else None,
        "mean_latency_without_review_ms": latency_without,
        "mean_latency_with_review_ms": latency_with,
        "mean_latency_delta_ms": latency_with - latency_without
        if latency_with is not None and latency_without is not None
        else None,
        "mean_tokens_without_review": tokens_without,
        "mean_tokens_with_review": tokens_with,
        "mean_tokens_delta": tokens_with - tokens_without
        if tokens_with is not None and tokens_without is not None
        else None,
    }
