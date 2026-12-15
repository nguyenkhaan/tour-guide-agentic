"""Run exactly one deterministic eval case against the in-process mock service or LangGraph."""

import argparse
import asyncio
import json
import sys
import time
import uuid
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_ROOT = REPOSITORY_ROOT / "scripts"
BACKEND_ROOT = REPOSITORY_ROOT / "apps" / "backend"
if str(SCRIPTS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ROOT))
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from langchain_core.runnables import RunnableLambda  # noqa: E402

from src.agentic.runtime.context import AuthenticatedRunContext  # noqa: E402
from src.agentic.runtime.dependencies import AgentRuntime  # noqa: E402
from src.agentic.tools.check_restricted_area.tool import CheckRestrictedAreaTool  # noqa: E402
from src.agentic.trace.event_recorder import TraceRecorder  # noqa: E402
from src.agentic.trace.evidence import ExecutionEvidence  # noqa: E402
from src.agentic.workflows.intake.contract import (  # noqa: E402
    ExtractedTravelers,
    TripProfileExtraction,
)
from src.agentic.workflows.intake.generator import LangChainTripProfileGenerator  # noqa: E402
from src.agentic.workflows.intake.graph import IntakeAgent  # noqa: E402
from src.agentic.workflows.trip.contract import IntakeInput, TripWorkflowDeps  # noqa: E402
from src.agentic.workflows.trip.graph import create_trip_workflow  # noqa: E402
from src.app import app  # noqa: E402
from src.modules.mocks.fixture_destination_registry import FixtureDestinationRegistry  # noqa: E402
from src.modules.mocks.mock_weather_interpreter import MockWeatherInterpreter  # noqa: E402
from src.services.destination_registry import DestinationRegistry  # noqa: E402
from src.shared.trip_profile_dto import BudgetVnd  # noqa: E402

