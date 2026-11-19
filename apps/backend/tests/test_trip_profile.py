import unittest
from datetime import date

from pydantic import ValidationError

from src.agentic.workflows.intake.contract import TripProfileExtraction
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile


class TripProfileTests(unittest.TestCase):
    def test_plan_profile_contains_only_public_contract_fields(self) -> None:
        profile = TripProfile(
            destination_id="da-lat",
            requested_destination="Da Lat",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 3),
            travelers=Travelers(adults=2),
            budget_vnd=BudgetVnd(total=5_000_000, includes=["food", "transport"]),
            interests=["food"],
            pace="moderate",
            language="vi",
            hard_constraints=["vegetarian food"],
            missing_info=[],
            route="plan",
        )

        self.assertEqual(profile.destination_id, "da-lat")
        self.assertEqual(profile.travelers.adults, 2)
        self.assertEqual(profile.budget_vnd.total, 5_000_000)
        self.assertNotIn("stated_duration_days", TripProfile.model_json_schema()["properties"])

    def test_incomplete_profile_keeps_default_language_and_budget_total_null(self) -> None:
        incomplete = TripProfile(
            destination_id=None,
            requested_destination=None,
            start_date=None,
            end_date=None,
            travelers=None,
            budget_vnd=BudgetVnd(total=None),
            interests=[],
            pace=None,
            hard_constraints=[],
            missing_info=["destination", "dates", "travelers", "budget"],
            route="ask_user",
        )

        self.assertEqual(incomplete.language, "vi")
        self.assertIsNone(incomplete.budget_vnd.total)

    def test_schema_rejects_invalid_budget_and_unknown_fields(self) -> None:
        base = {
            "destination_id": "nha-trang",
            "requested_destination": "Nha Trang",
            "start_date": date(2026, 12, 1),
            "end_date": date(2026, 12, 3),
            "travelers": {"adults": 2, "children": [], "mobility_notes": None},
            "budget_vnd": {"total": 5_000_000, "includes": []},
            "interests": [],
            "pace": None,
            "language": None,
            "hard_constraints": [],
            "missing_info": [],
            "route": "plan",
        }

        for update in (
            {"budget_vnd": {"total": -1, "includes": []}},
            {"unexpected": "value"},
        ):
            with self.subTest(update=update), self.assertRaises(ValidationError):
                TripProfile(**(base | update))

    def test_public_profile_rejects_trip_or_group_sizes_outside_the_contract(self) -> None:
        with self.assertRaises(ValidationError):
            Travelers(adults=7)

        with self.assertRaises(ValidationError):
            TripProfile(
                destination_id="da-lat",
                requested_destination="Da Lat",
                start_date=date(2026, 12, 1),
                end_date=date(2026, 12, 6),
                travelers=Travelers(adults=2),
                budget_vnd=BudgetVnd(total=5_000_000),
                language="en",
                missing_info=[],
                route="plan",
            )

    def test_extraction_state_keeps_explicit_duration_out_of_public_contract(self) -> None:
        extraction = TripProfileExtraction(
            stated_duration_days=3,
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 4),
        )

        self.assertEqual(extraction.stated_duration_days, 3)
        self.assertNotIn("stated_duration_days", TripProfile.model_json_schema()["properties"])

    def test_extraction_state_rejects_invalid_child_ages(self) -> None:
        with self.assertRaises(ValidationError):
            TripProfileExtraction.model_validate({"travelers": {"children": [-1]}})


if __name__ == "__main__":
    unittest.main()
