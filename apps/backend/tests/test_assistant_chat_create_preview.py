"""Task 9: preparation never commits trips or confirms on conversational OK."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from src.modules.assistant_chat.assistant_chat_service import AssistantChatService


class CreatePreviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_intake_question_does_not_prepare_or_issue(self):
        db = AsyncMock()
        service = AssistantChatService(db)
        outcome = SimpleNamespace(state=None, spec=None, question="Ngày nào?", kind="answer")
        with patch(
            "src.modules.assistant_chat.assistant_chat_service.run_plan_intake",
            AsyncMock(return_value=outcome),
        ):
            result, state = await service._prepare_create_preview(
                db,
                SimpleNamespace(),
                SimpleNamespace(session_id=uuid4(), user=None),
                "2 ngày",
                "vi",
                [],
                None,
            )
        self.assertEqual(result.answer, "Ngày nào?")
        self.assertIsNone(result.itinerary_proposal)
        db.commit.assert_not_called()

    async def test_conversational_approval_does_not_prepare(self):
        service = AssistantChatService(AsyncMock())
        intake = SimpleNamespace(state=None, spec=None, question=None, kind="approve")
        with (
            patch(
                "src.modules.assistant_chat.assistant_chat_service.run_plan_intake",
                AsyncMock(return_value=intake),
            ),
            patch(
                "src.modules.assistant_chat.assistant_chat_service.TripPlanningService"
            ) as planner,
        ):
            output, _ = await service._prepare_create_preview(
                AsyncMock(), None, SimpleNamespace(user=None), "OK", "vi", [], None
            )
        planner.assert_not_called()
        self.assertIsNone(output.itinerary_proposal)

    async def test_ready_candidate_is_issued_without_confirming(self):
        from src.modules.itinerary_proposal.itinerary_proposal_dto import ItineraryProposalResponse
        from src.modules.trip.trip_dto import CandidatePreparationResult
        from tests.test_itinerary_proposal import _make_candidate, _make_user

        candidate = _make_candidate(session_id=uuid4())
        self.assertEqual(candidate.operation, "create")
        user = _make_user()
        record = SimpleNamespace(session_id=candidate.session_id, user=user)
        intake = SimpleNamespace(state=None, spec=object(), question=None, kind="plan")
        db = AsyncMock()
        prefix = "src.modules.assistant_chat.assistant_chat_service."
        with (
            patch(prefix + "run_plan_intake", AsyncMock(return_value=intake)),
            patch(prefix + "proposal_profile", return_value=candidate.profile),
            patch(prefix + "TripPlanningService") as planner,
            patch(prefix + "ItineraryProposalService") as proposals,
        ):
            planner.return_value.prepare_candidate = AsyncMock(
                return_value=CandidatePreparationResult(status="ready", candidate=candidate)
            )
            # Construct a real public view from the candidate, never expose dependency storage.
            from datetime import UTC, datetime, timedelta

            public = ItineraryProposalResponse(
                proposal_id=uuid4(),
                session_id=candidate.session_id,
                operation="create",
                destination_id=candidate.destination_id,
                revision=1,
                digest="a" * 64,
                status="awaiting_confirmation",
                profile=candidate.profile,
                itinerary=candidate.itinerary,
                diff=candidate.diff,
                validation=candidate.validation,
                review=candidate.review,
                created_at=datetime.now(UTC),
                expires_at=datetime.now(UTC) + timedelta(minutes=30),
            )
            proposals.return_value.supersede_pending = AsyncMock()
            proposals.return_value.issue = AsyncMock(return_value=public)
            result, _ = await AssistantChatService(db)._prepare_create_preview(
                db, None, record, "Tạo chuyến", "vi", [], None
            )
            self.assertEqual(result.itinerary_proposal, public)
            proposals.return_value.confirm.assert_not_called()
            planner.return_value.prepare_candidate.assert_awaited_once()
        db.commit.assert_not_called()

    async def test_non_ready_candidate_never_issues_proposal(self):
        from src.modules.trip.trip_dto import CandidatePreparationResult
        from tests.test_itinerary_proposal import _make_candidate, _make_user

        candidate = _make_candidate(session_id=uuid4())
        intake = SimpleNamespace(state=None, spec=object(), question=None, kind="plan")
        prefix = "src.modules.assistant_chat.assistant_chat_service."
        with (
            patch(prefix + "run_plan_intake", AsyncMock(return_value=intake)),
            patch(prefix + "proposal_profile", return_value=candidate.profile),
            patch(prefix + "TripPlanningService") as planner,
            patch(prefix + "ItineraryProposalService") as proposals,
        ):
            planner.return_value.prepare_candidate = AsyncMock(
                return_value=CandidatePreparationResult(
                    status="needs_clarification",
                    reason="sensitive_input_requires_consent",
                    message="Cần xác nhận lưu ý.",
                )
            )
            proposals.return_value.supersede_pending = AsyncMock()
            output, _ = await AssistantChatService(AsyncMock())._prepare_create_preview(
                AsyncMock(),
                None,
                SimpleNamespace(session_id=candidate.session_id, user=_make_user()),
                "Tạo chuyến",
                "vi",
                [],
                None,
            )
            proposals.return_value.issue.assert_not_called()
            self.assertIsNone(output.itinerary_proposal)
            self.assertEqual(output.answer, "Cần xác nhận lưu ý.")

    async def test_draft_change_invalidates_previous_preview_before_more_questions(self):
        from tests.test_itinerary_proposal import _make_user

        db = AsyncMock()
        record = SimpleNamespace(session_id=uuid4(), user=_make_user())
        intake = SimpleNamespace(kind="answer", state=None, spec=None, question="Ngân sách mới?")
        prefix = "src.modules.assistant_chat.assistant_chat_service."
        with (
            patch(prefix + "run_plan_intake", AsyncMock(return_value=intake)),
            patch(prefix + "ItineraryProposalService") as proposals,
            patch(prefix + "TripPlanningService") as planner,
        ):
            proposals.return_value.supersede_pending = AsyncMock()
            output, _ = await AssistantChatService(db)._prepare_create_preview(
                db, None, record, "Đổi ngày", "vi", [], None
            )
            proposals.return_value.supersede_pending.assert_awaited_once_with(
                record.user, record.session_id
            )
            planner.assert_not_called()
            self.assertIsNone(output.itinerary_proposal)

    async def test_planning_route_carries_pending_question_without_write_tools(self):
        import json

        from src.agentic.workflows.assistant_chat.graph import AssistantChatGraph
        from tests.test_assistant_chat_graph import _FakeModel, _request, _runtime

        model = _FakeModel([dict(action="answer", outcome="planning", answer="Preparing preview")])
        output = await AssistantChatGraph(_runtime(model, [])).run(
            _request("2 triệu"), pending_plan_question="Ngân sách bao nhiêu?"
        )
        self.assertEqual(output.outcome, "planning")
        self.assertIsNone(output.itinerary_proposal)
        payload = json.loads(model.calls[0][-1].content)
        self.assertEqual(payload["pending_plan_question"], "Ngân sách bao nhiêu?")

    async def test_cancel_intake_invalidates_preview_and_clears_draft(self):
        from tests.test_itinerary_proposal import _make_user

        prefix = "src.modules.assistant_chat.assistant_chat_service."
        record = SimpleNamespace(user=_make_user(), session_id=uuid4())
        with (
            patch(
                prefix + "run_plan_intake",
                AsyncMock(return_value=SimpleNamespace(kind="cancel", question=None, state=None)),
            ),
            patch(prefix + "ItineraryProposalService") as proposals,
        ):
            proposals.return_value.supersede_pending = AsyncMock()
            output, state = await AssistantChatService(AsyncMock())._prepare_create_preview(
                AsyncMock(), None, record, "Thôi không lập nữa", "vi", [], None
            )
            self.assertIsNone(state)
            self.assertIsNone(output.itinerary_proposal)
            proposals.return_value.supersede_pending.assert_awaited_once()
