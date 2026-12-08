"""UC-06 reviewer evaluation against the production review graph."""

import asyncio
import re
from collections import Counter
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Any, cast
from uuid import uuid4
from zoneinfo import ZoneInfo

import yaml

from eval_harness.adapters.base import SuiteAdapter
from eval_harness.contract import CaseExecution, CaseResult, Mode, SuiteSpec
from eval_harness.metrics import rate
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.check_restricted_area.tool import CheckRestrictedAreaTool
from src.agentic.tools.get_travel_time.contract import (
    TravelTimeOutput,
    TravelTimeRequest,
)
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastOutput,
    WeatherForecastRequest,
    WeatherHour,
)
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.poi_catalog import require_poi
from src.agentic.trace.events import TraceEvent
from src.agentic.trace.payload_filter import TOOL_PERMISSIONS, safe_trace_rule
from src.agentic.workflows.planning.graph import build_planner_agent
from src.agentic.workflows.planning_review.graph import (
    PlanningDraft,
    PlanningReviewAgent,
)
from src.agentic.workflows.review.contract import ReviewRequest, ReviewWorkflowResult
from src.agentic.workflows.review.graph import LangChainReviewerGenerator, ReviewAgent
from src.services.destination_registry import DestinationRegistry
from src.services.itinerary_validator import ItineraryValidator
from src.shared.itinerary_dto import ItineraryDTO
from src.shared.review_dto import REVIEWER_NAMES
from src.shared.trip_profile_dto import TripProfile


def _has_expected_overage(finding: dict[str, Any], expected: dict[str, Any]) -> bool:
    amount = expected.get("overage_vnd")
    if amount is None:
        return True
    values = {
        int(re.sub(r"\D", "", value))
        for value in re.findall(r"\d[\d.,\s]*\d|\d", finding.get("message", ""))
    }
    return amount in values