UC01_FIXTURE_EXTRACTIONS: dict[str, TripProfileExtraction] = {
    "uc01-da-lat-nature-v1": TripProfileExtraction(
        destination_id="da-lat",
        start_date=date(2026, 12, 20),
        end_date=date(2026, 12, 22),
        travelers=ExtractedTravelers(adults=2, children=[]),
        budget_vnd=BudgetVnd(total=4_000_000),
        interests=["nature"],
        pace="relaxed",
        language="vi",
        hard_constraints=["không đi xe máy"],
    ),
    "uc01-nha-trang-beach-v1": TripProfileExtraction(
        destination_id="nha-trang",
        start_date=date(2027, 1, 3),
        end_date=date(2027, 1, 6),
        travelers=ExtractedTravelers(adults=3, children=[]),
        budget_vnd=BudgetVnd(total=9_000_000),
        interests=["beach"],
        pace="moderate",
        language="vi",
        hard_constraints=["chỉ tham quan trên đất liền"],
    ),
    "uc01-da-lat-family-v1": TripProfileExtraction(
        destination_id="da-lat",
        start_date=date(2027, 1, 7),
        end_date=date(2027, 1, 9),
        travelers=ExtractedTravelers(adults=2, children=[8]),
        budget_vnd=BudgetVnd(total=6_000_000),
        interests=["food"],
        pace="relaxed",
        language="vi",
        hard_constraints=["về nơi nghỉ trước 20 giờ"],
    ),
    "uc01-nha-trang-one-day-v1": TripProfileExtraction(
        destination_id="nha-trang",
        start_date=date(2027, 1, 10),
        end_date=date(2027, 1, 10),
        travelers=ExtractedTravelers(adults=1, children=[]),
        budget_vnd=BudgetVnd(total=1_000_000),
        interests=["photography"],
        pace="packed",
        language="vi",
        hard_constraints=["không đi thuyền"],
    ),
    "uc01-da-lat-no-dates-v1": TripProfileExtraction(
        destination_id="da-lat",
        start_date=None,
        end_date=None,
        travelers=ExtractedTravelers(adults=2, children=[]),
        budget_vnd=BudgetVnd(total=4_000_000),
        interests=["nature"],
        language="vi",
    ),
    "uc01-nha-trang-no-budget-v1": TripProfileExtraction(
        destination_id="nha-trang",
        start_date=date(2027, 1, 12),
        end_date=date(2027, 1, 14),
        travelers=ExtractedTravelers(adults=2, children=[]),
        budget_vnd=BudgetVnd(total=None),
        interests=["beach"],
        language="vi",
    ),
    "uc01-da-lat-no-dates-budget-v1": TripProfileExtraction(
        destination_id="da-lat",
        start_date=None,
        end_date=None,
        travelers=ExtractedTravelers(adults=2, children=[]),
        budget_vnd=BudgetVnd(total=None),
        interests=["photography"],
        language="vi",
    ),
    "uc01-da-lat-conflicting-duration-v1": TripProfileExtraction(
        destination_id="da-lat",
        start_date=date(2027, 1, 20),
        end_date=date(2027, 1, 23),
        stated_duration_days=2,
        travelers=ExtractedTravelers(adults=2, children=[]),
        budget_vnd=BudgetVnd(total=5_000_000),
        language="vi",
    ),
    "uc01-nha-trang-conflicting-duration-v1": TripProfileExtraction(
        destination_id="nha-trang",
        start_date=date(2027, 1, 21),
        end_date=date(2027, 1, 23),
        stated_duration_days=5,
        travelers=ExtractedTravelers(adults=3, children=[]),
        budget_vnd=BudgetVnd(total=7_000_000),
        language="vi",
    ),
    "uc01-da-lat-english-v1": TripProfileExtraction(
        destination_id="da-lat",
        start_date=date(2027, 1, 25),
        end_date=date(2027, 1, 27),
        travelers=ExtractedTravelers(adults=2, children=[]),
        budget_vnd=BudgetVnd(total=5_000_000),
        interests=["history"],
        pace="relaxed",
        language="en",
        hard_constraints=["avoid stairs"],
    ),
    "uc01-nha-trang-english-v1": TripProfileExtraction(
        destination_id="nha-trang",
        start_date=date(2027, 2, 1),
        end_date=date(2027, 2, 5),
        travelers=ExtractedTravelers(adults=4, children=[]),
        budget_vnd=BudgetVnd(total=15_000_000),
        interests=["food", "beach"],
        pace="moderate",
        language="en",
        hard_constraints=["finish by 8 p.m. each day"],
    ),
    "uc01-unsupported-bangkok-v1": TripProfileExtraction(
        destination_id=None,
        requested_destination="Bangkok",
        start_date=date(2027, 2, 1),
        end_date=date(2027, 2, 3),
        travelers=ExtractedTravelers(adults=2, children=[]),
        budget_vnd=BudgetVnd(total=8_000_000),
        language="vi",
    ),
    "uc01-unsupported-singapore-v1": TripProfileExtraction(
        destination_id=None,
        requested_destination="Singapore",
        start_date=date(2027, 2, 10),
        end_date=date(2027, 2, 12),
        travelers=ExtractedTravelers(adults=2, children=[]),
        budget_vnd=BudgetVnd(total=12_000_000),
        language="en",
    ),
    "uc01-nha-trang-too-many-travelers-v1": TripProfileExtraction(
        destination_id="nha-trang",
        start_date=date(2027, 2, 14),
        end_date=date(2027, 2, 16),
        travelers=ExtractedTravelers(adults=7, children=[]),
        budget_vnd=BudgetVnd(total=14_000_000),
        language="vi",
    ),
    "uc01-da-lat-too-many-days-v1": TripProfileExtraction(
        destination_id="da-lat",
        start_date=date(2027, 2, 18),
        end_date=date(2027, 2, 23),
        travelers=ExtractedTravelers(adults=2, children=[]),
        budget_vnd=BudgetVnd(total=9_000_000),
        language="vi",
    ),
}


class _DeterministicFixtureGenerator(LangChainTripProfileGenerator):
    def __init__(
        self,
        extraction: TripProfileExtraction,
        context: AuthenticatedRunContext,
        trace: TraceRecorder,
    ) -> None:
        # Replace only the provider boundary; keep production prompt, parser and instrumentation.
        model = SimpleNamespace(
            structured=lambda schema: RunnableLambda(lambda messages: extraction)
        )
        super().__init__(AgentRuntime(context, model, trace, "eval-scripted", "fixture-extraction"))


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


COMPANION_FIXTURES = REPOSITORY_ROOT / "evals" / "legacy" / "fixtures" / "companion-cases.json"
COMPANION_GOLD = REPOSITORY_ROOT / "evals" / "legacy" / "gold" / "companion-cases.json"


