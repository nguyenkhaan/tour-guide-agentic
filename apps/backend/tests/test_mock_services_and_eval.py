import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.app import app
from src.modules.mocks.fixture_destination_registry import FixtureDestinationRegistry
from src.modules.mocks.mock_weather_interpreter import MockWeatherInterpreter

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


class TripRequestFixtureTests(unittest.TestCase):
    def test_versioned_trip_requests_have_separate_gold_for_each_case(self) -> None:
        evals = REPOSITORY_ROOT / "evals"
        fixture = json.loads(
            (evals / "fixtures/uc01-trip-requests.json").read_text(encoding="utf-8")
        )
        gold = json.loads((evals / "gold/uc01-trip-requests.json").read_text(encoding="utf-8"))
        cases = fixture["cases"]
        case_ids = {case["case_id"] for case in cases}

        self.assertEqual(len(cases), 15)
        self.assertEqual(len(case_ids), len(cases))
        self.assertEqual(case_ids, set(gold))
        self.assertEqual({case["destination_id"] for case in cases}, {"da-lat", "nha-trang", None})
        self.assertEqual(
            {record["assertions"]["route"] for record in gold.values()},
            {"plan", "ask_user", "unsupported"},
        )
        for case in cases:
            expected = gold[case["case_id"]]
            self.assertEqual(set(case), {"case_id", "destination_id", "synthetic", "input"})
            self.assertEqual(set(case["input"]), {"message"})
            self.assertTrue(case["input"]["message"].strip())
            self.assertTrue(case["synthetic"] and expected["synthetic"])
            self.assertEqual(expected["version"], fixture["version"])
            self.assertEqual(expected["assertions"]["destination_id"], case["destination_id"])


class MockServiceContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_mock_routes_are_not_part_of_the_public_openapi_contract(self) -> None:
        paths = self.client.get("/openapi.json").json()["paths"]

        self.assertNotIn("/mock/weather/forecast", paths)
        self.assertNotIn("/mock/booking/search", paths)

    def test_registry_loads_the_two_synthetic_destinations(self) -> None:
        registry = FixtureDestinationRegistry.default()

        self.assertEqual(registry.destination_ids, ("da-lat", "nha-trang"))
        self.assertTrue(all(record["synthetic"] for record in registry.records))

    def test_weather_exposes_success_rate_limit_and_anomalous_faults(self) -> None:
        success = self.client.get("/mock/weather/forecast", params={"destination_id": "da-lat"})
        rate_limited = self.client.get(
            "/mock/weather/forecast",
            params={"destination_id": "da-lat", "scenario": "rate_limited"},
        )
        anomalous = self.client.get(
            "/mock/weather/forecast",
            params={"destination_id": "nha-trang", "scenario": "anomalous"},
        )

        self.assertEqual(success.status_code, 200)
        self.assertTrue(success.json()["synthetic"])
        self.assertEqual(rate_limited.status_code, 429)
        self.assertEqual(rate_limited.json()["error"]["code"], "RATE_LIMITED")
        self.assertEqual(anomalous.status_code, 200)
        self.assertTrue(anomalous.json()["data_quality"]["anomalous"])

    def test_weather_timeout_mode_delays_then_returns_a_gateway_timeout(self) -> None:
        response = self.client.get(
            "/mock/weather/forecast",
            params={
                "destination_id": "da-lat",
                "scenario": "timeout",
                "delay_ms": 1,
            },
        )

        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()["error"]["code"], "UPSTREAM_TIMEOUT")

    def test_weather_tool_rejects_anomalous_payload_without_cross_destination_data(self) -> None:
        response = self.client.get(
            "/mock/weather/forecast",
            params={"destination_id": "nha-trang", "scenario": "anomalous"},
        )

        result = MockWeatherInterpreter(FixtureDestinationRegistry.default()).interpret_response(
            "nha-trang", response.status_code, response.json()
        )

        self.assertEqual(result["status"], "untrusted_data")
        self.assertEqual(result["destination_id"], "nha-trang")

    def test_booking_requires_approval_to_confirm_or_cancel(self) -> None:
        search = self.client.get("/mock/booking/search", params={"destination_id": "nha-trang"})
        option_id = search.json()["items"][0]["option_id"]
        hold = self.client.post(
            "/mock/booking/hold",
            json={"destination_id": "nha-trang", "option_id": option_id},
        )
        missing_confirm_approval = self.client.post("/mock/booking/confirm", json={"hold_id": "x"})
        missing_cancel_approval = self.client.post("/mock/booking/cancel", json={"booking_id": "x"})
        confirmed = self.client.post(
            "/mock/booking/confirm",
            json={"hold_id": "x", "approval_id": "approval-demo-001"},
        )

        self.assertEqual(search.status_code, 200)
        self.assertEqual(hold.status_code, 403)
        self.assertEqual(missing_confirm_approval.status_code, 403)
        self.assertEqual(missing_cancel_approval.status_code, 403)
        self.assertEqual(confirmed.status_code, 403)


class EvalRunnerContractTests(unittest.TestCase):
    def test_failed_eval_returns_nonzero_exit_status(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "release_eval_runner", REPOSITORY_ROOT / "scripts/run_eval.py"
        )
        assert spec is not None and spec.loader is not None
        runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runner)
        with (
            patch.object(
                runner, "run", return_value={"case_id": "synthetic-failure", "status": "fail"}
            ),
            patch.object(sys, "argv", ["run_eval.py", "--case-id", "synthetic-failure"]),
            patch("builtins.print"),
        ):
            self.assertEqual(runner.main(), 1)

    def test_all_public_fixture_records_are_explicitly_synthetic(self) -> None:
        fixture_document = json.loads(
            (REPOSITORY_ROOT / "evals" / "fixtures" / "cases.json").read_text(encoding="utf-8")
        )
        destination_document = json.loads(
            (REPOSITORY_ROOT / "evals" / "fixtures" / "destinations.json").read_text(
                encoding="utf-8"
            )
        )
        records = fixture_document["cases"] + destination_document["records"]

        self.assertTrue(all(record.get("synthetic") is True for record in records))

    def test_runner_emits_a_result_for_a_single_case(self) -> None:
        completed = subprocess.run(
            [
                sys.executable,
                "scripts/run_eval.py",
                "--case-id",
                "weather-da-lat-success-v1",
            ],
            cwd=REPOSITORY_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )

        result = json.loads(completed.stdout)
        self.assertEqual(result["case_id"], "weather-da-lat-success-v1")
        self.assertEqual(result["status"], "pass")
        self.assertIsInstance(result["run_id"], str)
        self.assertGreaterEqual(result["latency_ms"], 0)


if __name__ == "__main__":
    unittest.main()
