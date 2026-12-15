"""Synthetic intake/conversation checks: suggestions are never implicit consent."""

import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import HTTPException

from src.agentic.workflows.trip_assistant.contract import TripAssistantOutput
from src.middlewares.auth_middleware import AuthenticatedUser
from src.modules.conversation.conversation_dto import TripAssistantMessageRequest
from src.modules.conversation.conversation_service import ConversationService, redact_sensitive_text
from src.modules.memory_proposal.memory_proposal_service import (
    MemoryProposalService,
    prepare_memory_input,
)
from src.modules.trip_profile.trip_profile_request_dto import CreateTripProfileRequest
from src.modules.trip_profile.trip_profile_service import TripProfileService
from src.shared.memory_dto import MemoryProposalResultResponse
from tests.test_trip_assistant import _async_return, _TripAssistantDb
from tests.test_trip_profile_structured_input import RecordingSession, wizard_input

HEALTH = "Tôi bị dị ứng với đậu phộng"
PACE = "Tôi thích lịch trình nhẹ nhàng"


def user():
    return AuthenticatedUser(
        "synthetic-memory-flow", "user", "synthetic-session", datetime.now(UTC) + timedelta(hours=1)
    )


class PrepareMemoryInputTests(unittest.TestCase):
    def test_ordinary_question_remains_verbatim(self):
        for text in (
            "Ngày mai ở Đà Lạt có mưa không?",
            "Bể bơi nào ở Đà Lạt có view đẹp?",
            "We like food and beaches, and need to finish by 8 p.m. each day.",
        ):
            with self.subTest(text=text):
                prepared = prepare_memory_input(text, "da-lat")
                self.assertEqual(prepared.safe_text, text)
                self.assertFalse(prepared.only_preferences)
                self.assertEqual(prepared.candidates, ())

    def test_travel_preparation_without_destination_is_not_private(self):
        for text in (
            "Tôi chưa chọn thành phố, giúp tôi chuẩn bị hành lý đi du lịch",
            "Tôi muốn chuẩn bị hành lý đi du lịch",
            "Mình cần chuẩn bị gì cho chuyến đi?",
        ):
            with self.subTest(text=text):
                prepared = prepare_memory_input(text, redact=redact_sensitive_text)
                self.assertEqual(prepared.safe_text, text)
                self.assertFalse(prepared.redacted)

    def test_mixed_question_and_health_keeps_only_public_question(self):
        prepared = prepare_memory_input(f"{HEALTH}. Gợi ý điểm tham quan ở Đà Lạt?", "da-lat")
        self.assertEqual(prepared.safe_text, "Gợi ý điểm tham quan ở Đà Lạt")
        self.assertEqual(prepared.candidates, (HEALTH,))
        self.assertTrue(prepared.redacted)
        self.assertFalse(prepared.only_preferences)
        unclassified = prepare_memory_input("Tôi mắc vảy nến. Gợi ý quán ăn ở Đà Lạt?", "da-lat")
        self.assertEqual(unclassified.safe_text, "Gợi ý quán ăn ở Đà Lạt")
        self.assertTrue(unclassified.needs_clarification)

    def test_pure_preferences_are_local_but_full_trip_request_reaches_intake(self):
        prepared = prepare_memory_input(PACE)
        self.assertTrue(prepared.only_preferences)
        self.assertEqual(prepared.pace_hint, "relaxed")
        text = "Tôi muốn lịch trình nhẹ nhàng ở Đà Lạt ngày 20/12 cho 2 người"
        prepared = prepare_memory_input(text)
        self.assertFalse(prepared.only_preferences)
        self.assertEqual(prepared.safe_text, text)
        english = (
            "We like food and beaches, want a moderate pace, and need to finish by 8 p.m. each day."
        )
        prepared = prepare_memory_input(english)
        self.assertEqual(prepared.safe_text, english)
        self.assertFalse(prepared.redacted)

    def test_unsupported_destination_is_removed_from_intake_but_keeps_the_other_request(self):
        instruction = "I prefer slow pace in Hue"
        task = "Gợi ý điểm tham quan ở Đà Lạt"
        prepared = prepare_memory_input(f"{instruction}. {task}", "da-lat")
        self.assertEqual(prepared.safe_text, task)
        self.assertFalse(prepared.only_preferences)
        self.assertTrue(prepared.needs_clarification)
        self.assertEqual(prepared.candidates, ())
        self.assertIsNone(prepared.pace_hint)

        ordinary_question = "What can I do when visiting Hue?"
        prepared = prepare_memory_input(ordinary_question, "da-lat")
        self.assertEqual(prepared.safe_text, ordinary_question)
        self.assertFalse(prepared.needs_clarification)

    def test_unrecognized_health_requires_clarification_without_provider_input(self):
        for disclosure in ("Tôi có bệnh tim", "Tôi mắc vảy nến", "Tôi vảy nến"):
            with self.subTest(disclosure=disclosure):
                prepared = prepare_memory_input(disclosure)
                self.assertTrue(prepared.needs_clarification)
                self.assertEqual(prepared.safe_text, "")
                self.assertEqual(prepared.candidates, ())

    def test_first_person_trip_logistics_reach_the_planner(self):
        # Party size, children's ages, budget and duration are planning input, not private disclosures.
        for text in (
            "Gia đình tôi gồm 4 người",
            "Mình tầm 5 triệu thôi",
            "Tôi có 2 con nhỏ",
            "Con tôi 5 tuổi",
            "Tôi định đi 3 ngày 2 đêm",
            "Tôi có ngân sách 6 triệu",
            "We are a family of 4",
        ):
            with self.subTest(text=text):
                prepared = prepare_memory_input(text, "da-lat")
                self.assertEqual(prepared.safe_text, text)
                self.assertFalse(prepared.needs_clarification)
                self.assertFalse(prepared.redacted)

    def test_logistics_wording_does_not_hide_health_or_unknown_disclosures(self):
        for text in (
            "Con tôi 5 tuổi bị hen suyễn",
            "Tôi có 2 con bị dị ứng",
            "Tôi là người theo đạo Phật",
        ):
            with self.subTest(text=text):
                prepared = prepare_memory_input(text, "da-lat")
                self.assertEqual(prepared.safe_text, "")
                self.assertTrue(prepared.redacted)

    def test_private_reason_does_not_become_a_normal_pace_proposal(self):
        prepared = prepare_memory_input("Tôi thích đi chậm vì bị vảy nến")
        self.assertEqual(prepared.safe_text, "")
        self.assertIsNone(prepared.pace_hint)
        self.assertTrue(prepared.redacted)

    def test_private_identifiers_are_redacted_and_never_become_proposals(self):
        text = "Email synthetic@example.invalid. Vị trí 11.9404, 108.4583"
        prepared = prepare_memory_input(text, redact=redact_sensitive_text)
        self.assertNotIn("synthetic@example.invalid", prepared.safe_text)
        self.assertNotIn("11.9404", prepared.safe_text)
        self.assertEqual(prepared.candidates, ())

    def test_structured_mobility_is_removed_from_durable_profile(self):
        profile = wizard_input()
        profile = profile.model_copy(
            update={
                "travelers": profile.travelers.model_copy(
                    update={"mobility_notes": "Tôi cần lối đi không có bậc thang"}
                )
            }
        )
        body, prepared = TripProfileService._prepare_input(
            CreateTripProfileRequest(destination_id="da-lat", profile_input=profile), "da-lat"
        )
        self.assertIsNone(body.profile_input.travelers.mobility_notes)
        self.assertEqual(len(prepared.candidates), 1)
        self.assertNotIn("bậc thang", body.model_dump_json())


class MemoryFlowServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_proposal_failure_is_explicit_and_does_not_write_memory(self):
        service = MemoryProposalService.__new__(MemoryProposalService)
        service.propose = AsyncMock(side_effect=HTTPException(503, "Full"))
        result = await service.suggest_for_input(user(), prepare_memory_input(HEALTH))
        self.assertEqual(result.status, "unavailable")
        self.assertEqual(result.proposals, ())

    async def test_create_attaches_suggestion_after_commit_without_calling_model(self):
        db = RecordingSession()
        db.commit = AsyncMock()
        proposals = AsyncMock()
        proposals.suggest_for_input.return_value = MemoryProposalResultResponse(
            status="needs_clarification", message="Xác nhận lưu ý"
        )
        service = TripProfileService(db, user=user(), memory_proposals=proposals)
        with (
            patch.object(service, "_direct_profile_events", return_value=[]),
            patch.object(
                service, "_intake", side_effect=AssertionError("no model for pure preferences")
            ),
        ):
            result = await service.create(
                CreateTripProfileRequest(
                    destination_id="da-lat", request_text=HEALTH, profile_input=wizard_input()
                ),
                user().user_id,
            )
        db.commit.assert_awaited_once()
        self.assertEqual(result.memory_suggestion.status, "needs_clarification")
        self.assertEqual(proposals.suggest_for_input.call_args.kwargs["trip_id"], result.trip_id)
        self.assertNotIn(HEALTH, str(db.added[0].state_json))

    async def test_intake_reports_unsupported_destination_without_applying_the_pace(self):
        db = RecordingSession()
        suggestions = MemoryProposalService.__new__(MemoryProposalService)
        suggestions.propose = AsyncMock()
        service = TripProfileService(db, user=user(), memory_proposals=suggestions)
        statement = "I prefer slow pace when visiting Hue"
        with (
            patch.object(service, "_direct_profile_events", return_value=[]),
            patch.object(
                service, "_intake", side_effect=AssertionError("no scoped preference in intake")
            ),
        ):
            result = await service.create(
                CreateTripProfileRequest(
                    destination_id="da-lat",
                    request_text=statement,
                    profile_input=wizard_input().model_copy(update={"pace": None}),
                ),
                user().user_id,
            )
        suggestions.propose.assert_not_awaited()
        self.assertIsNone(result.profile.pace)
        self.assertEqual(result.memory_suggestion.status, "needs_clarification")
        self.assertEqual(result.memory_suggestion.proposals, ())
        self.assertIn("Điểm đến trong sở thích chưa được hỗ trợ", result.memory_suggestion.message)
        self.assertNotIn(statement, str(db.added[0].state_json))

    async def test_trip_chat_pure_health_skips_model_and_stores_only_placeholder(self):
        db = _TripAssistantDb()
        proposals = AsyncMock()
        proposals.suggest_for_input.return_value = MemoryProposalResultResponse(
            status="needs_clarification", message="Chọn cách sử dụng"
        )
        service = ConversationService(db, user=user(), memory_proposals=proposals)
        trip_id, session_id = uuid4(), uuid4()
        service._get_owned_trip = _async_return(
            SimpleNamespace(trip_id=trip_id, destination_id="da-lat")
        )
        service._get_owned_trip_session = _async_return(
            SimpleNamespace(status="active", updated_at=datetime.now(UTC))
        )
        service._get_trip_alerts = _async_return(())
        assistant = AsyncMock()
        result = await service.send_trip_message(
            trip_id,
            session_id,
            TripAssistantMessageRequest(content=HEALTH),
            user().user_id,
            assistant,
        )
        assistant.run.assert_not_awaited()
        self.assertEqual(result.status, "completed")
        self.assertIsNotNone(result.memory_suggestion)
        self.assertNotIn(HEALTH, str([row.content for row in db.added]))
        self.assertNotIn("proposal_id", str([row.metadata_json for row in db.added]))

    async def test_mixed_chat_redacts_before_model_and_never_proposes_model_inferences(self):
        db = _TripAssistantDb()
        proposals = AsyncMock()
        proposals.suggest_for_input.return_value = MemoryProposalResultResponse(
            status="needs_clarification", message="Chọn cách sử dụng"
        )
        service = ConversationService(db, user=user(), memory_proposals=proposals)
        trip_id = uuid4()
        service._get_owned_trip = _async_return(
            SimpleNamespace(trip_id=trip_id, destination_id="da-lat")
        )
        service._get_owned_trip_session = _async_return(
            SimpleNamespace(status="active", updated_at=datetime.now(UTC))
        )
        service._get_trip_alerts = _async_return(())
        assistant = AsyncMock()
        assistant.run.return_value = TripAssistantOutput(
            run_id=uuid4(), answer=PACE, status="completed"
        )
        await service.send_trip_message(
            trip_id,
            uuid4(),
            TripAssistantMessageRequest(content=f"{HEALTH}. Xem lịch trình giúp tôi?"),
            user().user_id,
            assistant,
        )
        self.assertNotIn(HEALTH, assistant.run.call_args.args[0])
        self.assertIn("Xem lịch trình", assistant.run.call_args.args[0])
        proposals.suggest_for_input.assert_awaited_once()
        prepared = proposals.suggest_for_input.call_args.args[1]
        self.assertEqual(prepared.candidates, (HEALTH,))
        self.assertNotIn(PACE, prepared.candidates)

    async def test_authenticated_subject_cannot_be_replaced_by_service_caller(self):
        service = TripProfileService(RecordingSession(), user=user())
        with self.assertRaises(HTTPException) as raised:
            await service.create(
                CreateTripProfileRequest(destination_id="da-lat", profile_input=wizard_input()),
                "other-user",
            )
        self.assertEqual(raised.exception.status_code, 404)