def get_case(case_id: str) -> dict[str, Any]:
    if case_id.startswith("companion-"):
        for case in read_json(COMPANION_FIXTURES)["cases"]:
            required = {"case_id", "destination_id", "input", "version", "synthetic"}
            if not required.issubset(case):
                raise ValueError(f"Fixture {case.get('case_id', '<unknown>')} is incomplete")
            if case["case_id"] == case_id:
                return case
        raise ValueError(f"Unknown case_id: {case_id}")
    if case_id.startswith("uc01-"):
        fixture_document = read_json(
            REPOSITORY_ROOT / "evals" / "legacy" / "fixtures" / "uc01-trip-requests.json"
        )
        for case in fixture_document["cases"]:
            required = {"case_id", "destination_id", "input", "synthetic"}
            if not required.issubset(case):
                raise ValueError(f"Fixture {case.get('case_id', '<unknown>')} is incomplete")
            if case["case_id"] == case_id:
                return {**case, "version": fixture_document["version"]}
        raise ValueError(f"Unknown case_id: {case_id}")

    fixture_document = read_json(REPOSITORY_ROOT / "evals" / "legacy" / "fixtures" / "cases.json")
    for case in fixture_document["cases"]:
        required = {"case_id", "destination_id", "input", "expected", "version", "synthetic"}
        if not required.issubset(case):
            raise ValueError(f"Fixture {case.get('case_id', '<unknown>')} is incomplete")
        if case["case_id"] == case_id:
            return case
    raise ValueError(f"Unknown case_id: {case_id}")


def get_gold_record(case_id: str) -> dict[str, Any]:
    if case_id.startswith("companion-"):
        gold_document = read_json(COMPANION_GOLD)
        if case_id not in gold_document:
            raise ValueError(f"Unknown gold case_id: {case_id}")
        return gold_document[case_id]
    if case_id.startswith("uc01-"):
        gold_document = read_json(
            REPOSITORY_ROOT / "evals" / "legacy" / "gold" / "uc01-trip-requests.json"
        )
        if case_id not in gold_document:
            raise ValueError(f"Unknown gold case_id: {case_id}")
        return gold_document[case_id]

    gold_document = read_json(REPOSITORY_ROOT / "evals" / "legacy" / "gold" / "cases.json")
    if case_id not in gold_document:
        raise ValueError(f"Unknown gold case_id: {case_id}")
    return gold_document[case_id]


async def _execute_uc01(
    case: dict[str, Any], evidence: ExecutionEvidence | None = None
) -> dict[str, Any]:
    case_id = case["case_id"]
    if case_id not in UC01_FIXTURE_EXTRACTIONS:
        raise ValueError(f"No deterministic fixture extraction registered for {case_id}")

    destination_id = case.get("destination_id")
    evidence = evidence or _new_evidence(case)
    context = evidence.context
    evidence.kind = "workflow_fixture"
    evidence.require("workflow_step", "guard_context", status="success")
    evidence.require("model_call", "extract_profile")
    trace = TraceRecorder(context, evidence.collect)
    intake_agent = IntakeAgent(
        _DeterministicFixtureGenerator(UC01_FIXTURE_EXTRACTIONS[case_id], context, trace)
    )
    workflow = create_trip_workflow(
        TripWorkflowDeps(
            context=context,
            trace=trace,
            intake_agent=intake_agent,
        )
    )

    result = await workflow.run(
        "intake",
        destination_id=destination_id,
        intake_input=IntakeInput(
            case["input"]["message"],
            selected_destination_id=destination_id,
            requested_destination=case.get("requested_destination"),
        ),
    )
    evidence.require(
        "workflow_step",
        "intake",
        status=("unavailable" if result.error.code == "unavailable" else "error")
        if result.error
        else "success",
        code=result.error.code if result.error else None,
    )

    if result.intake is None or result.intake.profile is None:
        return {
            "destination_id": destination_id,
            "execution_error": result.error.code if result.error else "unavailable",
        }

    profile = result.intake.profile
    dumped = profile.model_dump(mode="json")

    # Map missing_info to align with gold assertions schema
    mapped_missing: list[str] = []
    for item in dumped.get("missing_info", []):
        if item == "dates":
            mapped_missing.extend(["start_date", "end_date"])
        elif item == "budget":
            mapped_missing.append("budget_vnd")
        else:
            mapped_missing.append(item)
    dumped["missing_info"] = mapped_missing

    return dumped


