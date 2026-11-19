# Kiểm tra intake nhận dữ liệu có cấu trúc từ wizard cùng hoặc không cùng free text.
import unittest
from datetime import date
from typing import Any
from unittest.mock import patch
from uuid import uuid4

from pydantic import ValidationError

from src.agentic.workflows.intake.graph import IntakeAgent
from src.agentic.workflows.intake.nodes.validate_profile import (
    profile_from_client,
    profile_from_structured,
)
from src.modules.trip_profile.trip_profile_request_dto import (
    CreateTripProfileRequest,
    UpdateTripProfileRequest,
)
from src.modules.trip_profile.trip_profile_service import TripProfileService
from src.shared.trip_profile_dto import (
    BudgetVnd,
    Travelers,
    TripProfile,
    TripProfileInput,
)
from tests.test_intake_agent import FakeTripProfileGenerator, complete_extraction

SERVICE = "src.modules.trip_profile.trip_profile_service"


class RecordingSession:
    def __init__(self) -> None:
        self.added: list[Any] = []

    def add(self, row: Any) -> None:
        self.added.append(row)

    async def rollback(self) -> None: ...

    async def commit(self) -> None: ...

    async def flush(self) -> None: ...

    async def execute(self, *args: Any, **kwargs: Any) -> Any:
        raise AssertionError("no database read expected")


def wizard_input() -> TripProfileInput:
    return TripProfileInput(
        start_date=date(2026, 12, 20),
        end_date=date(2026, 12, 22),
        travelers=Travelers(adults=2),
        pace="relaxed",
        transport="motorbike",
    )


