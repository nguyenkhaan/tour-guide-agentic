import asyncio
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Literal
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.plan_chat.contract import PlanDraft, PlanIntakeState
from src.agentic.workflows.planning.contract import PlanningResult
from src.agentic.workflows.planning_review.graph import PlanningDraft, PlanningReviewResult
from src.agentic.workflows.review.graph import ReviewWorkflowResult
from src.db import get_db
from src.middlewares.auth_middleware import AuthenticatedUser, auth_middleware
from src.modules.narration.chat_plan_job_manager import CHAT_PLAN_JOBS
from src.modules.narration.narration_dto import (
    ChatPlanJobDTO,
    NarrationRequest,
    NarrationResponse,
    NarrationRunResponse,
    PlanBoardCardDTO,
    PlanProposalDTO,
    PlanProposalSpecDTO,
)
from src.modules.narration.narration_router import router
from src.modules.narration.narration_service import NARRATION_RUNS, NarrationService
from src.modules.trip.trip_planning_service import TripPlanningService, _build_itinerary_response
from src.modules.trip.trip_service import TripService
from src.shared.itinerary_dto import CreateItineraryRequest, ItineraryResponse, ValidationStatus
from src.shared.review_dto import REVIEWER_NAMES, ReviewReportResponse
from src.shared.trip_profile_dto import TripProfile
from src.shared.trip_state_dto import TripState
from tests.test_itinerary_api import _profile, _result

NarrationEntrypoint = Literal["/api/narration", "/api/narration/runs"]


def _planning(trip_id: UUID, status: ValidationStatus) -> PlanningResult:
    result = _result(trip_id)
    return result.model_copy(
        update={
            "validation": result.validation.model_copy(
                update={"status": status, "is_valid": status != "invalid"}
            )
        }
    )


def _review(planning: PlanningResult, *rounds: ReviewWorkflowResult) -> PlanningReviewResult:
    return PlanningReviewResult(
        draft=PlanningDraft(itinerary=planning.itinerary),
        validation=planning.validation,
        review_results=rounds,
        review_rounds_completed=len(rounds),
        requires_user_attention=False,
        unresolved_high_findings=False,
    )


class TripDraftReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_invalid_chat_draft_is_not_saved_but_form_fallback_is(self) -> None:
        database = AsyncMock(spec=AsyncSession)
        trips = Mock(spec=TripService)
        trips.update_trip_state = AsyncMock(return_value=SimpleNamespace(version=2))
        service = TripPlanningService(database, trips)
        profile = TripProfile.model_validate(_profile())
        trip_id = uuid4()
        planning = _planning(trip_id, "invalid")
        planner = SimpleNamespace(plan=AsyncMock(return_value=planning))
        workflow = SimpleNamespace(run=AsyncMock(return_value=SimpleNamespace(planning=planning)))
        review = SimpleNamespace(coordinate=AsyncMock(return_value=_review(planning)))
        module = "src.modules.trip.trip_planning_service"
        with (
            patch.object(service, "_read_user_preferences", return_value=None),
            patch.object(service, "_persist_trace") as persist_trace,
            patch(f"{module}.create_agent_runtime"),
            patch(f"{module}.create_planner_agent", return_value=planner),
            patch(f"{module}.create_trip_workflow", return_value=workflow),
            patch(f"{module}.create_planning_review_agent", return_value=review),
        ):
            with self.assertRaises(HTTPException) as failure:
                await service.create_draft_plan_for_chat(
                    "user-a",
                    profile,
                    title="Synthetic draft",
                    feedback=[],
                    must_exclude_poi_ids=(),
                    on_review=AsyncMock(),
                )
            self.assertEqual(failure.exception.status_code, 422)
            self.assertEqual(failure.exception.detail, "Generated itinerary failed validation")
            database.add.assert_not_called()
            database.flush.assert_not_awaited()
            trips.update_trip_state.assert_not_awaited()
            persist_trace.assert_awaited_once()
            events, owner = persist_trace.await_args.args
            self.assertEqual(owner, "user-a")
            self.assertEqual(
                [(event.node, event.payload.status, event.payload.decision) for event in events],
                [
                    ("persist_itinerary", "error", "invalid_not_persisted"),
                    ("planning_review", "error", "skipped_invalid"),
                ],
            )
            self.assertTrue(all(event.destination_id == "da-lat" for event in events))

            form = await service._create_itinerary(
                "user-a",
                trip_id,
                CreateItineraryRequest(expected_version=1),
                "da-lat",
                TripState(profile=profile),
                1,
            )
        self.assertEqual(form.validation_status, "invalid")
        self.assertFalse(form.review_complete)
        trips.update_trip_state.assert_awaited_once()
        write = trips.update_trip_state.await_args.kwargs
        self.assertEqual(write["status"], "draft")
        self.assertEqual(write["state_json"]["itinerary_confirmation"], "draft")
        self.assertEqual(write["state_json"]["review_reports"], [])

    def test_complete_review_requires_all_reports_from_the_latest_round(self) -> None:
        planning = _planning(uuid4(), "valid")
        reports = tuple(
            ReviewReportResponse(reviewer=reviewer, verdict="approve")
            for reviewer in REVIEWER_NAMES
        )
        complete = ReviewWorkflowResult(review_round=1, reports=reports)
        partial = ReviewWorkflowResult(
            review_round=2, reports=reports[:-1], missing_reviewers=REVIEWER_NAMES[-1:]
        )
        skipped = _review(planning)
        empty_stub = skipped.model_copy(
            update={"review_results": (complete.model_copy(update={"reports": ()}),)}
        )
        cases = (
            (skipped, False),
            (empty_stub, False),
            (_review(planning, complete, partial), False),
            (_review(planning, complete), True),
        )
        for review, expected in cases:
            with self.subTest(review=review.review_results):
                response = _build_itinerary_response(
                    trip_id=uuid4(),
                    run_id=uuid4(),
                    version=2,
                    plan_status="draft",
                    planning=planning,
                    profile=None,
                    review=review,
                )
                self.assertIs(response.review_complete, expected)

    def test_each_missing_reviewer_keeps_the_review_incomplete(self) -> None:
        trip_id = uuid4()
        planning = _planning(trip_id, "valid")
        complete = ReviewWorkflowResult(
            review_round=1,
            reports=tuple(
                ReviewReportResponse(reviewer=reviewer, verdict="approve")
                for reviewer in REVIEWER_NAMES
            ),
        )
        complete_review = _review(planning, complete)
        for omitted in REVIEWER_NAMES:
            with self.subTest(omitted=omitted):
                reports = tuple(report for report in complete.reports if report.reviewer != omitted)
                incomplete = complete.model_copy(update={"reports": reports})
                review = complete_review.model_copy(update={"review_results": (incomplete,)})
                response = _build_itinerary_response(
                    trip_id=trip_id,
                    run_id=uuid4(),
                    version=2,
                    plan_status="draft",
                    planning=planning,
                    profile=None,
                    review=review,
                )
                self.assertFalse(response.review_complete)
                self.assertEqual(response.review_round, 1)

    def test_declared_missing_reviewer_prevents_completion_even_with_all_reports(self) -> None:
        trip_id = uuid4()
        planning = _planning(trip_id, "valid")
        reports = tuple(
            ReviewReportResponse(reviewer=reviewer, verdict="approve")
            for reviewer in REVIEWER_NAMES
        )
        complete = ReviewWorkflowResult(review_round=1, reports=reports)
        incomplete = complete.model_copy(update={"missing_reviewers": REVIEWER_NAMES[-1:]})
        review = _review(planning, complete).model_copy(update={"review_results": (incomplete,)})
        response = _build_itinerary_response(
            trip_id=trip_id,
            run_id=uuid4(),
            version=2,
            plan_status="draft",
            planning=planning,
            profile=None,
            review=review,
        )
        self.assertFalse(response.review_complete)


class ChatPlanOutcomeTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def _itinerary(
        *,
        status: ValidationStatus = "valid",
        complete: bool = True,
        attention: bool = False,
        high: bool = False,
    ) -> ItineraryResponse:
        trip_id = uuid4()
        planning = _planning(trip_id, status)
        return ItineraryResponse(
            trip_id=trip_id,
            run_id=uuid4(),
            destination_id="da-lat",
            version=2,
            status="draft",
            validation_status=status,
            planner_rounds=planning.planner_rounds,
            weather_status={},
            itinerary=planning.itinerary,
            validation=planning.validation,
            review_complete=complete,
            requires_user_attention=attention,
            has_high_findings=high,
        )

    async def _approve(
        self,
        language: Literal["en", "vi"],
        *outcomes: ItineraryResponse | Exception,
        entrypoint: NarrationEntrypoint | None = None,
    ) -> tuple[ChatPlanJobDTO, list[int]]:
        database = AsyncMock(spec=AsyncSession)
        now = datetime.now(UTC)
        start = now.date() + timedelta(days=14)
        proposal = PlanProposalDTO(
            proposal_id=uuid4(),
            status="awaiting_approval",
            plan_count=len(outcomes),
            plans=tuple(
                PlanProposalSpecDTO(
                    plan_index=index,
                    destination_id="da-lat",
                    destination_name="Da Lat",
                    start_date=start,
                    end_date=start,
                    adults=2,
                    budget_total_vnd=5_000_000,
                    lodging_mode="none",
                )
                for index in range(1, len(outcomes) + 1)
            ),
        )
        body = NarrationRequest(
            destination_id="da-lat",
            agent_session_id=uuid4(),
            question="Approve the plans",
            language=language,
            action="approve_plan",
            proposal_id=proposal.proposal_id,
        )
        state = PlanIntakeState(
            proposal=proposal,
            draft=PlanDraft(),
            draft_expires_at=now + timedelta(minutes=15),
            proposal_expires_at=now + timedelta(minutes=15),
        )
        attempted: list[int] = []
        database.__aenter__.return_value = database

        async def draft_outcome(*args, publish_draft, **kwargs) -> ItineraryResponse:
            attempted.append(len(attempted) + 1)
            outcome = outcomes[attempted[-1] - 1]
            if isinstance(outcome, Exception):
                raise outcome
            await publish_draft(outcome)
            return outcome

        with (
            patch("src.modules.narration.narration_service.LEGACY_CHAT_PLAN_CUTOVER", False),
            patch.object(NarrationService, "_session", return_value=SimpleNamespace(trip_id=None)),
            patch.object(
                NarrationService,
                "_latest_plan_state",
                return_value=(SimpleNamespace(message_id=uuid4(), metadata_json={}), state),
            ),
            patch.object(NarrationService, "_save_messages") as save_messages,
            patch(
                "src.modules.narration.narration_service.get_sessionmaker",
                return_value=lambda: database,
            ),
            patch.object(CHAT_PLAN_JOBS, "_persist_delivery", return_value=uuid4()),
            patch.object(
                TripPlanningService, "create_draft_plan_for_chat", side_effect=draft_outcome
            ) as create_draft,
            patch.object(
                TripService,
                "get_trip",
                side_effect=lambda owner, trip_id: SimpleNamespace(
                    trip_id=trip_id, title="Draft", start_date=start, end_date=start, created_at=now
                ),
            ) as read_draft,
        ):
            if entrypoint is None:
                response = await NarrationService(database).narrate(body, "user-a")
            else:
                response = await self._approve_over_http(body, database, entrypoint)
            self.assertEqual(response.status, "completed")
            self.assertEqual(response.created_plans, ())
            assert response.plan_job is not None
            self.assertEqual(response.plan_job.status, "running")
            async with asyncio.timeout(5):
                while (
                    job := CHAT_PLAN_JOBS.get("user-a", response.plan_job.job_id)
                ).status == "running":
                    await asyncio.sleep(0)
            CHAT_PLAN_JOBS.clear()
        create_draft.assert_awaited()
        save_messages.assert_called_once()
        self.assertEqual(save_messages.call_args.args[3], response)
        self.assertEqual(
            [call.args for call in read_draft.await_args_list],
            [("user-a", card.trip_id) for card in job.created_plans],
        )
        return job, attempted

    async def _approve_over_http(
        self, body: NarrationRequest, database: AsyncMock, entrypoint: NarrationEntrypoint
    ) -> NarrationResponse:
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_db] = lambda: database
        app.dependency_overrides[auth_middleware] = lambda: AuthenticatedUser(
            user_id="user-a", role="user", jti="synthetic-session"
        )
        database.__aenter__.return_value = database

        with (
            patch.dict(NARRATION_RUNS, {}, clear=True),
            patch(
                "src.modules.narration.narration_service.get_sessionmaker",
                return_value=lambda: database,
            ),
        ):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                posted = await client.post(entrypoint, json=body.model_dump(mode="json"))
                if entrypoint == "/api/narration":
                    self.assertEqual(posted.status_code, 200)
                    return NarrationResponse.model_validate(posted.json())

                self.assertEqual(posted.status_code, 202)
                started = NarrationRunResponse.model_validate(posted.json())
                self.assertEqual(started.status, "completed")
                polled = await client.get(
                    f"/api/narration/runs/{started.run_id}",
                    params={"destination_id": body.destination_id},
                )
                self.assertEqual(polled.status_code, 200)
                run = NarrationRunResponse.model_validate(polled.json())
                self.assertEqual(run.status, "completed")
                self.assertEqual(run.created_plans, ())
                assert run.result is not None
                return run.result

    async def test_fully_reviewed_valid_and_warning_drafts_have_normal_completion(self) -> None:
        for language, status, answer in (
            ("en", "valid", "Created 1/1 draft plans."),
            ("vi", "warning", "\u0110\u00e3 t\u1ea1o 1/1 k\u1ebf ho\u1ea1ch nh\u00e1p."),
        ):
            with self.subTest(language=language):
                response, attempted = await self._approve(language, self._itinerary(status=status))
                self.assertEqual(attempted, [1])
                self.assertEqual(response.status, "completed")
                self.assertEqual(response.summary_answer or "", answer)
                (card,) = response.created_plans
                self.assertEqual((card.status, card.itinerary_confirmation), ("draft", "draft"))
                self.assertEqual(card.validation_status, status)
                self.assertIs(card.review_complete, True)
                self.assertIs(card.requires_user_attention, False)
                self.assertIsNone(card.error_message)

    async def test_incomplete_reviews_and_findings_need_attention_in_both_languages(self) -> None:
        for language in ("en", "vi"):
            for flags in ({"complete": False}, {"attention": True}, {"high": True}):
                with self.subTest(language=language, flags=flags):
                    response, _ = await self._approve(language, self._itinerary(**flags))
                    self.assertEqual(response.status, "completed")
                    (card,) = response.created_plans
                    self.assertIs(card.review_complete, flags.get("complete", True))
                    self.assertIs(card.requires_user_attention, True)
                    message = card.error_message or ""
                    self.assertIn("0/1", response.summary_answer or "")
                    if language == "en":
                        self.assertIn("1 draft needs your attention", response.summary_answer or "")
                        self.assertIn(
                            "incomplete" if not card.review_complete else "findings", message
                        )
                    else:
                        self.assertIn("1 k\u1ebf ho\u1ea1ch", response.summary_answer or "")
                        self.assertIn(
                            "ch\u01b0a ho\u00e0n t\u1ea5t"
                            if not card.review_complete
                            else "C\u1ea7n xem x\u00e9t",
                            message,
                        )

    async def test_invalid_draft_has_no_card_and_explains_validation_failure(self) -> None:
        for language, answer in (
            ("en", "Could not create 1/1 draft plans. 1 draft did not pass validation."),
            (
                "vi",
                "Không thể tạo 1/1 kế hoạch nháp. "
                "1 kế hoạch nháp không vượt qua bước kiểm tra tính hợp lệ.",
            ),
        ):
            for invalid in (HTTPException(422), self._itinerary(status="invalid")):
                with self.subTest(language=language, invalid_type=type(invalid).__name__):
                    response, attempted = await self._approve(language, invalid)
                    self.assertEqual(attempted, [1])
                    self.assertEqual(response.status, "failed")
                    self.assertEqual(response.created_plans, ())
                    self.assertEqual(response.summary_answer or "", answer)

    async def test_validation_failure_does_not_discard_or_skip_another_draft(self) -> None:
        valid = self._itinerary()
        for outcomes in ((valid, HTTPException(422)), (HTTPException(422), valid)):
            with self.subTest(first=type(outcomes[0])):
                response, attempted = await self._approve("en", *outcomes)
                self.assertEqual(attempted, [1, 2])
                self.assertEqual(response.status, "completed")
                self.assertEqual([card.trip_id for card in response.created_plans], [valid.trip_id])
                self.assertIs(response.created_plans[0].requires_user_attention, False)
                self.assertIn(
                    "Created 1/2 fully reviewed draft plans", response.summary_answer or ""
                )
                self.assertIn("Could not create 1/2 draft plans", response.summary_answer or "")

    async def test_mixed_review_outcomes_keep_both_cards(self) -> None:
        reviewed = self._itinerary()
        incomplete = self._itinerary(complete=False)
        response, attempted = await self._approve("en", reviewed, incomplete)
        self.assertEqual(attempted, [1, 2])
        self.assertEqual(response.status, "completed")
        (reviewed_card, incomplete_card) = response.created_plans
        self.assertEqual(reviewed_card.trip_id, reviewed.trip_id)
        self.assertTrue(reviewed_card.review_complete)
        self.assertFalse(reviewed_card.requires_user_attention)
        self.assertIsNone(reviewed_card.error_message)
        self.assertEqual(incomplete_card.trip_id, incomplete.trip_id)
        self.assertFalse(incomplete_card.review_complete)
        self.assertTrue(incomplete_card.requires_user_attention)
        self.assertIn("incomplete", incomplete_card.error_message or "")
        self.assertIn("Created 1/2 fully reviewed draft plans", response.summary_answer or "")
        self.assertIn("1 draft needs your attention", response.summary_answer or "")
        self.assertNotIn("Could not create", response.summary_answer or "")

    async def test_outages_do_not_stop_later_plans(self) -> None:
        valid = self._itinerary()
        for outage in (HTTPException(503), ToolError("unavailable", "model"), TimeoutError()):
            with self.subTest(outage=type(outage)):
                later = self._itinerary()
                response, attempted = await self._approve("en", valid, outage, later)
                self.assertEqual(attempted, [1, 2, 3])
                self.assertEqual(response.status, "completed")
                self.assertEqual(
                    [card.trip_id for card in response.created_plans],
                    [valid.trip_id, later.trip_id],
                )
                self.assertIn("Could not create 1/3 draft plans", response.summary_answer or "")
                self.assertNotIn("validation", response.summary_answer or "")

    async def _assert_zero_card_failure(
        self,
        language: Literal["en", "vi"],
        entrypoint: NarrationEntrypoint | None = None,
    ) -> None:
        for error in (
            HTTPException(503),
            ToolError("unavailable", "model"),
            ValueError("Synthetic planner failure"),
            TimeoutError(),
        ):
            with self.subTest(language=language, entrypoint=entrypoint, error=type(error).__name__):
                response, attempted = await self._approve(language, error, entrypoint=entrypoint)
                self.assertEqual(response.status, "failed")
                self.assertEqual(response.created_plans, ())
                if entrypoint is None:
                    self.assertEqual(attempted, [1])
                self.assertEqual(
                    response.summary_answer or "",
                    "Could not create 1/1 draft plans. Please try again later."
                    if language == "en"
                    else "Không thể tạo 1/1 kế hoạch nháp. Vui lòng thử lại sau.",
                )

    async def test_zero_card_outage_and_timeout_explain_failure_in_english(self) -> None:
        await self._assert_zero_card_failure("en")

    async def test_zero_card_outage_and_timeout_explain_failure_in_vietnamese(self) -> None:
        await self._assert_zero_card_failure("vi")

    async def test_both_http_entrypoints_explain_zero_card_failure_in_english(self) -> None:
        for entrypoint in ("/api/narration", "/api/narration/runs"):
            await self._assert_zero_card_failure("en", entrypoint)

    async def test_both_http_entrypoints_explain_zero_card_failure_in_vietnamese(self) -> None:
        for entrypoint in ("/api/narration", "/api/narration/runs"):
            await self._assert_zero_card_failure("vi", entrypoint)

    async def test_zero_card_validation_copy_is_preserved_for_all_entrypoints(self) -> None:
        for language in ("en", "vi"):
            for entrypoint in (None, "/api/narration", "/api/narration/runs"):
                for error in (HTTPException(422), HTTPException(503), TimeoutError()):
                    with self.subTest(
                        language=language, entrypoint=entrypoint, error=type(error).__name__
                    ):
                        response, _ = await self._approve(
                            language, HTTPException(422), error, entrypoint=entrypoint
                        )
                        count = (
                            2
                            if isinstance(error, HTTPException) and error.status_code == 422
                            else 1
                        )
                        self.assertEqual(response.status, "failed")
                        self.assertEqual(response.created_plans, ())
                        if language == "en":
                            draft_label = "draft" if count == 1 else "drafts"
                            answer = (
                                "Could not create 2/2 draft plans. "
                                f"{count} {draft_label} did not pass validation."
                            )
                        else:
                            answer = (
                                "Không thể tạo 2/2 kế hoạch nháp. "
                                f"{count} kế hoạch nháp không vượt qua bước kiểm tra tính hợp lệ."
                            )
                        self.assertEqual(response.summary_answer or "", answer)

    def test_card_defaults_accept_old_history_and_new_fields_round_trip(self) -> None:
        legacy = PlanBoardCardDTO.model_validate(
            {
                "trip_id": uuid4(),
                "destination_id": "da-lat",
                "status": "draft",
                "created_at": datetime.now(UTC),
            }
        )
        fields = {
            "validation_status": "warning",
            "review_complete": False,
            "requires_user_attention": True,
            "error_message": "Incomplete review",
        }
        self.assertTrue(all(getattr(legacy, field) is None for field in fields))
        latest = PlanBoardCardDTO.model_validate({**legacy.model_dump(), **fields})
        self.assertEqual(PlanBoardCardDTO.model_validate_json(latest.model_dump_json()), latest)
