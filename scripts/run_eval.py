"""Run exactly one deterministic eval case against the in-process mock service or LangGraph."""

import argparse
import asyncio
from datetime import date
import json
from pathlib import Path
import sys
import time
from typing import Any
import uuid

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = REPOSITORY_ROOT / "apps" / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from src.agentic.runtime.context import AuthenticatedRunContext  # noqa: E402
from src.agentic.trace.event_recorder import TraceRecorder  # noqa: E402
from src.agentic.workflows.intake.contract import (  # noqa: E402
    ExtractedTravelers,
    ModelResult,
    TripProfileExtraction,
    TripProfilePromptInput,
)
from src.agentic.workflows.intake.graph import IntakeAgent  # noqa: E402
from src.agentic.workflows.trip.contract import IntakeInput, TripWorkflowDeps  # noqa: E402
from src.agentic.workflows.trip.graph import create_trip_workflow  # noqa: E402
from src.shared.trip_profile_dto import BudgetVnd  # noqa: E402
from src.app import app  # noqa: E402
from src.agentic.tools.check_restricted_area.tool import CheckRestrictedAreaTool  # noqa: E402
from src.modules.mocks.fixture_destination_registry import FixtureDestinationRegistry  # noqa: E402
from src.modules.mocks.mock_weather_interpreter import MockWeatherInterpreter  # noqa: E402
from src.services.destination_registry import DestinationRegistry  # noqa: E402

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


class _DeterministicFixtureGenerator:
    def __init__(self, extraction: TripProfileExtraction) -> None:
        self.extraction = extraction

    async def generate_trip_profile(
        self, prompt_input: TripProfilePromptInput
    ) -> ModelResult[TripProfileExtraction]:
        del prompt_input
        return ModelResult(
            output=self.extraction,
            input_tokens=50,
            cached_input_tokens=0,
            output_tokens=50,
            token_source="fixture",
        )


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def get_case(case_id: str) -> dict[str, Any]:
    if case_id.startswith("uc01-"):
        fixture_document = read_json(
            REPOSITORY_ROOT / "evals" / "fixtures" / "uc01-trip-requests.json"
        )
        for case in fixture_document["cases"]:
            required = {"case_id", "destination_id", "input", "synthetic"}
            if not required.issubset(case):
                raise ValueError(f"Fixture {case.get('case_id', '<unknown>')} is incomplete")
            if case["case_id"] == case_id:
                return case
        raise ValueError(f"Unknown case_id: {case_id}")

    fixture_document = read_json(REPOSITORY_ROOT / "evals" / "fixtures" / "cases.json")
    for case in fixture_document["cases"]:
        required = {"case_id", "destination_id", "input", "expected", "version", "synthetic"}
        if not required.issubset(case):
            raise ValueError(f"Fixture {case.get('case_id', '<unknown>')} is incomplete")
        if case["case_id"] == case_id:
            return case
    raise ValueError(f"Unknown case_id: {case_id}")


def get_gold_record(case_id: str) -> dict[str, Any]:
    if case_id.startswith("uc01-"):
        gold_document = read_json(REPOSITORY_ROOT / "evals" / "gold" / "uc01-trip-requests.json")
        if case_id not in gold_document:
            raise ValueError(f"Unknown gold case_id: {case_id}")
        return gold_document[case_id]

    gold_document = read_json(REPOSITORY_ROOT / "evals" / "gold" / "cases.json")
    if case_id not in gold_document:
        raise ValueError(f"Unknown gold case_id: {case_id}")
    return gold_document[case_id]


async def _execute_uc01(case: dict[str, Any]) -> dict[str, Any]:
    case_id = case["case_id"]
    if case_id not in UC01_FIXTURE_EXTRACTIONS:
        raise ValueError(f"No deterministic fixture extraction registered for {case_id}")

    destination_id = case.get("destination_id")
    context = AuthenticatedRunContext(
        user_id="eval-runner",
        trip_id=uuid.uuid4(),
        destination_id=destination_id,
    )

    async def _noop_sink(event: Any) -> None:
        del event

    trace = TraceRecorder(context, _noop_sink)
    intake_agent = IntakeAgent(_DeterministicFixtureGenerator(UC01_FIXTURE_EXTRACTIONS[case_id]))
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

    if result.intake is None or result.intake.profile is None:
        raise ValueError(f"LangGraph intake workflow failed for {case_id}: {result.error}")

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


def execute(case: dict[str, Any]) -> dict[str, Any]:
    if case["case_id"].startswith("uc01-"):
        return asyncio.run(_execute_uc01(case))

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
    run_id = str(uuid.uuid4())
    started = time.perf_counter()
    case = get_case(case_id)
    actual = execute(case)
    gold_record = get_gold_record(case_id)
    if gold_record.get("synthetic") is not True:
        raise ValueError(f"Gold record {case_id} must be explicitly labeled synthetic")
    gold = gold_record["assertions"]
    passed = all(check_assertion(actual.get(key), value) for key, value in gold.items())
    return {
        "case_id": case_id,
        "run_id": run_id,
        "status": "pass" if passed else "fail",
        "latency_ms": round((time.perf_counter() - started) * 1000, 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run one synthetic QA eval case")
    parser.add_argument("--case-id", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.case_id), ensure_ascii=False))
    except (KeyError, ValueError) as exc:
        print(json.dumps({"case_id": args.case_id, "status": "fail", "error": str(exc)}))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
