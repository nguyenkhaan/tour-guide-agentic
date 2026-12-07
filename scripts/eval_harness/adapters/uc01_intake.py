"""Live eval adapter for extracting and routing synthetic UC-01 trip requests."""

import asyncio
import os
import unicodedata
from collections import defaultdict
from time import perf_counter
from typing import Any, cast
from unittest.mock import AsyncMock

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from eval_harness.adapters.base import SuiteAdapter
from eval_harness.contract import CaseExecution, CaseResult, Mode, SuiteSpec
from eval_harness.metrics import rate
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.trace.events import TraceEvent
from src.agentic.trace.evidence import ExecutionEvidence
from src.modules.trip_profile.trip_profile_service import TripProfileService
from src.shared.trip_profile_dto import ClarificationQuestion, TripProfile

_HARD_FIELDS = {"start_date", "end_date", "travelers", "budget_total"}


def _destination_group(destination_id: str | None) -> str:
    return destination_id or "unsupported"


def _normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split()).strip(".,;:!")


def _profile_value(profile: dict[str, Any], key: str) -> Any:
    if key == "budget_total":
        return (profile.get("budget_vnd") or {}).get("total")
    if key == "travelers":
        travelers = profile.get("travelers")
        if travelers is None:
            return None
        return {
            "adults": travelers.get("adults"),
            "children": travelers.get("children", []),
        }
    return profile.get(key)


def _model_usage(events: list[TraceEvent]) -> tuple[int | None, float | None]:
    calls = [event.payload for event in events if event.event_type == "model_call"]
    if not calls or any(
        payload.input_tokens is None or payload.output_tokens is None for payload in calls
    ):
        tokens = None
    else:
        tokens = sum(
            cast(int, payload.input_tokens) + cast(int, payload.output_tokens) for payload in calls
        )
    if not calls or any(payload.api_cost_usd is None for payload in calls):
        cost = None
    else:
        cost = sum(cast(float, payload.api_cost_usd) for payload in calls)
    return tokens, cost


def _trace_complete(
    events: list[TraceEvent],
    context: AuthenticatedRunContext,
    destination_id: str | None,
    route: str | None,
    execution_error: str | None,
) -> bool:
    evidence = ExecutionEvidence(context)
    evidence.kind = "workflow_fixture"
    evidence.events = events
    if execution_error is not None:
        if any(
            event.event_type == "error" and event.node == "model_configuration" for event in events
        ):
            evidence.require("error", "model_configuration", status="error")
        else:
            evidence.require("workflow_step", "intake_input", status="success")
            evidence.require("workflow_step", "intake", status="error")
            evidence.require("validator_run", "schema_validation", status="error")
            evidence.require("error", "intake_error", status="error")
            evidence.require("model_call", "extract_profile", status="error")
    else:
        evidence.require("workflow_step", "intake_input", status="success")
        evidence.require("workflow_step", "intake", status="success")
        evidence.require("validator_run", "schema_validation", status="success")
        evidence.require("model_call", "extract_profile", status="success")
        evidence.require("workflow_step", "route_profile", status="success", decision=route)
    result = evidence.validate(
        {
            "destination_id": destination_id,
            "route": route,
            "execution_error": execution_error,
        }
    )
    return result["status"] == "complete"


class _BufferedTripProfileService(TripProfileService):
    def __init__(self) -> None:
        super().__init__(AsyncMock(spec=AsyncSession))
        self.trace_events: list[TraceEvent] = []

    async def _flush_events(
        self,
        events: list[TraceEvent],
        subject: str,
        destination_id: str | None,
        *,
        unbound: bool = False,
    ) -> None:
        del subject, unbound
        self.trace_events = [
            event.model_copy(update={"destination_id": destination_id}) for event in events
        ]