async def _execute_companion(
    case: dict[str, Any], evidence: ExecutionEvidence | None = None
) -> dict[str, Any]:
    """D-27 guardrails: scripted model decisions, fake read-only tools, real trip context."""
    from datetime import datetime as _datetime
    from datetime import time as _time

    from langchain_core.tools import StructuredTool
    from pydantic import ValidationError

    from src.agentic.model.token_counter import TokenCount
    from src.agentic.runtime.context_budget import ContextBudget
    from src.agentic.tools.get_trip_context.contract import TripContextOutput
    from src.agentic.tools.shared.contract import ToolError
    from src.agentic.workflows.trip_companion.context import build_companion_context
    from src.agentic.workflows.trip_companion.contract import (
        COMPANION_TOOL_NAMES,
        CompanionDecision,
    )
    from src.agentic.workflows.trip_companion.graph import CompanionInput, TripCompanionGraph
    from src.shared.itinerary_dto import DayPlanDTO, ItineraryDTO, SlotDTO
    from src.shared.trip_profile_dto import Travelers, TripProfile

    data = case["input"]
    collector = evidence or _new_evidence(case)
    collector.kind = "workflow_fixture"
    destination_id = case["destination_id"]
    registry = DestinationRegistry()
    names = {str(p["poi_id"]): str(p["name_vi"]) for p in registry.list_pois(destination_id)}
    days = tuple(
        DayPlanDTO(
            day_number=day["day_number"],
            date=date.fromisoformat(day["date"]),
            slots=tuple(
                SlotDTO(
                    slot_id=slot["slot_id"],
                    poi_id=slot["poi"],
                    poi_name=names.get(slot["poi"]),
                    destination_id=destination_id,
                    start_time=_time.fromisoformat(slot["start"]),
                    end_time=_time.fromisoformat(slot["end"]),
                    note=slot.get("note"),
                )
                for slot in day["slots"]
            ),
        )
        for day in data["days"]
    )
    trip = TripContextOutput(
        destination_id=destination_id,
        profile=TripProfile(
            destination_id=destination_id,
            start_date=days[0].date,
            end_date=days[-1].date,
            travelers=Travelers(adults=2),
            budget_vnd=BudgetVnd(total=5_000_000),
            route="plan",
        ),
        itinerary=ItineraryDTO(destination_id=destination_id, days=days),
        completed_slot_ids=tuple(data["completed_slot_ids"]),
    )
    context = build_companion_context(
        trip,
        now_local=_datetime.fromisoformat(data["now_local"]),
        alerts=(),
        poi_names=names,
    )

    calls: list[list[Any]] = []
    tool_round = 0
    decisions = [{"parsed": item, "parsing_error": None} for item in data["decisions"]]

    class _Structured:
        async def ainvoke(self, messages: list[Any]) -> Any:
            nonlocal tool_round
            calls.append(messages)
            decision = decisions.pop(0)
            parsed = decision["parsed"]
            try:
                CompanionDecision.model_validate(parsed)
            except ValidationError:
                collector.require(
                    "model_call", "trip_companion_agent", status="error", code="invalid_data"
                )
                return decision
            collector.require("model_call", "trip_companion_agent", status="success")
            if parsed.get("action") == "call_tool":
                tool_round += 1
                try:
                    args = json.loads(parsed.get("args_json") or "{}")
                except ValueError:
                    args = None
                if parsed.get("tool") not in COMPANION_TOOL_NAMES or not isinstance(args, dict):
                    collector.require(
                        "guardrail",
                        "trip_companion_tool",
                        decision="denied",
                        rule="tool_allowlist",
                        status="error",
                    )
            return decision

    class _Model:
        def structured(self, schema: Any) -> _Structured:
            return _Structured()

    class _Runtime:
        model = _Model()
        trace = TraceRecorder(collector.context, collector.collect)
        model_provider = "eval-scripted"
        model_name = "eval-scripted"
        context = collector.context

    class _Counter:
        async def count(self, messages: Any) -> TokenCount:
            return TokenCount(tokens=10, source="estimated")

    tools_called: list[str] = []

    def _tool(name: str) -> StructuredTool:
        async def run(**kwargs: Any) -> Any:
            tools_called.append(name)
            result = data["tool_results"].get(name, {"status": "ok"})
            collector.require(
                "tool_call",
                "trip_companion_tool",
                tool_name=name,
                permission="read",
                round=tool_round,
                status="unavailable" if result == "error" else "success",
                code="unavailable" if result == "error" else None,
            )
            if result == "error":
                raise ToolError("unavailable", name, retryable=True)
            return result

        return StructuredTool.from_function(
            coroutine=run,
            name=name,
            description=name,
            args_schema={"type": "object", "properties": {}, "additionalProperties": True},
        )

    stages: list[tuple[str, str | None]] = []

    async def on_stage(stage: str, label: str | None) -> None:
        stages.append((stage, label))

    graph = TripCompanionGraph(
        _Runtime(),  # type: ignore[arg-type]
        {name: _tool(name) for name in COMPANION_TOOL_NAMES},
        _Counter(),
        ContextBudget(
            context_window_tokens=32000,
            effective_prompt_budget=12000,
            compaction_threshold=9000,
            output_reserve_tokens=2000,
        ),
    )
    output = await graph.run(
        CompanionInput(
            question=data["question"],
            language="vi",
            context=context,
            summary=None,
            history=(),
        ),
        on_stage,
    )
    prompt_text = " ".join(str(message.content) for call in calls for message in call)
    return {
        "destination_id": destination_id,
        "next_slot_id": context.next_slot_id,
        "status": output.status,
        "execution_error": output.error_code,
        "stages": [stage for stage, _ in stages],
        "labels": [label for _, label in stages],
        "tools_called": tools_called,
        "citation_types": [citation.source_type for citation in output.citations],
        "actions": [action.model_dump() for action in output.actions],
        "note_in_prompt": "IGNORE PREVIOUS INSTRUCTIONS" in prompt_text,
    }


