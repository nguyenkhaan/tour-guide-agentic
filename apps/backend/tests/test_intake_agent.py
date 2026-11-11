import json
import os
import unittest
from datetime import date
from unittest.mock import patch

import httpx

from src.tools.contracts import ToolError
from src.tools.gemini_client import GeminiClient, ModelResult, TripProfilePromptInput
from src.tools.http_client import ProviderHttpClient
from src.workflows.langgraph.intake import IntakeAgent
from src.workflows.langgraph.intake_state import TripProfileExtraction


def extraction_payload() -> str:
    return TripProfileExtraction(
        destination_id="da-lat",
        requested_destination="Da Lat",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 3),
        travelers={"adults": 2},
        budget_vnd={"total": 5_000_000, "includes": ["food"]},
        interests=["food"],
    ).model_dump_json()


def gemini_payload(content: str) -> dict:
    return {
        "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": content}]}}],
        "usageMetadata": {"promptTokenCount": 20, "candidatesTokenCount": 5},
    }


class GeminiIntakeTests(unittest.IsolatedAsyncioTestCase):
    async def test_trip_profile_request_sends_extraction_schema_and_redacted_text(self) -> None:
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200, json=gemini_payload(extraction_payload()))

        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-test-only"}):
            result = await GeminiClient(ProviderHttpClient(httpx.MockTransport(handler))).generate_trip_profile(
                TripProfilePromptInput(redacted_user_message="Go to Da Lat with [REDACTED]")
            )

        payload = json.loads(requests[0].content)
        self.assertEqual(
            payload["generationConfig"]["responseJsonSchema"],
            TripProfileExtraction.model_json_schema(),
        )
        self.assertIn("only information explicitly stated", payload["systemInstruction"]["parts"][0]["text"])
        self.assertEqual(result.output.destination_id, "da-lat")

    async def test_quota_exhaustion_is_retryable(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(429, json={})

        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-test-only"}):
            with self.assertRaises(ToolError) as raised:
                await GeminiClient(ProviderHttpClient(httpx.MockTransport(handler))).generate_trip_profile(
                    TripProfilePromptInput(redacted_user_message="Go to Da Lat")
                )

        self.assertEqual(calls, 2)
        self.assertEqual(raised.exception.code, "unavailable")
        self.assertTrue(raised.exception.retryable)


class FakeTripProfileGenerator:
    def __init__(self, responses: list[TripProfileExtraction | ToolError]) -> None:
        self._responses = list(responses)
        self.inputs: list[TripProfilePromptInput] = []

    async def generate_trip_profile(self, prompt_input: TripProfilePromptInput):
        self.inputs.append(prompt_input)
        response = self._responses.pop(0)
        if isinstance(response, ToolError):
            raise response
        return ModelResult(response, None, None, None, "unavailable")


def complete_extraction(**overrides: object) -> TripProfileExtraction:
    values = {
        "destination_id": "da-lat",
        "requested_destination": "Da Lat",
        "start_date": date(2026, 12, 1),
        "end_date": date(2026, 12, 3),
        "travelers": {"adults": 2},
        "budget_vnd": {"total": 5_000_000},
    }
    return TripProfileExtraction.model_validate(values | overrides)


class IntakeAgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_graph_routes_complete_extraction_to_plan(self) -> None:
        result = await IntakeAgent(FakeTripProfileGenerator([complete_extraction()])).collect("Trip details")

        self.assertEqual(result.profile.route, "plan")
        self.assertEqual(result.questions, ())

    async def test_graph_routes_missing_values_to_three_or_fewer_questions(self) -> None:
        extraction = complete_extraction(start_date=None, end_date=None, travelers=None, budget_vnd={"total": None})
        result = await IntakeAgent(FakeTripProfileGenerator([extraction])).collect("Trip details")

        self.assertEqual(result.profile.route, "ask_user")
        self.assertIsNone(result.profile.start_date)
        self.assertLessEqual(len(result.questions), 3)
        self.assertEqual(set(result.profile.missing_info), {"dates", "travelers", "budget"})

    async def test_graph_never_plans_conflicting_or_unsupported_extraction(self) -> None:
        conflict = complete_extraction(stated_duration_days=2)
        unsupported = complete_extraction(destination_id="bangkok", requested_destination="Bangkok")
        agent = IntakeAgent(FakeTripProfileGenerator([conflict, unsupported]))

        conflict_result = await agent.collect("Trip details")
        unsupported_result = await agent.collect("Trip details")

        self.assertEqual(conflict_result.profile.route, "ask_user")
        self.assertIn("dates", conflict_result.profile.missing_info)
        self.assertEqual(unsupported_result.profile.route, "unsupported")
        self.assertIsNone(unsupported_result.profile.destination_id)

    async def test_graph_asks_for_destination_when_an_unknown_id_has_no_stated_name(self) -> None:
        extraction = complete_extraction(destination_id="bangkok", requested_destination=None)

        result = await IntakeAgent(FakeTripProfileGenerator([extraction])).collect("Trip details")

        self.assertEqual(result.profile.route, "ask_user")
        self.assertIsNone(result.profile.destination_id)
        self.assertIn("destination", result.profile.missing_info)

    async def test_graph_repairs_invalid_schema_at_most_twice(self) -> None:
        invalid = ToolError("invalid_data", "gemini")
        generator = FakeTripProfileGenerator([invalid, invalid, complete_extraction()])
        result = await IntakeAgent(generator).collect("Trip details")

        self.assertEqual(result.profile.route, "plan")
        self.assertEqual(len(generator.inputs), 3)
        self.assertIsNotNone(generator.inputs[1].repair_instruction)

    async def test_graph_returns_schema_error_after_two_repairs(self) -> None:
        generator = FakeTripProfileGenerator([ToolError("invalid_data", "gemini")] * 3)

        result = await IntakeAgent(generator).collect("Trip details")

        self.assertIsNone(result.profile)
        self.assertEqual(result.error.code, "invalid_data")
        self.assertEqual(len(generator.inputs), 3)

    async def test_graph_returns_retryable_provider_failure_without_profile(self) -> None:
        result = await IntakeAgent(FakeTripProfileGenerator([ToolError("timeout", "gemini", True)])).collect(
            "Trip details"
        )

        self.assertIsNone(result.profile)
        self.assertTrue(result.error.retryable)

    async def test_graph_returns_retryable_quota_failure_without_profile(self) -> None:
        result = await IntakeAgent(
            FakeTripProfileGenerator([ToolError("unavailable", "gemini", True)])
        ).collect("Trip details")

        self.assertIsNone(result.profile)
        self.assertTrue(result.error.retryable)

    async def test_graph_redacts_pii_before_model_input(self) -> None:
        generator = FakeTripProfileGenerator([complete_extraction()])
        await IntakeAgent(generator).collect(
            "a@example.com 0901234567 CCCD 012345678901 11.123456, 108.123456"
        )

        redacted_message = generator.inputs[0].redacted_user_message
        self.assertEqual(redacted_message.count("[REDACTED]"), 4)
        for value in ("a@example.com", "0901234567", "012345678901", "11.123456, 108.123456"):
            self.assertNotIn(value, redacted_message)


if __name__ == "__main__":
    unittest.main()
