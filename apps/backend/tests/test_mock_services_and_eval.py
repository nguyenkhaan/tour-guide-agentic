import importlib.util
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from src.app import app
from src.modules.mocks.fixture_destination_registry import FixtureDestinationRegistry
from src.modules.mocks.mock_weather_interpreter import MockWeatherInterpreter

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


class TripRequestFixtureTests(unittest.TestCase):
    def test_versioned_trip_requests_have_separate_gold_for_each_case(self) -> None:
        evals = REPOSITORY_ROOT / "evals"
        fixture = json.loads(
            (evals / "legacy/fixtures/uc01-trip-requests.json").read_text(encoding="utf-8")
        )
        gold = json.loads(
            (evals / "legacy/gold/uc01-trip-requests.json").read_text(encoding="utf-8")
        )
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

    def setUp(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "eval_runner_under_test", REPOSITORY_ROOT / "scripts/run_eval.py"
        )
        assert spec is not None and spec.loader is not None
        self.runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.runner)

    def test_all_workflow_fixtures_collect_actual_correlated_evidence(self) -> None:
        fixtures = [
            *self.runner.UC01_FIXTURE_EXTRACTIONS,
            *(
                case["case_id"]
                for case in self.runner.read_json(self.runner.COMPANION_FIXTURES)["cases"]
            ),
        ]
        for case_id in fixtures:
            with self.subTest(case_id=case_id):
                result = self.runner.run(case_id)
                self.assertEqual(result["status"], "pass", result)
                self.assertEqual(result["evidence"]["status"], "complete")
                self.assertTrue(result["trace"])
                self.assertTrue(result["synthetic"])
                self.assertTrue(result["fixture_version"])
                for event in result["trace"]:
                    self.assertEqual(event["run_id"], result["run_id"])
                    self.assertEqual(event["destination_id"], result["destination_id"])
                    self.assertEqual(event["case_id"], case_id)

    def test_deleting_each_emitted_event_fails_even_when_output_matches_gold(self) -> None:
        for case_id in (
            "uc01-da-lat-nature-v1",
            "uc01-nha-trang-no-budget-v1",
            "uc01-unsupported-bangkok-v1",
            "companion-da-lat-next-stop-v1",
            "companion-da-lat-weather-unavailable-v1",
            "companion-nha-trang-injection-in-note-v1",
            "companion-da-lat-knowledge-tool-denied-v2",
        ):
            baseline = self.runner.run(case_id)
            self.assertEqual(baseline["status"], "pass", baseline)
            original = self.runner.TraceRecorder.record
            for removed in range(len(baseline["trace"])):
                count = 0

                async def drop(recorder, **kwargs):
                    nonlocal count
                    index = count
                    count += 1
                    if index == removed:
                        return uuid4()
                    return await original(recorder, **kwargs)

                with self.subTest(case_id=case_id, removed=removed):
                    with patch.object(self.runner.TraceRecorder, "record", drop):
                        result = self.runner.run(case_id)
                    self.assertEqual(result["status"], "fail")
                    self.assertEqual(result["assertion_failures"], [])
                    self.assertTrue(result["evidence"]["errors"])

    def test_missing_event_sets_cli_exit_code_with_correct_output(self) -> None:
        original = self.runner.TraceRecorder.record

        async def drop_intake(recorder, **kwargs):
            if kwargs["node"] == "intake":
                return uuid4()
            return await original(recorder, **kwargs)

        with patch.object(self.runner.TraceRecorder, "record", drop_intake):
            with patch.object(sys, "argv", ["run_eval.py", "--case-id", "uc01-da-lat-nature-v1"]):
                with patch("sys.stdout", new_callable=io.StringIO) as stdout:
                    exit_code = self.runner.main()
        result = json.loads(stdout.getvalue())
        self.assertEqual(exit_code, 1)
        self.assertEqual(result["assertion_failures"], [])
        self.assertIn("missing_event:workflow_step:intake", result["evidence"]["errors"])

    def test_incomplete_call_metadata_fails_even_when_output_matches(self) -> None:
        case_id = "companion-da-lat-weather-unavailable-v1"
        for event_type, field in (
            ("tool_call", "permission"),
            ("tool_call", "arguments_redacted"),
            ("tool_call", "result_summary"),
            ("model_call", "model_config_version"),
            ("model_call", "token_source"),
            ("model_call", "cost_status"),
            ("model_call", "attempt"),
        ):
            original = self.runner.ExecutionEvidence.collect

            async def strip(collector, event):
                if event.event_type == event_type:
                    event = event.model_copy(
                        update={"payload": event.payload.model_copy(update={field: None})}
                    )
                await original(collector, event)

            with self.subTest(event_type=event_type, field=field):
                with patch.object(self.runner.ExecutionEvidence, "collect", strip):
                    result = self.runner.run(case_id)
                self.assertEqual(result["assertion_failures"], [])
                self.assertEqual(result["status"], "fail")
                self.assertTrue(result["evidence"]["errors"])

    def test_uc01_executes_instrumented_model_boundary(self) -> None:
        result = self.runner.run("uc01-da-lat-nature-v1")
        self.assertEqual(result["status"], "pass", result)
        calls = [event for event in result["trace"] if event["event_type"] == "model_call"]
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["node"], "extract_profile")

    def test_model_usage_cannot_claim_availability_without_measurements(self) -> None:
        for metadata in (
            {"token_source": "provider"},
            {"token_source": "estimated"},
            {"cost_status": "provider", "api_cost_usd": None},
            {"cost_status": "estimated", "api_cost_usd": None},
            {"attempt": 1, "retry_count": 1},
            {
                "token_source": "provider",
                "input_tokens": 5,
                "output_tokens": 1,
                "cached_input_tokens": 6,
            },
        ):
            original = self.runner.ExecutionEvidence.collect

            async def corrupt(collector, event):
                if event.event_type == "model_call":
                    event = event.model_copy(
                        update={"payload": event.payload.model_copy(update=metadata)}
                    )
                await original(collector, event)

            with self.subTest(metadata=metadata):
                with patch.object(self.runner.ExecutionEvidence, "collect", corrupt):
                    result = self.runner.run("uc01-da-lat-nature-v1")
                self.assertEqual(result["assertion_failures"], [])
                self.assertEqual(result["status"], "fail")

    def test_corrupt_correlation_destination_and_error_codes_fail(self) -> None:
        for field, value in (
            ("run_id", uuid4()),
            ("trip_id", uuid4()),
            ("user_id", "other-eval-user"),
            ("destination_id", "nha-trang"),
            ("destination_id", None),
            ("parent_event_id", uuid4()),
        ):
            original = self.runner.ExecutionEvidence.collect

            async def corrupt(collector, event):
                await original(collector, event.model_copy(update={field: value}))

            with self.subTest(field=field, value=value):
                with patch.object(self.runner.ExecutionEvidence, "collect", corrupt):
                    result = self.runner.run("uc01-da-lat-nature-v1")
                self.assertEqual(result["status"], "fail")
                self.assertTrue(result["evidence"]["errors"])

        original_record = self.runner.TraceRecorder.record

        async def remove_error_code(recorder, **kwargs):
            if kwargs["status"] == "unavailable":
                kwargs["metadata"] = {**kwargs.get("metadata", {}), "code": None}
            return await original_record(recorder, **kwargs)

        with patch.object(self.runner.TraceRecorder, "record", remove_error_code):
            result = self.runner.run("companion-da-lat-weather-unavailable-v1")
        self.assertEqual(result["status"], "fail")

    def test_actual_tool_denial_requires_guardrail_evidence(self) -> None:
        case_id = "companion-nha-trang-injection-in-note-v1"
        case = self.runner.get_case(case_id)
        # Invalid arguments for an allowed tool reach the actual tool guardrail node.
        case["input"]["decisions"][0].update(tool="get_weather_forecast", args_json="[]")
        with patch.object(self.runner, "get_case", return_value=case):
            result = self.runner.run(case_id)
            self.assertEqual(result["status"], "pass", result)
            self.assertIn("guardrail", [event["event_type"] for event in result["trace"]])
            original = self.runner.TraceRecorder.record

            async def drop_guardrail(recorder, **kwargs):
                if kwargs["event_type"] == "guardrail":
                    return uuid4()
                return await original(recorder, **kwargs)

            with patch.object(self.runner.TraceRecorder, "record", drop_guardrail):
                result = self.runner.run(case_id)
            self.assertEqual(result["status"], "fail")
            self.assertIn(
                "missing_event:guardrail:trip_companion_tool", result["evidence"]["errors"]
            )

    def test_successful_tool_call_requires_its_event(self) -> None:
        case_id = "companion-da-lat-weather-unavailable-v1"
        case = self.runner.get_case(case_id)
        case["input"]["tool_results"]["get_weather_forecast"] = {"status": "ok"}
        with patch.object(self.runner, "get_case", return_value=case):
            result = self.runner.run(case_id)
            self.assertEqual(result["evidence"]["status"], "complete", result)
            tools = [event for event in result["trace"] if event["event_type"] == "tool_call"]
            self.assertEqual(len(tools), 1)
            self.assertEqual(tools[0]["status"], "success")
            original = self.runner.TraceRecorder.record

            async def drop_tool(recorder, **kwargs):
                if kwargs["event_type"] == "tool_call":
                    return uuid4()
                return await original(recorder, **kwargs)

            with patch.object(self.runner.TraceRecorder, "record", drop_tool):
                result = self.runner.run(case_id)
            self.assertEqual(result["status"], "fail")
            self.assertIn(
                "missing_event:tool_call:trip_companion_tool", result["evidence"]["errors"]
            )

    def test_successful_intake_cannot_have_a_failed_node_span(self) -> None:
        original = self.runner.TraceRecorder.record

        async def failed_span(recorder, **kwargs):
            if kwargs["node"] == "intake":
                kwargs["status"] = "unavailable"
                kwargs["metadata"] = {**kwargs.get("metadata", {}), "code": "unavailable"}
            return await original(recorder, **kwargs)

        with patch.object(self.runner.TraceRecorder, "record", failed_span):
            result = self.runner.run("uc01-da-lat-nature-v1")
        self.assertEqual(result["status"], "fail")

    def test_execution_failure_preserves_partial_trace_without_exception_text(self) -> None:
        from src.agentic.tools.shared.contract import ToolError

        async def unavailable(*args, **kwargs):
            raise ToolError("unavailable", "synthetic-private-message")

        with patch.object(
            self.runner._DeterministicFixtureGenerator, "generate_trip_profile", unavailable
        ):
            result = self.runner.run("uc01-da-lat-nature-v1")
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["execution_error"], "unavailable")
        self.assertTrue(any(event["code"] == "unavailable" for event in result["trace"]))
        self.assertNotIn("synthetic-private-message", json.dumps(result))

        with patch.object(
            self.runner, "execute", side_effect=RuntimeError("synthetic-private-exception")
        ):
            result = self.runner.run("uc01-da-lat-nature-v1")
        self.assertEqual(result["status"], "fail")
        self.assertIn("execution_error_evidence_missing", result["evidence"]["errors"])
        self.assertNotIn("synthetic-private-exception", json.dumps(result))

    def test_expected_failure_passes_only_with_matching_gold_and_complete_evidence(self) -> None:
        from langchain_core.runnables import RunnableLambda

        from src.agentic.tools.shared.contract import ToolError

        async def unavailable(messages):
            raise ToolError("unavailable", "model")

        expected = {
            "synthetic": True,
            "assertions": {
                "destination_id": "da-lat",
                "execution_error": "unavailable",
            },
        }
        with (
            patch.object(self.runner, "RunnableLambda", return_value=RunnableLambda(unavailable)),
            patch.object(self.runner, "get_gold_record", return_value=expected),
        ):
            result = self.runner.run("uc01-da-lat-nature-v1")
            self.assertEqual(result["assertion_failures"], [])
            self.assertEqual(result["evidence"]["status"], "complete")
            self.assertEqual(result["status"], "pass")
            original = self.runner.TraceRecorder.record

            async def drop_model(recorder, **kwargs):
                if kwargs["event_type"] == "model_call":
                    return uuid4()
                return await original(recorder, **kwargs)

            with patch.object(self.runner.TraceRecorder, "record", drop_model):
                missing = self.runner.run("uc01-da-lat-nature-v1")
            self.assertEqual(missing["status"], "fail")

    def test_unsupported_null_is_explicitly_na_but_still_requires_trace(self) -> None:
        result = self.runner.run("uc01-unsupported-bangkok-v1")
        self.assertEqual(result["status"], "pass")
        self.assertIsNone(result["destination_id"])
        self.assertEqual(result["evidence"]["destination_status"], "not_applicable")
        self.assertTrue(all(event["destination_id"] is None for event in result["trace"]))

    def test_standalone_checks_are_labeled_without_inventing_agent_events(self) -> None:
        for case_id in (
            "weather-da-lat-success-v1",
            "weather-nha-trang-anomalous-v1",
            "restriction-da-lat-unknown-v1",
            "restriction-nha-trang-unknown-v1",
        ):
            with self.subTest(case_id=case_id):
                result = self.runner.run(case_id)
                self.assertEqual(result["status"], "pass")
                self.assertEqual(
                    result["execution_kind"],
                    "mock_only" if case_id.startswith("weather-") else "tool_only",
                )
                self.assertEqual(result["evidence"]["status"], "not_applicable")
                self.assertEqual(result["trace"], [])

    def test_export_omits_free_text_metadata_and_raw_input(self) -> None:
        original = self.runner.TraceRecorder.record
        marker = "synthetic-private-content-do-not-export"

        async def add_private_metadata(recorder, **kwargs):
            kwargs["metadata"] = {
                **kwargs.get("metadata", {}),
                "rule": marker,
                "source": marker,
                "checkpoint_ref": marker,
            }
            return await original(recorder, **kwargs)

        with patch.object(self.runner.TraceRecorder, "record", add_private_metadata):
            result = self.runner.run("uc01-da-lat-nature-v1")
        serialized = json.dumps(result)
        self.assertNotIn(marker, serialized)
        self.assertNotIn("user_id", serialized)
        self.assertNotIn("payload", serialized)
        self.assertNotIn("hard_constraints", serialized)

    def test_gold_is_only_read_after_execution_and_fail_sets_cli_exit_code(self) -> None:
        with patch.object(self.runner, "execute", wraps=self.runner.execute) as execute:
            original_gold = self.runner.get_gold_record

            def gold(case_id):
                self.assertEqual(execute.call_count, 1)
                record = original_gold(case_id)
                return {**record, "assertions": {"http_status": -1}}

            with patch.object(self.runner, "get_gold_record", side_effect=gold):
                with patch.object(
                    sys, "argv", ["run_eval.py", "--case-id", "weather-da-lat-success-v1"]
                ):
                    with patch("sys.stdout", new_callable=io.StringIO) as stdout:
                        exit_code = self.runner.main()
        self.assertEqual(exit_code, 1)
        self.assertEqual(json.loads(stdout.getvalue())["status"], "fail")

    def test_all_public_fixture_records_are_explicitly_synthetic(self) -> None:
        fixture_document = json.loads(
            (REPOSITORY_ROOT / "evals" / "legacy" / "fixtures" / "cases.json").read_text(
                encoding="utf-8"
            )
        )
        destination_document = json.loads(
            (REPOSITORY_ROOT / "evals" / "legacy" / "fixtures" / "destinations.json").read_text(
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