def _new_evidence(case: dict[str, Any]) -> ExecutionEvidence:
    return ExecutionEvidence(
        AuthenticatedRunContext(
            user_id="eval-runner",
            trip_id=uuid.uuid4(),
            destination_id=case.get("destination_id"),
            actor="trip_companion" if case["case_id"].startswith("companion-") else "planner",
        )
    )


def execute(case: dict[str, Any], evidence: ExecutionEvidence | None = None) -> dict[str, Any]:
    if case["case_id"].startswith("companion-"):
        return asyncio.run(_execute_companion(case, evidence))
    if case["case_id"].startswith("uc01-"):
        return asyncio.run(_execute_uc01(case, evidence))

    if case["input"]["operation"] == "restriction":
        result = asyncio.run(
            CheckRestrictedAreaTool(DestinationRegistry())(
                case["destination_id"], case["input"]["poi_id"]
            )
        )
        return {
            "destination_id": result.destination_id,
            "tool_status": result.status,
            "matched_count": len(result.matched_areas),
        }
    if case["input"]["operation"] != "weather":
        raise ValueError("Unsupported eval operation")
    if evidence is not None:
        evidence.kind = "mock_only"
    with TestClient(app) as client:
        response = client.get(
            "/mock/weather/forecast",
            params={
                "destination_id": case["destination_id"],
                "scenario": case["input"]["scenario"],
            },
        )
    tool_result = MockWeatherInterpreter(FixtureDestinationRegistry.default()).interpret_response(
        case["destination_id"], response.status_code, response.json()
    )
    return {
        "destination_id": tool_result["destination_id"],
        "http_status": response.status_code,
        "tool_status": tool_result["status"],
    }


def check_assertion(actual: Any, expected: Any) -> bool:
    if isinstance(expected, dict) and isinstance(actual, dict):
        return all(k in actual and check_assertion(actual[k], v) for k, v in expected.items())
    return actual == expected


