import unittest
from datetime import date
from typing import get_args

from src.agentic.workflows.intake.contract import ExtractedTravelers, TripProfileExtraction
from src.agentic.workflows.intake.nodes.validate_profile import build_trip_profile
from src.agentic.workflows.plan_chat.contract import PlanDraft, PlanField
from src.agentic.workflows.plan_chat.questions import invalid_reason, next_field, render_question
from src.shared.trip_profile_dto import BudgetVnd, LodgingPreference

DESTINATION = {"destination_id": "da-lat", "requested_destination": "Đà Lạt"}
DATES = {"start_date": date(2099, 12, 20), "end_date": date(2099, 12, 21)}
TRAVELERS = {"travelers": ExtractedTravelers(adults=2)}
BUDGET = {"budget_vnd": BudgetVnd(total=5_000_000)}
LODGING = {"lodging": LodgingPreference(mode="auto")}


def field_for(draft: PlanDraft) -> PlanField | None:
    profile, questions = build_trip_profile(
        TripProfileExtraction.model_validate(
            draft.model_dump(exclude={"notes", "preferences_asked"})
        )
    )
    return next_field(draft, profile, questions)


class PlanChatQuestionTests(unittest.TestCase):
    def test_order_destination_first(self) -> None:
        self.assertEqual(field_for(PlanDraft()), "destination")
        self.assertEqual(field_for(PlanDraft(**TRAVELERS)), "destination")

    def test_order_after_destination_is_dates_travelers_budget(self) -> None:
        self.assertEqual(field_for(PlanDraft(**DESTINATION)), "dates")
        self.assertEqual(field_for(PlanDraft(**DESTINATION, **DATES)), "travelers")
        self.assertEqual(field_for(PlanDraft(**DESTINATION, **DATES, **TRAVELERS)), "budget")

    def test_child_height_comes_after_travelers_before_budget(self) -> None:
        draft = PlanDraft(
            **DESTINATION,
            **DATES,
            travelers=ExtractedTravelers(adults=2, children=[6], child_heights_cm=[None]),
        )
        self.assertEqual(field_for(draft), "child_height_cm")

    def test_lodging_only_when_overnight(self) -> None:
        same_day = {"start_date": date(2099, 12, 20), "end_date": date(2099, 12, 20)}
        draft = PlanDraft(**DESTINATION, **same_day, **TRAVELERS, **BUDGET, preferences_asked=True)
        self.assertIsNone(field_for(draft))
        overnight = PlanDraft(**DESTINATION, **DATES, **TRAVELERS, **BUDGET)
        self.assertEqual(field_for(overnight), "lodging")

    def test_preferences_asked_once(self) -> None:
        complete = {**DESTINATION, **DATES, **TRAVELERS, **BUDGET, **LODGING}
        self.assertEqual(field_for(PlanDraft(**complete)), "preferences")
        self.assertIsNone(field_for(PlanDraft(**complete, preferences_asked=True)))
        self.assertIsNone(field_for(PlanDraft(**complete, pace="relaxed")))

    def test_profile_defaults_skip_fields(self) -> None:
        draft = PlanDraft(**DESTINATION, **TRAVELERS, **BUDGET)
        self.assertEqual(field_for(draft), "dates")
        self.assertEqual(field_for(draft.model_copy(update=DATES)), "lodging")

    def test_rendered_question_is_single_question(self) -> None:
        draft = PlanDraft(**DESTINATION, **TRAVELERS)
        for field in get_args(PlanField):
            for language in ("vi", "en"):
                with self.subTest(field=field, language=language):
                    text = render_question(field, draft, language, "Đà Lạt", None)
                    self.assertEqual(text.count("?"), 1, text)
                    self.assertTrue(text.endswith("?"), text)

    def test_context_prefix_mentions_known_fields(self) -> None:
        text = render_question("dates", PlanDraft(**DESTINATION, **TRAVELERS), "vi", "Đà Lạt", None)
        self.assertIn("Đà Lạt", text)
        self.assertIn("2 người lớn", text)

    def test_duration_without_start_asks_start_only(self) -> None:
        draft = PlanDraft(**DESTINATION, stated_duration_days=3)
        text = render_question("dates", draft, "vi", "Đà Lạt", None)
        self.assertIn("3 ngày", text)
        self.assertNotIn("đến ngày nào", text)

    def test_invalid_dates_include_reason(self) -> None:
        draft = PlanDraft(**DESTINATION, start_date=date(2099, 12, 20), end_date=date(2099, 12, 25))
        reason = invalid_reason("dates", draft, "vi")
        self.assertIsNotNone(reason)
        assert reason is not None
        text = render_question("dates", draft, "vi", "Đà Lạt", reason)
        self.assertIn(reason, text)
        self.assertEqual(text.count("?"), 1)

    def test_reversed_dates_and_too_many_travelers_have_reasons(self) -> None:
        reversed_dates = PlanDraft(start_date=date(2099, 12, 21), end_date=date(2099, 12, 20))
        self.assertIsNotNone(invalid_reason("dates", reversed_dates, "en"))
        crowd = PlanDraft(travelers=ExtractedTravelers(adults=7))
        self.assertIsNotNone(invalid_reason("travelers", crowd, "vi"))
        self.assertIsNone(invalid_reason("dates", PlanDraft(), "vi"))


if __name__ == "__main__":
    unittest.main()
