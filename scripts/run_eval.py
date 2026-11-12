"""Run exactly one deterministic eval case against the in-process mock service."""

import argparse
import asyncio
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = REPOSITORY_ROOT / "apps" / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from src.app import app  # noqa: E402
from src.agentic.tools.check_restricted_area.tool import CheckRestrictedAreaTool  # noqa: E402
from src.modules.mocks.fixture_destination_registry import FixtureDestinationRegistry  # noqa: E402
from src.modules.mocks.mock_weather_interpreter import MockWeatherInterpreter  # noqa: E402
from src.services.destination_registry import DestinationRegistry  # noqa: E402


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def get_case(case_id: str) -> dict[str, Any]:
    fixture_document = read_json(REPOSITORY_ROOT / "evals" / "fixtures" / "cases.json")
    for case in fixture_document["cases"]:
        required = {"case_id", "destination_id", "input", "expected", "version", "synthetic"}
        if not required.issubset(case):
            raise ValueError(f"Fixture {case.get('case_id', '<unknown>')} is incomplete")
        if case["case_id"] == case_id:
            return case
    raise ValueError(f"Unknown case_id: {case_id}")


def execute(case: dict[str, Any]) -> dict[str, Any]:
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


def run(case_id: str) -> dict[str, Any]:
    run_id = str(uuid.uuid4())
    started = time.perf_counter()
    case = get_case(case_id)
    actual = execute(case)
    gold_record = read_json(REPOSITORY_ROOT / "evals" / "gold" / "cases.json")[case_id]
    if gold_record.get("synthetic") is not True:
        raise ValueError(f"Gold record {case_id} must be explicitly labeled synthetic")
    gold = gold_record["assertions"]
    passed = all(actual.get(key) == value for key, value in gold.items())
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