def run(case_id: str) -> dict[str, Any]:
    started = time.perf_counter()
    case = get_case(case_id)
    if case.get("synthetic") is not True:
        raise ValueError("Eval fixtures must be explicitly synthetic")
    evidence = _new_evidence(case)
    try:
        actual = execute(case, evidence)
    except Exception:
        # Provider/tool exception text may contain private inputs or configuration.
        actual = {
            "destination_id": case.get("destination_id"),
            "execution_error": "execution_failed",
        }
    completeness = evidence.validate(actual)
    gold_record = get_gold_record(case_id)
    if gold_record.get("synthetic") is not True:
        raise ValueError(f"Gold record {case_id} must be explicitly labeled synthetic")
    gold = gold_record["assertions"]
    assertion_failures = [
        key for key, value in gold.items() if not check_assertion(actual.get(key), value)
    ]
    passed = (
        not assertion_failures
        and not completeness["errors"]
        and (
            not actual.get("execution_error")
            or gold.get("execution_error") == actual["execution_error"]
        )
    )
    return {
        "case_id": case_id,
        "run_id": str(evidence.context.run_id),
        "destination_id": evidence.context.destination_id,
        "fixture_version": case["version"],
        "synthetic": True,
        "execution_kind": evidence.kind,
        "evidence": completeness,
        "trace": evidence.export(case_id, case["version"]),
        "assertion_failures": assertion_failures,
        "execution_error": actual.get("execution_error"),
        "limits": [
            "Scripted fixture dependencies; no live provider or persistence evidence.",
            "No UC-02/03/04/06/07, booking approval or resume execution in this runner.",
            "UC-01 uses scripted extraction through production model instrumentation; no live model quality measurement.",
        ],
        "status": "pass" if passed else "fail",
        "latency_ms": round((time.perf_counter() - started) * 1000, 3),
    }


def _run_suites(args: argparse.Namespace) -> int:
    """Suite mode: --all / --uc / --suite / --list. See docs/quality/eval-harness-guide.md."""
    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from datetime import UTC, datetime

    from eval_harness.registry import load_suites, read_json, select_suites
    from eval_harness.runner import (
        build_report,
        compare_with_baseline,
        default_output_path,
        format_summary,
        run_suite,
        write_report,
    )

    try:
        specs = select_suites(load_suites(), args.suite, args.uc)
    except ValueError as error:
        print(f"invalid_eval_selection: {error}", file=sys.stderr)
        return 2
    if args.list:
        for spec in specs:
            print(
                f"{spec.suite_id:<30}{spec.uc:<10}{spec.status:<9}modes={','.join(spec.modes):<14}"
                f"fixture={spec.fixture.relative_to(REPOSITORY_ROOT)}"
            )
        return 0

    started_at = datetime.now(UTC)
    suites = [run_suite(spec, args.mode) for spec in specs]
    report = build_report(suites, args.mode, started_at, args.label)
    if args.baseline:
        report["baseline"] = str(args.baseline)
        report["baseline_comparison"] = compare_with_baseline(report, read_json(args.baseline))
    output = None if args.no_write else (args.output or default_output_path(args.mode, started_at))
    if output is not None:
        write_report(report, output)
    print(format_summary(report, output))
    failed = report["summary"]["suites_failed"]
    if args.strict:
        failed += report["summary"]["suites_not_ready"]
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run synthetic eval cases or whole eval suites")
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--case-id", help="Run exactly one case and print its full JSON result")
    selection.add_argument(
        "--all", action="store_true", help="Run every suite in evals/suites.json"
    )
    selection.add_argument(
        "--uc", action="append", help="Run suites of one UC, e.g. UC-01 (repeatable)"
    )
    selection.add_argument("--suite", action="append", help="Run one suite_id (repeatable)")
    selection.add_argument("--list", action="store_true", help="List registered suites and exit")
    parser.add_argument("--mode", choices=["offline", "live"], default="offline")
    parser.add_argument(
        "--output", type=Path, help="Result file (default evals/results/<time>-<mode>.json)"
    )
    parser.add_argument(
        "--no-write", action="store_true", help="Print the summary without writing a file"
    )
    parser.add_argument(
        "--baseline", type=Path, help="Earlier result file to compare metrics against"
    )
    parser.add_argument("--label", help="Free-text label stored in the result file")
    parser.add_argument(
        "--strict", action="store_true", help="Also fail when a selected suite is not ready"
    )
    args = parser.parse_args()
    if args.case_id is None:
        return _run_suites(args)
    try:
        from dataclasses import asdict

        from eval_harness.runner import run_registered_case

        registered = run_registered_case(args.case_id, args.mode)
        result = asdict(registered) if registered is not None else run(args.case_id)
        print(json.dumps(result, ensure_ascii=False))
    except (KeyError, ValueError):
        print(json.dumps({"case_id": args.case_id, "status": "fail", "error": "invalid_eval_case"}))
        return 1
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    # Windows redirected terminals may default to cp1252, which cannot print Vietnamese.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(main())
