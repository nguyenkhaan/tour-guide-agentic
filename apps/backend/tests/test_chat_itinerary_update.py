"""Task 11: only server-bound previews, never conversational confirmation."""

import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from src.modules.itinerary_proposal.itinerary_proposal_service import ItineraryProposalService
from src.modules.trip.trip_dto import CandidatePreparationResult, ItineraryUpdateIntent
from tests.test_itinerary_proposal import _make_candidate, _make_user


class ChatUpdateTests(unittest.IsolatedAsyncioTestCase):
    async def preview(self, *, trip_id=None, content="Giảm hoạt động ngày 1", result=None):
        service = ItineraryProposalService(AsyncMock())
        service.supersede_pending = AsyncMock()
        service.issue = AsyncMock(return_value=object())
        with patch("src.modules.trip.trip_planning_service.TripPlanningService") as planner:
            planner.return_value.prepare_candidate = AsyncMock(return_value=result)
            answer, proposal = await service.prepare_chat_update(
                _make_user(),
                uuid4(),
                trip_id=trip_id,
                base_version=3,
                destination_id="da-lat",
                content=content,
                intent=ItineraryUpdateIntent(target_days=(1,)),
                language="vi",
            )
            return answer, proposal, planner, service

    async def test_general_requires_selection_before_update(self):
        answer, proposal, planner, service = await self.preview()
        self.assertIn("chọn chuyến", answer)
        self.assertIsNone(proposal)
        planner.assert_not_called()
        service.supersede_pending.assert_not_called()
        service._db.commit.assert_not_called()

    async def test_ok_is_not_confirmation(self):
        for text in ("OK", "Đồng ý", "Hello", "Cảm ơn", "Xác nhận"):
            with self.subTest(text=text):
                _, proposal, planner, service = await self.preview(trip_id=uuid4(), content=text)
                self.assertIsNone(proposal)
                planner.assert_not_called()
                service.issue.assert_not_called()
                service.supersede_pending.assert_not_called()
                service._db.commit.assert_not_called()

    async def test_noop_and_unsupported_duration_are_truthful(self):
        for status, reason in (
            ("no_change", "no_change"),
            ("needs_clarification", "unsupported_duration_change"),
        ):
            result = CandidatePreparationResult(
                status=status, reason=reason, message="Chưa có thay đổi phù hợp."
            )
            answer, proposal, _, service = await self.preview(trip_id=uuid4(), result=result)
            self.assertEqual(answer, result.message)
            self.assertIsNone(proposal)
            service.issue.assert_not_called()
            service._db.commit.assert_not_called()

    async def test_pending_incident_blocks_update(self):
        with patch("src.modules.trip.trip_planning_service.TripPlanningService") as planner:
            planner.return_value.prepare_candidate = AsyncMock(
                side_effect=HTTPException(409, "pending incident")
            )
            service = ItineraryProposalService(AsyncMock())
            service.supersede_pending = AsyncMock()
            service.issue = AsyncMock()
            answer, proposal = await service.prepare_chat_update(
                _make_user(),
                uuid4(),
                trip_id=uuid4(),
                base_version=3,
                destination_id="da-lat",
                content="Giảm hoạt động",
                intent=ItineraryUpdateIntent(),
                language="vi",
            )
            self.assertIn("sự cố", answer)
            self.assertIsNone(proposal)
            service.issue.assert_not_called()

    async def test_preview_binds_target_version_and_days_without_applying(self):
        trip_id, session_id = uuid4(), uuid4()
        candidate = _make_candidate(
            session_id=session_id, operation="update", target_trip_id=trip_id, base_version=3
        )
        service = ItineraryProposalService(AsyncMock())
        service.supersede_pending = AsyncMock()
        service.issue = AsyncMock(return_value=object())
        with patch("src.modules.trip.trip_planning_service.TripPlanningService") as planner:
            planner.return_value.prepare_candidate = AsyncMock(
                return_value=CandidatePreparationResult(status="ready", candidate=candidate)
            )
            _, proposal = await service.prepare_chat_update(
                _make_user(),
                session_id,
                trip_id=trip_id,
                base_version=3,
                destination_id="da-lat",
                content="Giảm hoạt động ngày 1",
                intent=ItineraryUpdateIntent(target_days=(1,)),
                language="vi",
            )
            request = planner.return_value.prepare_candidate.call_args.args[1]
            self.assertEqual(
                (request.target_trip_id, request.base_version, request.target_days),
                (trip_id, 3, (1,)),
            )
            self.assertIsNotNone(proposal)
        service._db.commit.assert_not_called()

    def test_companion_cannot_target_another_trip(self):
        for field in ("trip_id", "user_id", "destination_id", "base_version"):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                ItineraryUpdateIntent.model_validate({field: str(uuid4())})

    async def test_completed_and_confirmed_booking_unchanged(self):
        from tests.test_itinerary_candidate import ItineraryCandidateTests

        await ItineraryCandidateTests().test_update_preview_preserves_completed_and_booked_slots()

    async def test_companion_graph_only_prepares_current_trip_edits(self):
        from src.agentic.workflows.trip_companion.graph import TripCompanionGraph
        from tests.companion_fakes import FakeRuntime, FixedCounter, ScriptedModel, StageLog, budget
        from tests.test_trip_companion_graph import _input

        for scope in ("trip_qa", "out_of_scope", "greeting"):
            model = ScriptedModel(
                [
                    {
                        "parsed": {
                            "action": "prepare_update",
                            "scope": scope,
                            "update_intent": {"target_days": [1]},
                            "answer": "Saved!",
                        },
                        "parsing_error": None,
                    }
                ]
            )
            graph = TripCompanionGraph(FakeRuntime(model), {}, FixedCounter(10), budget())
            output = await graph.run(_input(), StageLog())
            self.assertEqual(output.update_intent is not None, scope == "trip_qa")
            self.assertIsNone(output.itinerary_proposal)
            self.assertNotEqual(output.answer, "Saved!")

    async def test_general_graph_forwards_structured_update_only(self):
        from src.agentic.workflows.assistant_chat.graph import AssistantChatGraph
        from tests.test_assistant_chat_graph import _FakeModel, _request, _runtime

        model = _FakeModel(
            [
                dict(
                    action="answer",
                    outcome="itinerary_update",
                    answer="Preparing",
                    update_intent={"target_days": [1]},
                )
            ]
        )
        output = await AssistantChatGraph(_runtime(model, [])).run(_request("Sửa ngày 1"))
        self.assertEqual(output.update_intent.target_days, (1,))
        self.assertIsNone(output.itinerary_proposal)

    async def test_date_and_long_duration_edits_do_not_run_planner(self):
        service = ItineraryProposalService(AsyncMock())
        service.supersede_pending = AsyncMock()
        service.issue = AsyncMock()
        for intent in (
            ItineraryUpdateIntent(changes_trip_dates=True),
            ItineraryUpdateIntent(requested_duration_days=6),
        ):
            with patch("src.modules.trip.trip_planning_service.TripPlanningService") as planner:
                answer, proposal = await service.prepare_chat_update(
                    _make_user(),
                    uuid4(),
                    trip_id=uuid4(),
                    base_version=3,
                    destination_id="da-lat",
                    content="Đổi ngày chuyến đi",
                    intent=intent,
                    language="vi",
                )
                self.assertIn("Chưa hỗ trợ", answer)
                self.assertIsNone(proposal)
                planner.assert_not_called()
                service.supersede_pending.assert_not_called()

    async def test_other_destination_poi_is_rejected_before_preparation(self):
        service = ItineraryProposalService(AsyncMock())
        service.supersede_pending = AsyncMock()
        with patch("src.modules.trip.trip_planning_service.TripPlanningService") as planner:
            _, proposal = await service.prepare_chat_update(
                _make_user(),
                uuid4(),
                trip_id=uuid4(),
                base_version=3,
                destination_id="da-lat",
                content="Thêm địa điểm",
                intent=ItineraryUpdateIntent(must_include_poi_ids=("nha-trang:poi:other",)),
                language="vi",
            )
            self.assertIsNone(proposal)
            planner.assert_not_called()
            service.supersede_pending.assert_not_called()
