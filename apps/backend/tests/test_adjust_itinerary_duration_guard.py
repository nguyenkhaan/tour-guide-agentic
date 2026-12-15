import unittest
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.adjust_itinerary.contract import AdjustItineraryToolInput
from src.agentic.tools.adjust_itinerary.tool import (
    DURATION_CHANGE_ISSUE,
    NO_ITINERARY_CHANGES,
    AdjustItineraryTool,
    feedback_requests_duration_change,
)
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import ItineraryResponse

START = date(2026, 12, 20)


def _draft(
    context: AuthenticatedRunContext,
    *,
    version: int,
    day_count: int = 2,
    poi_name_overrides: dict[int, str] | None = None,
) -> ItineraryResponse:
    overrides = poi_name_overrides or {}
    trip_id = context.trip_id or uuid4()
    days = tuple(
        {
            "day_number": day_number,
            "date": START + timedelta(days=day_number - 1),
            "slots": (
                {
                    "slot_id": f"day-{day_number}-slot-1",
                    "poi_id": "nha-trang:poi:002",
                    "poi_name": overrides.get(day_number, f"Reviewed public fixture {day_number}"),
                    "destination_id": context.destination_id,
                    "start_time": "08:30:00",
                    "end_time": "10:00:00",
                    "slot_role": "activity",
                },
            ),
        }
        for day_number in range(1, day_count + 1)
    )
    return ItineraryResponse.model_validate(
        {
            "trip_id": trip_id,
            "run_id": context.run_id,
            "destination_id": context.destination_id,
            "version": version,
            "status": "draft",
            "validation_status": "valid",
            "planner_rounds": 1,
            "weather_status": {},
            "itinerary": {
                "trip_id": str(trip_id),
                "destination_id": context.destination_id,
                "days": days,
            },
            "validation": {
                "is_valid": True,
                "status": "valid",
                "violations": (),
                "summary": {
                    "total_cost_vnd": 0,
                    "has_incomplete_budget": True,
                    "total_activity_minutes": {},
                    "total_walking_distance_m": {},
                    "unverified_walking_legs": 0,
                },
            },
            "review_round": 1,
            "review_complete": True,
            "requires_user_attention": False,
        }
    )


class AdjustItineraryDurationGuardTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.destinations = DestinationRegistry()
        self.trip_id = uuid4()
        self.context = AuthenticatedRunContext(
            user_id="owner",
            trip_id=self.trip_id,
            destination_id="nha-trang",
            actor="chatbot",
        )
        self.runner = AsyncMock(return_value=_draft(self.context, version=5))
        self.version_resolver = AsyncMock(return_value=4)

    def _tool(self) -> AdjustItineraryTool:
        return AdjustItineraryTool(
            self.destinations,
            session=AsyncMock(spec=AsyncSession),
            runner=self.runner,
            version_resolver=self.version_resolver,
        )

    async def test_duration_change_requests_are_refused_without_mutation(self) -> None:
        cases = (
            "Shorten that draft to one day.",
            "Please reduce the trip to 1 day.",
            "Extend the trip by two days.",
            "Add another day.",
            "Remove the last day.",
            "Make it one day.",
            "Turn it into a one-day trip.",
            "Change the number of days.",
            "I want 1 day instead of 2 days.",
            "Rút ngắn chuyến đi còn 1 ngày.",
            "rút gọn chuyến đi vừa tạo xuống còn 1 ngày",
            "Kéo dài thêm 2 ngày.",
            "Giảm số ngày còn 1 ngày.",
            "Bỏ bớt một ngày.",
            "Thay đổi số ngày.",
            "xóa ngày 2",
            "bỏ ngày cuối",
            "thêm 1 ngày",
            "bớt 1 ngày",
        )
        for feedback in cases:
            with self.subTest(feedback=feedback):
                self.runner.reset_mock()
                self.version_resolver.reset_mock()
                tool = self._tool()
                with patch.object(
                    tool,
                    "_owned_trip",
                    AsyncMock(return_value=("nha-trang", 4, frozenset())),
                ):
                    result = await tool.execute(
                        self.context,
                        AdjustItineraryToolInput(target_days=(1,), feedback=(feedback,)),
                    )

                self.assertEqual(result.status, "needs_clarification")
                self.assertEqual(result.issues, (DURATION_CHANGE_ISSUE,))
                self.assertEqual((result.destination_id, result.version), ("nha-trang", 4))
                self.assertEqual(result.trip_id, str(self.trip_id))
                self.runner.assert_not_awaited()
                self.version_resolver.assert_not_awaited()

    def test_negated_duration_constraints_and_scoped_day_two_requests_are_not_changes(
        self,
    ) -> None:
        cases = (
            "Bỏ Làng nghề Trường Sơn khỏi Ngày 2 và thay bằng một điểm khác, không đổi số ngày.",
            "Chỉ chỉnh Ngày 2 sang một điểm khác, không đổi số ngày.",
            "Đổi hoạt động ngày 2, giữ nguyên số ngày.",
            "Replace the day 2 stop without changing the trip duration.",
            "Keep the same number of days and only adjust day 2.",
            "Please do not change the number of days, just replace the day 2 stop.",
        )
        for feedback in cases:
            with self.subTest(feedback=feedback):
                self.assertFalse(feedback_requests_duration_change((feedback,)))

    async def test_scoped_day_two_feedback_is_not_mistaken_for_a_duration_change(self) -> None:
        cases = (
            "Adjust only day 2 to use a different verified stop.",
            "Bỏ Làng nghề Trường Sơn khỏi Ngày 2 và thay bằng một điểm khác, không đổi số ngày.",
        )
        for feedback in cases:
            with self.subTest(feedback=feedback):
                self.runner.reset_mock()
                self.version_resolver.reset_mock()
                self.assertFalse(feedback_requests_duration_change((feedback,)))

                result = await self._tool().execute(
                    self.context,
                    AdjustItineraryToolInput(
                        target_days=(2,),
                        feedback=(feedback,),
                        expected_version=4,
                    ),
                )

                self.runner.assert_awaited_once()
                context, request = self.runner.await_args.args
                self.assertEqual(context.trip_id, self.trip_id)
                self.assertEqual(request.target_days, (2,))
                self.assertEqual(request.expected_version, 4)
                self.assertIn(feedback, request.instruction or "")
                self.assertEqual((result.status, result.version), ("draft_adjusted", 5))
                self.assertEqual(result.destination_id, "nha-trang")

    async def test_unchanged_replan_returns_a_no_change_warning(self) -> None:
        active = _draft(self.context, version=4)
        unchanged = _draft(self.context, version=5)
        changed = _draft(
            self.context,
            version=5,
            poi_name_overrides={2: "Different verified fixture 2"},
        )
        for replanned, expected_warnings in (
            (unchanged, (NO_ITINERARY_CHANGES,)),
            (changed, ()),
        ):
            with self.subTest(expected_warnings=expected_warnings):
                tool, service = self._tool_with_active(active)
                adjust = AsyncMock(return_value=replanned)
                with (
                    patch(
                        "src.modules.trip.trip_service.TripService",
                        return_value=service,
                    ),
                    patch.object(tool, "_adjust", adjust),
                ):
                    result = await tool.execute(
                        self.context,
                        AdjustItineraryToolInput(
                            target_days=(2,),
                            feedback=("Adjust only day 2.",),
                        ),
                    )

                adjust.assert_awaited_once()
                service.get_trip.assert_awaited_once()
                self.assertEqual((result.status, result.version), ("draft_adjusted", 5))
                self.assertEqual(result.warnings, expected_warnings)

    async def test_unchanged_replan_without_target_days_compares_the_whole_itinerary(
        self,
    ) -> None:
        active = _draft(self.context, version=4)
        tool, service = self._tool_with_active(active)
        adjust = AsyncMock(return_value=_draft(self.context, version=5))
        with (
            patch("src.modules.trip.trip_service.TripService", return_value=service),
            patch.object(tool, "_adjust", adjust),
        ):
            result = await tool.execute(
                self.context,
                AdjustItineraryToolInput(feedback=("Adjust the itinerary.",)),
            )

        self.assertEqual(result.status, "draft_adjusted")
        self.assertEqual(result.warnings, (NO_ITINERARY_CHANGES,))

    def _tool_with_active(self, active: ItineraryResponse) -> tuple[AdjustItineraryTool, AsyncMock]:
        service = AsyncMock()
        service.get_trip.return_value = SimpleNamespace(
            version=active.version,
            destination_id=active.destination_id,
            state_json={
                "schema_version": "1.0",
                "itinerary_confirmation": "draft",
                "itinerary": {
                    "itinerary": active.itinerary.model_dump(mode="json"),
                    "validation": active.validation.model_dump(mode="json"),
                    "planner_rounds": active.planner_rounds,
                    "weather_status": {},
                },
            },
        )
        tool = AdjustItineraryTool(
            self.destinations,
            session=AsyncMock(spec=AsyncSession),
            version_resolver=self.version_resolver,
        )
        return tool, service