class StructuredInputTests(unittest.IsolatedAsyncioTestCase):
    def test_calendar_hints_and_structured_dates_must_agree(self) -> None:
        CreateTripProfileRequest(
            profile_input=wizard_input(), start_date=date(2026, 12, 20), end_date=date(2026, 12, 22)
        )
        with self.assertRaises(ValidationError):
            CreateTripProfileRequest(
                profile_input=wizard_input(),
                start_date=date(2026, 12, 21),
                end_date=date(2026, 12, 23),
            )

    async def test_structured_only_create_preserves_legacy_calendar_hints(self) -> None:
        session = RecordingSession()
        service = TripProfileService(session)  # type: ignore[arg-type]
        with patch.object(service, "_direct_profile_events", return_value=[]):
            response = await service.create(
                CreateTripProfileRequest(
                    destination_id="da-lat",
                    profile_input=TripProfileInput(travelers=Travelers(adults=2)),
                    start_date=date(2026, 12, 20),
                    end_date=date(2026, 12, 22),
                ),
                "synthetic-user",
            )
        self.assertEqual(response.profile.start_date, date(2026, 12, 20))
        self.assertEqual(response.profile.end_date, date(2026, 12, 22))
        self.assertNotIn("dates", response.profile.missing_info)

    def test_create_request_requires_text_or_profile_input(self) -> None:
        with self.assertRaises(ValidationError):
            CreateTripProfileRequest(destination_id="da-lat")
        CreateTripProfileRequest(destination_id="da-lat", profile_input=TripProfileInput())
        CreateTripProfileRequest(destination_id="da-lat", request_text="Đi Đà Lạt")

    def test_structured_only_builds_profile_without_model(self) -> None:
        profile, questions = profile_from_structured(
            wizard_input(), selected_destination_id="da-lat", language="vi"
        )

        self.assertEqual(profile.route, "ask_user")
        self.assertEqual(profile.missing_info, ["budget"])
        self.assertEqual(questions, ("Tổng ngân sách dự kiến là bao nhiêu VND?",))
        self.assertEqual(profile.transport, "motorbike")
        self.assertEqual(profile.pace, "relaxed")

    async def test_structured_fields_win_over_text_extraction(self) -> None:
        agent = IntakeAgent(
            FakeTripProfileGenerator([complete_extraction(interests=["food"], pace="packed")])
        )

        result = await agent.collect(
            "Trip details",
            selected_destination_id="da-lat",
            structured_input=TripProfileInput(
                start_date=date(2026, 12, 20),
                end_date=date(2026, 12, 22),
                travelers=Travelers(adults=2),
                interests=["cafe"],
            ),
        )

        assert result.profile is not None
        self.assertEqual(result.profile.start_date, date(2026, 12, 20))
        self.assertEqual(result.profile.budget_vnd.total, 5_000_000)
        self.assertEqual(result.profile.interests, ["cafe", "food"])
        self.assertEqual(result.profile.pace, "packed")
        self.assertEqual(result.profile.route, "plan")

    async def test_previous_transport_survives_clarification_answer(self) -> None:
        first = IntakeAgent(FakeTripProfileGenerator([complete_extraction()]))
        previous = (
            await first.collect(
                "Trip details",
                selected_destination_id="da-lat",
                structured_input=TripProfileInput(transport="walking"),
            )
        ).profile
        assert previous is not None and previous.transport == "walking"
        answer = IntakeAgent(FakeTripProfileGenerator([complete_extraction()]))

        result = await answer.collect(
            "5 triệu", selected_destination_id="da-lat", previous_profile=previous
        )

        assert result.profile is not None
        self.assertEqual(result.profile.transport, "walking")

    async def test_extracted_mobility_notes_survive_structured_travelers(self) -> None:
        extraction = complete_extraction(travelers={"adults": 1, "mobility_notes": "Đi xe lăn"})
        agent = IntakeAgent(FakeTripProfileGenerator([extraction]))

        result = await agent.collect(
            "Ghi chú: đi xe lăn",
            selected_destination_id="da-lat",
            structured_input=TripProfileInput(travelers=Travelers(adults=2, children=[6])),
        )

        assert result.profile is not None and result.profile.travelers is not None
        self.assertEqual(result.profile.travelers.adults, 2)
        self.assertEqual(result.profile.travelers.children, [6])
        self.assertEqual(result.profile.travelers.mobility_notes, "Đi xe lăn")

    def test_client_profile_route_is_recomputed(self) -> None:
        sent = TripProfile(
            destination_id="da-lat",
            requested_destination=None,
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 22),
            travelers=Travelers(adults=2),
            budget_vnd=BudgetVnd(total=None),
            transport="car",
            missing_info=["budget"],
            route="ask_user",
        )

        profile, questions = profile_from_client(
            sent.model_copy(update={"missing_info": ["x"], "route": "ask_user"})
        )

        self.assertEqual(profile.route, "ask_user")
        self.assertEqual(profile.missing_info, ["budget"])
        self.assertEqual(profile.transport, "car")
        self.assertEqual(len(questions), 1)

    async def test_create_without_text_skips_model(self) -> None:
        session = RecordingSession()
        body = CreateTripProfileRequest(
            destination_id="da-lat", language="vi", profile_input=wizard_input()
        )
        with (
            patch(f"{SERVICE}.create_intake_agent", side_effect=AssertionError("model used")),
            patch(f"{SERVICE}.create_agent_runtime", side_effect=AssertionError("model used")),
            patch.object(TripProfileService, "_flush_events", autospec=True),
        ):
            response = await TripProfileService(session).create(body, "user-a")  # type: ignore[arg-type]

        self.assertEqual(response.status, "clarifying")
        self.assertEqual(response.profile.transport, "motorbike")
        self.assertEqual(len(session.added), 1)

    async def test_patch_profile_mode_uses_server_route(self) -> None:
        class Row:
            version = 1
            destination_id = "da-lat"
            title = None
            state_json = {"profile": {"route": "ask_user", "missing_info": ["budget"]}}

        class ExecResult:
            def scalar_one_or_none(self) -> int:
                return 2

        class UpdateSession(RecordingSession):
            async def execute(self, *args: Any, **kwargs: Any) -> Any:
                return ExecResult()

        sent = TripProfile(
            destination_id="da-lat",
            requested_destination=None,
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 22),
            travelers=Travelers(adults=2),
            budget_vnd=BudgetVnd(total=None),
            missing_info=["budget"],
            route="ask_user",
        )
        body = UpdateTripProfileRequest(
            destination_id="da-lat",
            expected_version=1,
            profile=sent.model_copy(update={"missing_info": ["x"]}),
        )
        previous = TripProfile(
            destination_id="da-lat", missing_info=["budget"], route="ask_user"
        ).model_dump(mode="json")
        Row.state_json = {"profile": previous}
        service = TripProfileService(UpdateSession())  # type: ignore[arg-type]
        with (
            patch.object(TripProfileService, "_get_owned_trip", return_value=Row()),
            patch.object(TripProfileService, "_flush_events", autospec=True),
        ):
            response = await service.update(uuid4(), body, "user-a")

        self.assertEqual(response.profile.missing_info, ["budget"])
        self.assertEqual(response.profile.route, "ask_user")


if __name__ == "__main__":
    unittest.main()