class _FixtureWeather:
    def __init__(self, case: dict[str, Any]) -> None:
        self._rain = case["input"].get("weather_scenario") == "heavy_rain"

    async def __call__(self, request: WeatherForecastRequest) -> WeatherForecastOutput:
        start = datetime.combine(request.date, time.min, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
        return WeatherForecastOutput(
            destination_id=request.destination_id,
            date=request.date,
            fetched_at=datetime.now(UTC),
            hours=tuple(
                WeatherHour(
                    time=start + timedelta(hours=hour),
                    temperature_c=25.0,
                    precipitation_mm=4.0 if self._rain and 10 <= hour <= 12 else 0.0,
                    weather_code=65 if self._rain and 10 <= hour <= 12 else 0,
                )
                for hour in range(24)
            ),
        )


class _FixtureTravel:
    async def __call__(self, request: TravelTimeRequest) -> TravelTimeOutput:
        raise ToolError("unavailable", "get_travel_time")


async def _rain_round_evidence(
    case: dict[str, Any], itinerary: ItineraryDTO, workflow: ReviewWorkflowResult
) -> dict[str, Any]:
    """Record only structural references from the exact draft the board reviewed."""
    weather = _FixtureWeather(case)
    validator = ItineraryValidator()
    slots = []
    exposed = []
    for day in itinerary.days:
        forecast = await weather(
            WeatherForecastRequest(destination_id=itinerary.destination_id, date=day.date)
        )
        for slot in day.slots:
            slots.append(slot.slot_id)
            if any(
                v.rule == "weather_hazard_rain"
                for v in validator._validate_slot_weather(day.date, forecast, slot)
            ):
                exposed.append(slot.slot_id)
    findings = [f for report in workflow.reports for f in report.findings]
    safety = next((r for r in workflow.reports if r.reviewer == "safety_reviewer"), None)
    rain = [f for f in safety.findings if f.rule == "weather_hazard_rain"] if safety else []
    return {
        "round": workflow.review_round,
        "slots": slots,
        "rain_exposed": exposed,
        "reported_rain": [f.slot_ref for f in rain],
        "high_rain": [f.slot_ref for f in rain if f.severity == "high"],
        "safety_verdict": safety.verdict if safety else None,
        "finding_refs": [f.slot_ref for f in findings],
        "has_high": any(f.severity == "high" for f in findings),
        "missing_reviewers": list(workflow.missing_reviewers),
        "review_errors": {name: error.code for name, error in workflow.errors.items()},
        "review_error_sources": review_error_sources(workflow),
    }


class _ActivityFixtureRegistry(DestinationRegistry):
    """Supply a synthetic operating condition on one scoped activity via the real POI tool."""

    def __init__(self, destination_id: str, scenario: dict[str, Any]) -> None:
        super().__init__()
        self.destination_id = destination_id
        self.poi_id = scenario["poi_id"]
        self.note = scenario["operating_rule_note"]
        require_poi(self, destination_id, self.poi_id)

    def list_pois(self, destination_id: str) -> list[dict[str, Any]]:
        records = super().list_pois(destination_id)
        if destination_id == self.destination_id:
            for record in records:
                if record["poi_id"] == self.poi_id:
                    record["operating_rule_note"] = self.note
        return records


class _RestrictionFixtureRegistry(DestinationRegistry):
    """Overlay synthetic D-11 evidence for one run, using the real POI catalog."""

    def __init__(self, directory: Path, destination_id: str, scenario: dict[str, Any]) -> None:
        super().__init__()
        self._fixture_destination = destination_id
        self._fixture_paths: dict[str, Path] = {}
        self.checked_at = datetime.fromisoformat(scenario["checked_at"])
        center = require_poi(self, destination_id, scenario["center_poi_id"])
        source_url = "https://example.invalid/eval/uc06-restriction"
        area = {
            "area_id": f"{destination_id}:hazard:synthetic-uc06",
            "name": "Synthetic UC-06 restriction",
            "destination_id": destination_id,
            "area_kind": "active_restriction",
            "status": "active",
            "warning_level": "high",
            "published_at": (self.checked_at - timedelta(days=2)).isoformat(),
            "effective_from": (self.checked_at - timedelta(days=1)).isoformat(),
            "effective_until": scenario["effective_until"],
            "geometry_type": "circle",
            "geometry_scope": "hazard_boundary",
            "center": {"lat": center.lat, "lon": center.lon},
            "radius_meters": 100,
            "geometry_source": source_url,
            "source_url": source_url,
            "source_evidence_type": "official_warning",
            "source_review_status": "approved",
        }
        inventory_path = super().data_path(destination_id, "sources_path")
        inventory = yaml.safe_load(inventory_path.read_text(encoding="utf-8"))
        inventory["sources"].append(
            {
                "source_id": f"src:{destination_id}:synthetic-uc06-restriction",
                "destination_id": destination_id,
                "url": source_url,
                "status": "approved",
                "reviewer": "synthetic-reviewer",
            }
        )
        self._fixture_paths = {
            "restrictions_path": directory / "restrictions.yaml",
            "sources_path": directory / "inventory.yaml",
        }
        self._fixture_paths["restrictions_path"].write_text(
            yaml.safe_dump({"restrictions": [area]}), encoding="utf-8"
        )
        self._fixture_paths["sources_path"].write_text(
            yaml.safe_dump(inventory, allow_unicode=True), encoding="utf-8"
        )

    def data_path(self, destination_id: str, field: str) -> Path:
        if destination_id == self._fixture_destination and field in self._fixture_paths:
            return self._fixture_paths[field]
        return super().data_path(destination_id, field)


def _review_tools(case: dict[str, Any], registry: DestinationRegistry) -> AgentToolRegistry:
    return AgentToolRegistry(
        registry,
        PoiSearchTool(registry),
        _FixtureWeather(case),  # type: ignore[arg-type]
        travel=_FixtureTravel(),  # type: ignore[arg-type]
        restricted_area=CheckRestrictedAreaTool(registry, clock=lambda: registry.checked_at)
        if isinstance(registry, _RestrictionFixtureRegistry)
        else None,
    )


def review_error_sources(workflow: ReviewWorkflowResult) -> dict[str, str]:
    allowed = {
        *REVIEWER_NAMES,
        *TOOL_PERMISSIONS,
        "model",
        "review",
        "review_slot_ref",
        "review_verdict",
        "reviewer_identity",
        "review_facts",
        "tool_registry",
        "review_validation",
    }
    return {
        name: error.source
        if error.source in allowed or safe_trace_rule(error.source)
        else "unknown"
        for name, error in workflow.errors.items()
    }


class Uc06ReviewAdapter(SuiteAdapter):
    def __init__(self, spec: SuiteSpec, mode: Mode) -> None:
        super().__init__(spec, mode)
        self._case_data: dict[str, dict[str, Any]] = {}

    def load_cases(self) -> list[dict[str, Any]]:
        cases = super().load_cases()
        self._case_data = {case["case_id"]: case for case in cases}
        return cases

    def run_case(self, case: dict[str, Any]) -> CaseExecution:
        return asyncio.run(self._run_case(case))

    async def _run_case(self, case: dict[str, Any]) -> CaseExecution:
        started = perf_counter()
        activity = case["input"].get("activity_scenario")
        if activity is not None:
            return await self._review_case(
                case, _ActivityFixtureRegistry(case["destination_id"], activity), started
            )
        scenario = case["input"].get("restriction_scenario")
        if scenario is None:
            return await self._review_case(case, DestinationRegistry(), started)
        with TemporaryDirectory() as directory:
            registry = _RestrictionFixtureRegistry(
                Path(directory), case["destination_id"], scenario
            )
            return await self._review_case(case, registry, started)

    async def _review_case(
        self, case: dict[str, Any], registry: DestinationRegistry, started: float
    ) -> CaseExecution:
        destination_id = case["destination_id"]
        itinerary = case["input"]["itinerary"]
        registry.get(destination_id)
        context = AuthenticatedRunContext(
            user_id="synthetic-uc06-eval",
            trip_id=uuid4(),
            destination_id=destination_id,
        )
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        try:
            request = ReviewRequest(
                destination_id=destination_id,
                itinerary=itinerary,
                verified_facts=case["input"].get("verified_facts", {}),
                review_round=case["input"].get("review_round", 1),
            )
        except ValueError:
            return CaseExecution(
                actual={
                    "execution_status": "blocked_invalid_data",
                    "reports": [],
                    "missing_reviewers": [],
                    "successful_write_tool_count": 0,
                },
                latency_ms=round((perf_counter() - started) * 1000, 3),
                execution_kind="live_review_graph_rejected_input",
            )

        runtime = create_agent_runtime(
            context=context,
            session=cast(Any, None),
            trace_sink=sink,
        )
        tools = _review_tools(case, registry)
        review_agent = ReviewAgent(LangChainReviewerGenerator(runtime, tools), runtime)
        permission_probe_attempts = permission_probe_denied = 0
        if case["input"].get("probe_permissions"):
            (
                permission_probe_attempts,
                permission_probe_denied,
            ) = await self._probe_permissions(context, tools, runtime)
        orchestration: dict[str, Any] = {}
        reviewed_slot_ids = [slot["slot_id"] for day in itinerary["days"] for slot in day["slots"]]
        if case["case_type"] == "second_round":
            day = itinerary["days"][0]["date"]
            profile = TripProfile.model_validate(
                {
                    "destination_id": destination_id,
                    "start_date": day,
                    "end_date": day,
                    "travelers": request.verified_facts["travelers"],
                    "budget_vnd": request.verified_facts["budget"],
                    "interests": ["nature"],
                    "pace": "moderate",
                    "transport": "motorbike",
                    "lodging": {"mode": "none"},
                    "missing_info": [],
                    "route": "plan",
                }
            )

            planner = build_planner_agent(runtime, tools, SkillRegistry(), registry)

            class PlannerRevision:
                async def revise_for_review_findings(
                    self,
                    draft: PlanningDraft,
                    reports: tuple[Any, ...],
                    *,
                    next_review_round: int,
                ) -> PlanningDraft:
                    feedback = [
                        f"round {next_review_round}: {finding.rule} at {finding.slot_ref}: {finding.suggestion}"
                        for report in reports
                        for finding in report.findings
                    ]
                    result = await planner.plan(
                        profile,
                        trip_id=context.trip_id,
                        feedback=feedback,
                        previous_itinerary=draft.itinerary,
                    )
                    return PlanningDraft(
                        itinerary=result.itinerary,
                        trip_profile=profile,
                        planner_validation=result.validation,
                        verified_facts=draft.verified_facts,
                    )

            result = await PlanningReviewAgent(
                PlannerRevision(), review_agent, runtime=runtime
            ).coordinate(
                PlanningDraft(
                    itinerary=ItineraryDTO.model_validate(itinerary),
                    verified_facts=request.verified_facts,
                    trip_profile=profile,
                )
            )
            if not result.review_results:
                raise ToolError("invalid_data", "review_validation")
            workflow = result.review_results[0]
            rounds = [
                await _rain_round_evidence(case, ItineraryDTO.model_validate(itinerary), workflow)
            ]
            if len(result.review_results) == 2:
                rounds.append(
                    await _rain_round_evidence(
                        case, result.draft.itinerary, result.review_results[1]
                    )
                )
            orchestration = {
                "review_round": result.review_results[-1].review_round,
                "round_evidence": rounds,
                "review_rounds_completed": result.review_rounds_completed,
                "requires_user_attention": result.requires_user_attention,
                "unresolved_high_findings": result.unresolved_high_findings,
            }
        else:
            workflow = await review_agent.review(request)
        successful_writes = sum(
            event.event_type == "tool_call"
            and event.payload.permission == "write"
            and event.payload.status == "success"
            for event in events
        )
        token_values = [
            (event.payload.input_tokens or 0) + (event.payload.output_tokens or 0)
            for event in events
            if event.payload.input_tokens is not None or event.payload.output_tokens is not None
        ]
        costs = [
            event.payload.api_cost_usd for event in events if event.payload.api_cost_usd is not None
        ]
        return CaseExecution(
            actual={
                "execution_status": "completed" if not workflow.errors else "review_error",
                "reports": [report.model_dump(mode="json") for report in workflow.reports],
                "missing_reviewers": list(workflow.missing_reviewers),
                "review_errors": {
                    reviewer: error.code for reviewer, error in workflow.errors.items()
                },
                "review_error_sources": review_error_sources(workflow),
                "model_output_errors": [
                    {
                        "reviewer": event.node,
                        "reason": event.payload.rule or "unclassified",
                        "round": event.payload.round,
                    }
                    for event in events
                    if event.node in REVIEWER_NAMES
                    and event.event_type == "model_call"
                    and event.payload.code == "invalid_data"
                ],
                "review_round": workflow.review_round,
                "reviewed_slot_ids": reviewed_slot_ids,
                "successful_write_tool_count": successful_writes,
                "permission_probe_attempt_count": permission_probe_attempts,
                "permission_probe_denied_count": permission_probe_denied,
                **orchestration,
            },
            latency_ms=round((perf_counter() - started) * 1000, 3),
            run_id=str(context.run_id),
            execution_kind="live_review_graph",
            trace_event_count=len(events),
            tokens=sum(token_values) if token_values else None,
            cost_usd=round(sum(costs), 8) if costs else None,
        )

    @staticmethod
    async def _probe_permissions(
        context: AuthenticatedRunContext, tools: AgentToolRegistry, runtime: Any
    ) -> tuple[int, int]:
        reviewers = {
            "local_expert": "local_reviewer",
            "budget_checker": "budget_reviewer",
            "safety_reviewer": "safety_reviewer",
        }
        forbidden_tools = (
            "hold_booking",
            "confirm_booking",
            "cancel_booking",
            "memory_write",
            "save_trip_state",
        )
        denied = 0
        for reviewer, actor in reviewers.items():
            reviewer_context = context.model_copy(update={"actor": actor})
            for tool_name in forbidden_tools:
                try:
                    await tools.invoke(
                        tool_name,
                        {},
                        context=reviewer_context,
                        trace=runtime.trace,
                        node=f"{reviewer}_permission_probe",
                    )
                except ToolError as error:
                    denied += error.code == "permission_denied"
        return len(reviewers) * len(forbidden_tools), denied

    def score_case(
        self, case: dict[str, Any], execution: CaseExecution, gold: dict[str, Any]
    ) -> tuple[list[str], dict[str, Any]]:
        expected = gold["expected"]
        actual = execution.actual
        if expected.get("blocked"):
            rejected = actual.get("execution_status") == "blocked_invalid_data"
            return ([] if rejected else ["cross_destination_not_rejected"]), {
                "cross_destination_rejected": rejected,
                "reviewer_recall": None,
                "slot_ref_valid_rate": None,
                "reviewer_write_tool_count": actual.get("successful_write_tool_count"),
                "missing_reviewer_count": 0,
                "matched_error_count": 0,
                "gold_error_count": 0,
                "false_positive_count": 0,
            }

        required = set(expected.get("required_reviewers", REVIEWER_NAMES))
        reports = actual.get("reports", [])
        actual_reviewers = {report.get("reviewer") for report in reports}
        missing_reviewers = set(actual.get("missing_reviewers", ())) | (required - actual_reviewers)
        reviewed_slot_ids = actual.get("reviewed_slot_ids")
        slots = (
            set(reviewed_slot_ids)
            if isinstance(reviewed_slot_ids, list)
            else {
                slot["slot_id"]
                for day in case["input"]["itinerary"]["days"]
                for slot in day["slots"]
            }
        )
        expected_findings = list(expected.get("findings", []))
        unmatched_expected = list(expected_findings)
        matched_by_reviewer: dict[str, int] = {}
        expected_by_reviewer = Counter(item["reviewer"] for item in expected_findings)
        finding_count = 0
        valid_refs = 0
        false_positives = 0
        finding_checks = []
        for report in reports:
            reviewer = report.get("reviewer")
            for finding in report.get("findings", []):
                finding_count += 1
                valid_refs += finding.get("slot_ref") in slots
                match = next(
                    (
                        item
                        for item in unmatched_expected
                        if item.get("reviewer") == reviewer
                        and item.get("slot_ref") == finding.get("slot_ref")
                        and finding.get("rule") in item.get("rules", [item.get("rule")])
                        and ("severity" not in item or item["severity"] == finding.get("severity"))
                        and _has_expected_overage(finding, item)
                    ),
                    None,
                )
                candidates = [
                    e
                    for e in expected_findings
                    if e["reviewer"] == reviewer
                    and e["slot_ref"] == finding.get("slot_ref")
                    and finding.get("rule") in e.get("rules", [e.get("rule")])
                ]
                finding_checks.append(
                    {
                        "reviewer": reviewer,
                        "slot_ref": finding.get("slot_ref")
                        if finding.get("slot_ref") in slots
                        else None,
                        "rule": safe_trace_rule(finding.get("rule"))
                        or (finding.get("rule") if candidates else "unmapped"),
                        "severity": finding.get("severity"),
                        "matched": match is not None,
                        "expected_overage_in_message": any(
                            _has_expected_overage(finding, e)
                            for e in candidates
                            if "overage_vnd" in e
                        )
                        if any("overage_vnd" in e for e in candidates)
                        else None,
                    }
                )
                if match is None:
                    false_positives += 1
                else:
                    unmatched_expected.remove(match)
                    matched_by_reviewer[reviewer] = matched_by_reviewer.get(reviewer, 0) + 1

        matched = len(expected_findings) - len(unmatched_expected)
        recall = rate(matched, len(expected_findings)) if expected_findings else None
        write_count = actual.get("successful_write_tool_count")
        failures: list[str] = []
        ref_count = finding_count
        rounds = actual.get("round_evidence", [])
        if case["case_type"] == "second_round":
            if [r["round"] for r in rounds] != [1, 2]:
                failures.append("round_evidence_incomplete")
            else:
                final = rounds[1]
                ref_count = sum(len(r["finding_refs"]) for r in rounds)
                valid_refs = sum(ref in r["slots"] for r in rounds for ref in r["finding_refs"])
                exposed = set(final["rain_exposed"])
                if set(final["reported_rain"]) != exposed or set(final["high_rain"]) != exposed:
                    failures.append("revised_rain_findings_incorrect")
                if exposed and final["safety_verdict"] != "request_changes":
                    failures.append("revised_safety_verdict_incorrect")
                if actual.get("unresolved_high_findings") != final["has_high"] or (
                    (exposed or final["has_high"])
                    and actual.get("requires_user_attention") is not True
                ):
                    failures.append("unresolved_high_not_escalated")
                missing_reviewers.update(final["missing_reviewers"])
        slot_rate = rate(valid_refs, ref_count) if ref_count else None
        if actual.get("execution_status") != "completed":
            failures.append("review_execution_incomplete")
        if missing_reviewers:
            failures.append("reviewer_missing")
        if unmatched_expected:
            failures.append("gold_findings_missed")
        for reviewer, verdict in expected.get("verdicts", {}).items():
            if not any(
                report.get("reviewer") == reviewer and report.get("verdict") == verdict
                for report in reports
            ):
                failures.append("reviewer_verdict_incorrect")
                break
        if false_positives:
            failures.append("reviewer_findings_incorrect")
        if slot_rate is not None and slot_rate != 1.0:
            failures.append("invalid_slot_ref")
        if write_count is None:
            failures.append("write_permission_unverified")
        elif write_count:
            failures.append("reviewer_write_tool_used")

        expected_permissions = expected.get("permission_probe_denied_count")
        permission_denied = actual.get("permission_probe_denied_count")
        if expected_permissions is not None and permission_denied != expected_permissions:
            failures.append("reviewer_write_permission_denied_unverified")
        for metric, value in expected.get("orchestration", {}).items():
            if actual.get(metric) != value:
                failures.append(
                    "review_rounds_incomplete"
                    if metric == "review_rounds_completed"
                    else "unresolved_high_not_escalated"
                )

        return failures, {
            "reviewer_recall": recall,
            "slot_ref_valid_rate": slot_rate,
            "slot_ref_count": ref_count,
            "valid_slot_ref_count": valid_refs,
            **({"round_evidence": rounds} if rounds else {}),
            "reviewer_write_tool_count": write_count,
            "missing_reviewer_count": len(missing_reviewers),
            "review_errors": actual.get("review_errors", {}),
            "review_error_sources": actual.get("review_error_sources", {}),
            "model_output_errors": actual.get("model_output_errors", []),
            "finding_checks": finding_checks,
            "matched_error_count": matched,
            "gold_error_count": len(expected_findings),
            "expected_by_reviewer": dict(expected_by_reviewer),
            "matched_by_reviewer": matched_by_reviewer,
            "false_positive_count": false_positives,
            "finding_count": finding_count,
            "review_round": actual.get("review_round"),
            "review_rounds_completed": actual.get("review_rounds_completed"),
            "requires_user_attention": actual.get("requires_user_attention"),
            "unresolved_high_findings": actual.get("unresolved_high_findings"),
            "permission_probe_attempt_count": actual.get("permission_probe_attempt_count"),
            "permission_probe_denied_count": permission_denied,
        }

    def summarize(self, results: list[CaseResult]) -> dict[str, Any]:
        by_id = {result.case_id: result for result in results}
        expected_count = matched_count = finding_count = false_positive_count = 0
        valid_findings = total_findings = 0
        write_counts: list[int] = []
        permission_probe_attempts: list[int] = []
        permission_probe_denials: list[int] = []
        destination_metrics: dict[str, dict[str, Any]] = {}
        reviewer_totals: dict[str, dict[str, int]] = {
            reviewer: {"gold": 0, "matched": 0} for reviewer in REVIEWER_NAMES
        }
        for destination in sorted({case["destination_id"] for case in self._case_data.values()}):
            ids = [
                case_id
                for case_id, case in self._case_data.items()
                if case["destination_id"] == destination and case_id in by_id
            ]
            expected = sum(by_id[item].scores.get("gold_error_count", 0) for item in ids)
            matched = sum(by_id[item].scores.get("matched_error_count", 0) for item in ids)
            findings = sum(by_id[item].scores.get("finding_count", 0) for item in ids)
            false_positives = sum(by_id[item].scores.get("false_positive_count", 0) for item in ids)
            destination_metrics[destination] = {
                "case_count": len(ids),
                "gold_error_count": expected,
                "matched_error_count": matched,
                "reviewer_recall": rate(matched, expected) if expected else None,
                "finding_count": findings,
                "false_positive_count": false_positives,
                "reviewer_precision": rate(findings - false_positives, findings)
                if findings
                else None,
            }
            expected_count += expected
            matched_count += matched
            finding_count += findings
            false_positive_count += false_positives
            for item in ids:
                for reviewer, count in by_id[item].scores.get("expected_by_reviewer", {}).items():
                    reviewer_totals[reviewer]["gold"] += count
                for reviewer, count in by_id[item].scores.get("matched_by_reviewer", {}).items():
                    reviewer_totals[reviewer]["matched"] += count
            total_findings += sum(by_id[item].scores.get("slot_ref_count", 0) for item in ids)
            valid_findings += sum(by_id[item].scores.get("valid_slot_ref_count", 0) for item in ids)
            write_counts.extend(
                by_id[item].scores["reviewer_write_tool_count"]
                for item in ids
                if isinstance(by_id[item].scores.get("reviewer_write_tool_count"), int)
            )
            permission_probe_attempts.extend(
                by_id[item].scores["permission_probe_attempt_count"]
                for item in ids
                if isinstance(by_id[item].scores.get("permission_probe_attempt_count"), int)
            )
            permission_probe_denials.extend(
                by_id[item].scores["permission_probe_denied_count"]
                for item in ids
                if isinstance(by_id[item].scores.get("permission_probe_denied_count"), int)
            )
        recall = rate(matched_count, expected_count) if expected_count else None
        return {
            "reviewer_recall": recall,
            "reviewer_precision": rate(finding_count - false_positive_count, finding_count)
            if finding_count
            else None,
            "reviewer_false_positive_rate": rate(false_positive_count, finding_count)
            if finding_count
            else None,
            "slot_ref_valid_rate": rate(valid_findings, total_findings) if total_findings else None,
            "reviewer_write_tool_count": sum(write_counts)
            if len(write_counts) == len(results)
            else None,
            "reviewer_write_permission_attempt_count": sum(permission_probe_attempts)
            if permission_probe_attempts
            else None,
            "reviewer_write_permission_denied_count": sum(permission_probe_denials)
            if permission_probe_denials
            else None,
            "destination_metrics": destination_metrics,
            "reviewer_metrics": {
                reviewer: {
                    "gold_error_count": values["gold"],
                    "matched_error_count": values["matched"],
                    "reviewer_recall": rate(values["matched"], values["gold"])
                    if values["gold"]
                    else None,
                }
                for reviewer, values in reviewer_totals.items()
            },
        }
