# Kiểm tra intake graph bằng structured generator giả, không gọi provider thật.
import unittest
from datetime import date

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.intake.contract import (
    ModelResult,
    TripProfileExtraction,
    TripProfilePromptInput,
)
from src.agentic.workflows.intake.graph import IntakeAgent
from src.agentic.workflows.intake.nodes.validate_profile import build_trip_profile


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
    async def test_followup_keeps_calendar_dates_when_only_budget_is_answered(self) -> None:
        generator = FakeTripProfileGenerator(
            [
                complete_extraction(start_date=None, end_date=None, budget_vnd={"total": None}),
                complete_extraction(start_date=None, end_date=None),
            ]
        )
        agent = IntakeAgent(generator)
        first = await agent.collect(
            "Synthetic calendar input",
            selected_start_date=date(2026, 11, 13),
            selected_end_date=date(2026, 11, 15),
        )
        self.assertEqual(first.profile.missing_info, ["budget"])
        result = await agent.collect("Ngân sách 5 triệu", previous_profile=first.profile)
        self.assertEqual(result.profile.route, "plan")
        self.assertEqual(result.profile.start_date, date(2026, 11, 13))
        self.assertEqual(result.profile.end_date, date(2026, 11, 15))

    async def test_calendar_dates_survive_model_omission_or_incorrect_extraction(self) -> None:
        for extracted_start, extracted_end in ((None, None), (date(2026, 1, 1), date(2026, 1, 2))):
            with self.subTest(extracted_start=extracted_start):
                generator = FakeTripProfileGenerator(
                    [complete_extraction(start_date=extracted_start, end_date=extracted_end)]
                )
                result = await IntakeAgent(generator).collect(
                    "Ngày đi (DD/MM/YYYY): 13/11/2026; ngày về: 15/11/2026.",
                    selected_start_date=date(2026, 11, 13),
                    selected_end_date=date(2026, 11, 15),
                )
                self.assertEqual(result.profile.start_date, date(2026, 11, 13))
                self.assertEqual(result.profile.end_date, date(2026, 11, 15))
                self.assertEqual(result.profile.route, "plan")
                self.assertEqual(result.questions, ())

    async def test_calendar_dates_do_not_hide_explicit_duration_conflict(self) -> None:
        generator = FakeTripProfileGenerator([complete_extraction(stated_duration_days=2)])
        result = await IntakeAgent(generator).collect(
            "Tôi muốn đi 2 ngày",
            selected_start_date=date(2026, 11, 13),
            selected_end_date=date(2026, 11, 15),
        )
        self.assertEqual(result.profile.route, "ask_user")
        self.assertIn("dates", result.profile.missing_info)

    async def test_graph_routes_complete_extraction_to_plan(self) -> None:
        result = await IntakeAgent(FakeTripProfileGenerator([complete_extraction()])).collect(
            "Trip details"
        )

        self.assertEqual(result.profile.route, "plan")
        self.assertEqual(result.questions, ())

    async def test_graph_routes_missing_values_to_three_or_fewer_questions(self) -> None:
        extraction = complete_extraction(
            start_date=None, end_date=None, travelers=None, budget_vnd={"total": None}
        )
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
        invalid = ToolError("invalid_data", "model")
        generator = FakeTripProfileGenerator([invalid, invalid, complete_extraction()])
        result = await IntakeAgent(generator).collect("Trip details")

        self.assertEqual(result.profile.route, "plan")
        self.assertEqual(len(generator.inputs), 3)
        self.assertIsNotNone(generator.inputs[1].repair_instruction)

    async def test_graph_returns_schema_error_after_two_repairs(self) -> None:
        generator = FakeTripProfileGenerator([ToolError("invalid_data", "model")] * 3)

        result = await IntakeAgent(generator).collect("Trip details")

        self.assertIsNone(result.profile)
        self.assertEqual(result.error.code, "invalid_data")
        self.assertEqual(len(generator.inputs), 3)

    async def test_graph_returns_retryable_provider_failure_without_profile(self) -> None:
        result = await IntakeAgent(
            FakeTripProfileGenerator([ToolError("timeout", "model", True)])
        ).collect("Trip details")

        self.assertIsNone(result.profile)
        self.assertTrue(result.error.retryable)

    async def test_graph_returns_retryable_quota_failure_without_profile(self) -> None:
        result = await IntakeAgent(
            FakeTripProfileGenerator([ToolError("unavailable", "model", True)])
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

    async def test_selected_destination_completes_omitted_destination(self) -> None:
        extraction = complete_extraction(destination_id=None, requested_destination=None)
        result = await IntakeAgent(FakeTripProfileGenerator([extraction])).collect(
            "Three days for two people", selected_destination_id="da-lat"
        )
        self.assertEqual(result.profile.route, "plan")
        self.assertEqual(result.profile.destination_id, "da-lat")

    async def test_followup_uses_previous_verified_fields_without_guessing_new_ones(self) -> None:
        previous, _ = build_trip_profile(complete_extraction(start_date=None, end_date=None))
        answer = TripProfileExtraction(start_date=date(2026, 12, 1), end_date=date(2026, 12, 3))
        result = await IntakeAgent(FakeTripProfileGenerator([answer])).collect(
            "1 to 3 December", previous_profile=previous
        )
        self.assertEqual(result.profile.route, "plan")
        self.assertEqual(result.profile.budget_vnd.total, 5_000_000)
        self.assertEqual(result.profile.travelers.adults, 2)

    async def test_request_hints_preserve_unsupported_destination_and_language(self) -> None:
        extraction = TripProfileExtraction()
        result = await IntakeAgent(FakeTripProfileGenerator([extraction])).collect(
            "Bangkok in English",
            requested_destination="Bangkok",
            preferred_language="en",
        )
        self.assertEqual(result.profile.route, "unsupported")
        self.assertEqual(result.profile.requested_destination, "Bangkok")
        self.assertEqual(result.profile.language, "en")

    async def test_followup_naming_own_destination_keeps_trip_destination(self) -> None:
        # Regression: POI preference text made the model return requested_destination="Đà Lạt"
        # with destination_id=null, which turned the profile unsupported (PATCH 409).
        first = await IntakeAgent(FakeTripProfileGenerator([complete_extraction()])).collect(
            "Đi Đà Lạt", selected_destination_id="da-lat"
        )
        followup = complete_extraction(destination_id=None, requested_destination="Đà Lạt")
        result = await IntakeAgent(FakeTripProfileGenerator([followup])).collect(
            "Tôi muốn ghé Hồ Xuân Hương, Chợ Đà Lạt",
            selected_destination_id="da-lat",
            previous_profile=first.profile,
        )
        self.assertEqual(result.profile.route, "plan")
        self.assertEqual(result.profile.destination_id, "da-lat")

    async def test_enabled_destination_names_resolve_without_diacritics_or_case(self) -> None:
        for name in ("Đà Lạt", "da lat", "DA-LAT", "Nha Trang"):
            extraction = complete_extraction(destination_id=None, requested_destination=name)
            result = await IntakeAgent(FakeTripProfileGenerator([extraction])).collect(name)
            self.assertEqual(result.profile.route, "plan", name)
            self.assertIn(result.profile.destination_id, {"da-lat", "nha-trang"}, name)

    async def test_followup_naming_other_place_is_still_unsupported(self) -> None:
        first = await IntakeAgent(FakeTripProfileGenerator([complete_extraction()])).collect(
            "Đi Đà Lạt", selected_destination_id="da-lat"
        )
        followup = complete_extraction(destination_id=None, requested_destination="Hội An")
        result = await IntakeAgent(FakeTripProfileGenerator([followup])).collect(
            "Đổi sang Hội An", selected_destination_id="da-lat", previous_profile=first.profile
        )
        self.assertEqual(result.profile.route, "unsupported")
        self.assertIsNone(result.profile.destination_id)

    async def test_clarification_questions_include_suggested_options_and_allow_custom_input(
        self,
    ) -> None:
        extraction = complete_extraction(
            start_date=None,
            end_date=None,
            travelers=None,
            budget_vnd={"total": None},
        )
        result = await IntakeAgent(FakeTripProfileGenerator([extraction])).collect("Đi Đà Lạt")
        self.assertEqual(result.profile.route, "ask_user")
        self.assertTrue(result.questions)

        from src.agentic.workflows.intake.nodes.validate_profile import build_trip_profile

        _, structured_questions = build_trip_profile(extraction)
        self.assertGreaterEqual(len(structured_questions), 3)
        for question in structured_questions:
            self.assertTrue(hasattr(question, "suggested_options"))
            self.assertTrue(hasattr(question, "allow_custom_input"))
            self.assertTrue(question.allow_custom_input)
            self.assertGreaterEqual(
                len(question.suggested_options),
                2,
                f"Expected >= 2 suggested_options for field={question.field}",
            )

        child_height_extraction = complete_extraction(
            travelers={"adults": 2, "children": [6], "child_heights_cm": [None]}
        )
        _, child_questions = build_trip_profile(child_height_extraction)
        height_q = next(q for q in child_questions if q.field == "child_height_cm")
        self.assertGreaterEqual(len(height_q.suggested_options), 2)
        self.assertTrue(height_q.allow_custom_input)

    def test_http_create_and_patch_trip_expose_suggested_options_on_clarification_questions(
        self,
    ) -> None:
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from uuid import uuid4

        from fastapi.testclient import TestClient

        from src.app import app
        from src.modules.trip_profile.trip_profile_dependency import get_trip_profile_service
        from src.modules.trip_profile.trip_profile_response_dto import TripProfileResponse
        from src.shared.trip_profile_dto import ClarificationQuestion
        from tests.auth_helpers import bearer_headers, use_synthetic_auth

        use_synthetic_auth(self)
        client = TestClient(app, raise_server_exceptions=False)
        trip_id = uuid4()
        ask_profile, _ = build_trip_profile(complete_extraction(budget_vnd={"total": None}))
        expected_q = ClarificationQuestion(
            question_id="q-budget",
            field="budget",
            prompt="Ngân sách dự kiến cho chuyến đi là bao nhiêu?",
            answer_type="integer",
            suggested_options=["3.000.000 VNĐ", "5.000.000 VNĐ", "8.000.000 VNĐ"],
            allow_custom_input=True,
        )
        mock_response = TripProfileResponse(
            trip_id=trip_id,
            run_id=uuid4(),
            destination_id="da-lat",
            status="clarifying",
            version=1,
            profile=ask_profile,
            clarification_questions=[expected_q],
        )
        fake_service = SimpleNamespace(
            create=AsyncMock(return_value=mock_response),
            update=AsyncMock(return_value=mock_response.model_copy(update={"version": 2})),
        )
        app.dependency_overrides[get_trip_profile_service] = lambda: fake_service
        self.addCleanup(app.dependency_overrides.pop, get_trip_profile_service, None)

        post_resp = client.post(
            "/api/trips",
            headers=bearer_headers("user-a"),
            json={"destination_id": "da-lat", "request_text": "Đi Đà Lạt 3 ngày"},
        )
        self.assertEqual(post_resp.status_code, 201)
        post_q = post_resp.json()["clarification_questions"][0]
        self.assertEqual(
            post_q["suggested_options"], ["3.000.000 VNĐ", "5.000.000 VNĐ", "8.000.000 VNĐ"]
        )
        self.assertTrue(post_q["allow_custom_input"])

        patch_resp = client.patch(
            f"/api/trips/{trip_id}/profile",
            headers=bearer_headers("user-a"),
            json={
                "destination_id": "da-lat",
                "expected_version": 1,
                "request_text": "Chưa rõ",
            },
        )
        self.assertEqual(patch_resp.status_code, 200)
        patch_q = patch_resp.json()["clarification_questions"][0]
        self.assertEqual(
            patch_q["suggested_options"], ["3.000.000 VNĐ", "5.000.000 VNĐ", "8.000.000 VNĐ"]
        )
        self.assertTrue(patch_q["allow_custom_input"])


if __name__ == "__main__":
    unittest.main()


## Kết quả: chứng minh intake định tuyến, sửa schema và che PII bằng generator giả provider-neutral.


class IntakeInterruptTests(unittest.IsolatedAsyncioTestCase):
    async def test_ask_user_pauses_and_resume_completes_profile(self) -> None:
        from langgraph.checkpoint.memory import InMemorySaver

        generator = FakeTripProfileGenerator(
            [
                complete_extraction(budget_vnd={"total": None}),
                complete_extraction(budget_vnd={"total": 5_000_000}),
            ]
        )
        agent = IntakeAgent(generator, checkpointer=InMemorySaver())
        first = await agent.collect("Đi Đà Lạt 3 ngày", thread_id="t1")
        self.assertEqual(first.profile.route, "ask_user")
        self.assertEqual(len(generator.inputs), 1)
        final = await agent.resume("t1", "Ngân sách 5 triệu")
        self.assertEqual(final.profile.route, "plan")
        self.assertIn("Ngân sách 5 triệu", generator.inputs[1].redacted_user_message)
        self.assertIn("Đi Đà Lạt 3 ngày", generator.inputs[1].redacted_user_message)

    async def test_without_checkpointer_ask_user_returns_immediately(self) -> None:
        generator = FakeTripProfileGenerator([complete_extraction(budget_vnd={"total": None})])
        result = await IntakeAgent(generator).collect("Đi Đà Lạt")
        self.assertEqual(result.profile.route, "ask_user")
        self.assertEqual(len(generator.inputs), 1)