class Uc01IntakeAdapter(SuiteAdapter):
    def __init__(self, spec: SuiteSpec, mode: Mode) -> None:
        super().__init__(spec, mode)
        self._cases: dict[str, dict[str, Any]] = {}

    def preflight(self) -> None:
        if self.mode != "live":
            return
        provider = os.getenv("AGENT_MODEL_PROVIDER", "").strip()
        model = os.getenv("AGENT_MODEL", "").strip()
        floating_models = {"auto", "free", "latest", "openrouter/free", "openrouter/auto"}
        if (
            not provider
            or not model
            or model.casefold() in floating_models
            or model.casefold().endswith("/free")
        ):
            raise ValueError(
                "UC-01 live eval requires explicit AGENT_MODEL_PROVIDER and pinned AGENT_MODEL"
            )

    def load_cases(self) -> list[dict[str, Any]]:
        cases = super().load_cases()
        self._cases = {case["case_id"]: case for case in cases}
        for case in cases:
            if not isinstance(case.get("input", {}).get("request_text"), str):
                raise ValueError(f"Case {case['case_id']} needs input.request_text")
            if case.get("category") is None:
                raise ValueError(f"Case {case['case_id']} needs a category")
        return cases

    def run_case(self, case: dict[str, Any]) -> CaseExecution:
        self.preflight()
        started = perf_counter()
        context = AuthenticatedRunContext(
            user_id="synthetic-eval-runner",
            trip_id=None,
            destination_id=case["destination_id"],
        )
        service = _BufferedTripProfileService()
        execution_error = None
        profile = None
        questions: tuple[ClarificationQuestion, ...] = ()
        events: list[TraceEvent] = []
        try:
            profile, questions, events = asyncio.run(
                service._intake(context, case["input"]["request_text"])
            )
        except HTTPException as error:
            execution_error = f"http_{error.status_code}"
            events = service.trace_events

        route = profile.route if profile is not None else None
        trace_destination = (
            profile.destination_id if profile is not None else context.destination_id
        )
        trace_complete = _trace_complete(events, context, trace_destination, route, execution_error)
        tokens, cost = _model_usage(events)
        return CaseExecution(
            actual={
                "profile": profile.model_dump(mode="json") if profile is not None else None,
                "questions": [question.model_dump(mode="json") for question in questions],
                "trace_complete": trace_complete,
                "execution_error": execution_error,
            },
            latency_ms=round((perf_counter() - started) * 1000, 3),
            run_id=str(context.run_id),
            execution_kind="live_workflow",
            trace_event_count=len(events),
            tokens=tokens,
            cost_usd=cost,
            error=execution_error,
        )

    def score_case(
        self, case: dict[str, Any], execution: CaseExecution, gold: dict[str, Any]
    ) -> tuple[list[str], dict[str, Any]]:
        expected = gold["expected"]
        actual = execution.actual
        raw_profile = actual.get("profile")
        failures: list[str] = []
        scores: dict[str, Any] = {}
        profile: dict[str, Any] = {}
        if actual.get("execution_error"):
            scores["schema_valid"] = None
            failures.append("execution_error_without_output")
        else:
            try:
                profile = TripProfile.model_validate(raw_profile).model_dump(mode="json")
                scores["schema_valid"] = True
            except (TypeError, ValueError):
                scores["schema_valid"] = False
                failures.append("invalid_profile_schema")

        allowed_routes = expected.get("allowed_routes", [expected["route"]])
        route_correct = bool(profile) and profile.get("route") in allowed_routes
        scores["route_correct"] = route_correct
        if not route_correct:
            failures.append("route_mismatch")

        hard_correct = scores["schema_valid"] is True
        for key in _HARD_FIELDS & expected.keys():
            if _profile_value(profile, key) != expected[key]:
                hard_correct = False
                failures.append(f"hard_constraint_mismatch:{key}")
        for key in ("destination_id", "language", "interests", "pace"):
            if key not in expected:
                continue
            actual_value = profile.get(key)
            matches = (
                sorted(actual_value or []) == sorted(expected[key])
                if key == "interests"
                else actual_value == expected[key]
            )
            if not matches:
                failures.append(f"profile_field_mismatch:{key}")

        travelers = profile.get("travelers") or {}
        constraint_items = {_normalized(value) for value in profile.get("hard_constraints", [])}
        if travelers.get("mobility_notes"):
            constraint_items.add(_normalized(travelers["mobility_notes"]))
        phrases_match = all(
            any(_normalized(phrase) in constraint_items for phrase in phrase_options)
            for phrase_options in expected.get("constraint_phrase_options", [])
        )
        if not phrases_match:
            failures.append("hard_constraint_phrases_missing")

        question_fields = sorted(question.get("field") for question in actual.get("questions", []))
        question_traveler_indexes = sorted(
            question.get("traveler_index")
            for question in actual.get("questions", [])
            if question.get("field") == "child_height_cm"
        )
        variants = expected.get("acceptable_variants", [])
        if variants:
            variant_matches = any(
                profile.get("route") == variant["route"]
                and profile.get("missing_info", []) == variant["missing_info"]
                and travelers.get("child_heights_cm", []) == variant["child_heights_cm"]
                and question_fields == sorted(variant["question_fields"])
                and question_traveler_indexes
                == sorted(variant.get("question_traveler_indexes", []))
                for variant in variants
            )
            if not variant_matches:
                failures.append("profile_variant_mismatch")
        else:
            missing_matches = sorted(profile.get("missing_info", [])) == sorted(
                expected.get("missing_info", [])
            )
            if not missing_matches:
                failures.append("missing_info_mismatch")
            questions_match = question_fields == sorted(
                expected.get("question_fields", [])
            ) and len(question_fields) <= expected.get("max_questions", 3)
            if not questions_match:
                failures.append("clarification_questions_mismatch")

        if (
            "requested_destination" in expected
            and profile.get("requested_destination") != expected["requested_destination"]
        ):
            failures.append("requested_destination_mismatch")
        conflict_detected = (
            route_correct
            and profile.get("route") == "ask_user"
            and set(expected.get("conflict_fields", [])) <= set(profile.get("missing_info", []))
        )
        if expected.get("conflict") and not conflict_detected:
            failures.append("conflict_not_detected")
        trace_complete = actual.get("trace_complete") is True
        scores["trace_complete"] = trace_complete
        if not trace_complete:
            failures.append("trace_evidence_incomplete")

        scores["hard_constraint_correct"] = hard_correct
        scores["conflict_detected"] = conflict_detected if expected.get("conflict") else None
        return failures, scores

    def summarize(self, results: list[CaseResult]) -> dict[str, Any]:
        cases = self._cases or {case["case_id"]: case for case in self.load_cases()}
        by_id = {result.case_id: result for result in results}
        metric_names = ("schema_valid", "hard_constraint", "conflict", "route", "trace_complete")
        groups: dict[str, dict[str, list[bool]]] = defaultdict(
            lambda: {name: [] for name in metric_names}
        )
        execution_errors = 0

        for case_id, case in cases.items():
            result = by_id.get(case_id)
            if result is not None and (result.status == "error" or result.error is not None):
                execution_errors += 1
            scores = result.scores if result is not None else {}
            destination = _destination_group(case["destination_id"])
            for group_name in ("overall", destination):
                group = groups[group_name]
                schema_valid = scores.get("schema_valid")
                if schema_valid is not None:
                    group["schema_valid"].append(schema_valid is True)
                group["route"].append(scores.get("route_correct") is True)
                group["trace_complete"].append(scores.get("trace_complete") is True)
                if case.get("hard_constraint_case"):
                    group["hard_constraint"].append(scores.get("hard_constraint_correct") is True)
                if case.get("conflict_case"):
                    group["conflict"].append(scores.get("conflict_detected") is True)

        def report_group(group: dict[str, list[bool]]) -> dict[str, Any]:
            report: dict[str, Any] = {}
            for metric, values in group.items():
                passed = sum(values)
                report[f"{metric}_rate"] = rate(passed, len(values))
                report[f"{metric}_counts"] = {"passed": passed, "total": len(values)}
            return report

        overall_metrics = report_group(groups["overall"])
        destination_metrics = {
            group_name: report_group(values)
            for group_name, values in groups.items()
            if group_name != "overall"
        }

        def minimum_rate(metric: str) -> float | None:
            values = [
                metrics[f"{metric}_rate"]
                for metrics in destination_metrics.values()
                if metrics[f"{metric}_rate"] is not None
            ]
            return min(values) if values else None

        return {
            "schema_valid_rate": minimum_rate("schema_valid"),
            "hard_constraint_accuracy": minimum_rate("hard_constraint"),
            "conflict_detected_rate": minimum_rate("conflict"),
            "route_accuracy": minimum_rate("route"),
            "trace_complete_rate": minimum_rate("trace_complete"),
            "execution_error_count": execution_errors,
            "overall_metrics": overall_metrics,
            "destination_metrics": destination_metrics,
        }
