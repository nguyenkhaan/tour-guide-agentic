"""Verdict/facts and high-finding confirmation boundaries, without provider/DB calls."""

import unittest
from hashlib import sha256
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.review.validation import (
    RequiredFinding,
    ReviewFactError,
    required_fact_findings,
    validate_fact_verdict,
)
from src.modules.trip.trip_dto import ConfirmItineraryRequest
from src.modules.trip.trip_service import TripService
from src.shared.review_dto import ReviewerName, ReviewReportResponse


def itinerary():
    return {
        "days": [
            {
                "day_number": 1,
                "date": "2026-11-17",
                "slots": [
                    {
                        "slot_id": "s1",
                        "poi_id": "da-lat:poi:003",
                        "destination_id": "da-lat",
                        "start_time": "09:00:00",
                        "end_time": "12:00:00",
                        "is_outdoor": True,
                    }
                ],
            }
        ]
    }


def report(reviewer, requirements=()):
    return ReviewReportResponse.model_validate(
        {
            "reviewer": reviewer,
            "verdict": "request_changes" if requirements else "approve",
            "findings": [
                {
                    "slot_ref": item.slot_ref,
                    "rule": item.rule,
                    "severity": "high" if item.high else "low",
                    "message": "Verified issue",
                    "suggestion": "Resolve verified issue",
                }
                for item in requirements
            ],
        }
    )


class FactGuardTests(unittest.TestCase):
    def test_planning_response_exposes_high_and_attention_even_when_review_complete(self):
        from src.agentic.workflows.planning_review.graph import PlanningDraft, PlanningReviewResult
        from src.agentic.workflows.review.graph import ReviewWorkflowResult
        from src.modules.trip.trip_planning_service import _build_itinerary_response
        from src.shared.itinerary_dto import ItineraryDTO
        from src.shared.trip_profile_dto import TripProfile
        from tests.test_itinerary_api import _profile, _result

        trip_id = uuid4()
        profile = TripProfile.model_validate(_profile())
        planning = _result(trip_id)
        planning = planning.model_copy(
            update={
                "itinerary": ItineraryDTO.model_validate(
                    {"destination_id": "da-lat", **itinerary()}
                )
            }
        )
        slot_ref = planning.itinerary.days[0].slots[0].slot_id
        safety = ReviewReportResponse.model_validate(
            {
                "reviewer": "safety_reviewer",
                "verdict": "request_changes",
                "findings": [
                    {
                        "slot_ref": slot_ref,
                        "severity": "high",
                        "rule": "active_restriction",
                        "message": "Active restriction",
                        "suggestion": "Replace slot",
                    }
                ],
            }
        )
        review = PlanningReviewResult(
            draft=PlanningDraft(itinerary=planning.itinerary),
            validation=planning.validation,
            review_results=(
                ReviewWorkflowResult(
                    review_round=2,
                    reports=(report("local_expert"), report("budget_checker"), safety),
                ),
            ),
            review_rounds_completed=2,
            requires_user_attention=True,
            unresolved_high_findings=True,
        )
        response = _build_itinerary_response(
            trip_id=trip_id,
            run_id=uuid4(),
            version=4,
            plan_status="draft",
            planning=planning,
            profile=profile,
            review=review,
        )
        self.assertTrue(response.review_complete)
        self.assertTrue(response.requires_user_attention)
        self.assertTrue(response.has_high_findings)
        self.assertEqual(response.review_round, 2)

    def test_budget_missing_price_and_known_overrun_both_require_findings(self):
        facts = {
            "budget": {"total": 100},
            "slots": [
                {"slot_id": "s1", "cost_vnd": None, "price_status": "unverified"},
                {"slot_id": "s2", "cost_vnd": 200, "price_status": "verified"},
            ],
        }
        required = required_fact_findings("budget_checker", itinerary(), facts)
        self.assertEqual(
            {(item.rule, item.slot_ref) for item in required},
            {("cost_unverified", "s1"), ("budget_exceeded", "s2")},
        )
        with self.assertRaises(ToolError):
            validate_fact_verdict(report("budget_checker"), required)
        with self.assertRaises(ToolError):
            validate_fact_verdict(report("budget_checker", required[:1]), required)
        validate_fact_verdict(report("budget_checker", required), required)

    def test_verified_zero_under_or_equal_budget_can_approve(self):
        for price, status, count in (
            (0, "verified", 0),
            (100, "verified", 0),
            (0, "unverified", 1),
            (101, "verified", 1),
        ):
            required = required_fact_findings(
                "budget_checker",
                itinerary(),
                {
                    "budget": {"total": 100},
                    "slots": [{"slot_id": "s1", "cost_vnd": price, "price_status": status}],
                },
            )
            self.assertEqual(len(required), count)

    def test_active_restriction_needs_high_not_low(self):
        required = required_fact_findings(
            "safety_reviewer",
            itinerary(),
            {
                "slots": [{"slot_id": "s1", "restriction": {"status": "active"}}],
            },
        )
        self.assertEqual(required[0].rule, "active_restriction")
        with self.assertRaises(ToolError):
            validate_fact_verdict(report("safety_reviewer"), required)
        low = report("safety_reviewer", required).model_dump()
        low["findings"][0]["severity"] = "low"
        with self.assertRaises(ToolError):
            validate_fact_verdict(ReviewReportResponse.model_validate(low), required)
        validate_fact_verdict(report("safety_reviewer", required), required)

    def test_active_restriction_is_bound_to_the_restricted_slot_in_a_mixed_day(self):
        day_plan = itinerary()
        slots = day_plan["days"][0]["slots"]
        slots.append({**slots[0], "slot_id": "s2", "poi_id": "da-lat:poi:004"})
        required = required_fact_findings(
            "safety_reviewer",
            day_plan,
            {
                "slots": [
                    {"slot_id": "s1", "restriction": {"status": "clear"}},
                    {"slot_id": "s2", "restriction": {"status": "active"}},
                ]
            },
        )
        restricted = RequiredFinding("active_restriction", "s2", high=True)
        clear = RequiredFinding("active_restriction", "s1", high=True)
        self.assertEqual(required, (restricted,))
        validate_fact_verdict(report("safety_reviewer", (restricted,)), required)
        for claims in ((clear,), (restricted, clear)):
            with self.subTest(claims=claims), self.assertRaises(ReviewFactError) as caught:
                validate_fact_verdict(report("safety_reviewer", claims), required)
            self.assertEqual(caught.exception.slot_ref, "s1")
        with self.assertRaises(ReviewFactError) as omitted:
            validate_fact_verdict(report("safety_reviewer"), required)
        self.assertEqual(omitted.exception.slot_ref, "s2")

    def test_unknown_restriction_is_not_promoted_to_active_hazard(self):
        required = required_fact_findings(
            "safety_reviewer",
            itinerary(),
            {
                "slots": [{"slot_id": "s1", "restriction": {"status": "unknown"}}],
                "weather": {"2026-11-17": {"status": "unavailable"}},
            },
        )
        self.assertEqual(required, ())
        claimed = RequiredFinding("active_restriction", "s1", high=True)
        with self.assertRaises(ToolError):
            validate_fact_verdict(report("safety_reviewer", (claimed,)), required)
        validate_fact_verdict(report("safety_reviewer"), required)

    def test_mobility_confirmation_requires_uncertainty_not_diagnosis(self):
        required = required_fact_findings(
            "safety_reviewer",
            itinerary(),
            {
                "slots": [{"slot_id": "s1"}],
                "travelers": {"mobility_requires_confirmation": True},
            },
        )
        self.assertEqual(required[0].rule, "mobility_unverified")
        self.assertFalse(required[0].high)

    def test_weather_uses_shared_thresholds_and_only_overlapping_outdoor_slot(self):
        from tests.test_itinerary_validator import _make_weather

        forecast = _make_weather()
        hours = tuple(hour.model_copy(update={"weather_code": 95}) for hour in forecast.hours)
        weather = forecast.model_copy(update={"hours": hours})
        schedule = itinerary()
        schedule["days"][0]["date"] = weather.date.isoformat()
        facts = {
            "slots": [{"slot_id": "s1"}],
            "weather": {weather.date.isoformat(): weather.model_dump(mode="json")},
        }
        required = required_fact_findings("safety_reviewer", schedule, facts)
        self.assertIn("weather_hazard_thunderstorm", [item.rule for item in required])
        schedule["days"][0]["slots"][0]["is_outdoor"] = False
        revised = required_fact_findings("safety_reviewer", schedule, facts)
        self.assertEqual(revised, ())
        with self.assertRaises(ReviewFactError):
            validate_fact_verdict(report("safety_reviewer", required), revised)

    def test_local_expert_requires_outside_opening_hours_when_verified_hours_conflict(self):
        schedule = itinerary()
        schedule["days"][0]["date"] = "2026-12-15"  # Tuesday
        schedule["days"][0]["slots"][0]["start_time"] = "12:00:00"
        schedule["days"][0]["slots"][0]["end_time"] = "13:00:00"
        facts = {
            "slots": [
                {
                    "slot_id": "s1",
                    "poi": {
                        "opening_hours": "Mo-Fr 08:00-11:00,14:00-16:30; Sa-Su off",
                        "opening_hours_status": "verified",
                    },
                }
            ]
        }
        required = required_fact_findings("local_expert", schedule, facts)
        self.assertEqual(
            [(item.rule, item.slot_ref) for item in required], [("outside_opening_hours", "s1")]
        )

    def test_child_and_elderly_safety_require_findings_for_matching_tags(self):
        schedule = itinerary()
        child_facts = {
            "travelers": {"adults": 2, "children": [4]},
            "slots": [{"slot_id": "s1", "poi": {"tags": ["nature", "waterfall", "adventure"]}}],
        }
        self.assertEqual(
            [
                (item.rule, item.slot_ref)
                for item in required_fact_findings("safety_reviewer", schedule, child_facts)
            ],
            [("child_safety", "s1")],
        )
        elderly_facts = {
            "travelers": {"adults": 2, "children": [], "elderly": True},
            "slots": [{"slot_id": "s1", "poi": {"tags": ["nature", "rocks", "photography"]}}],
        }
        self.assertEqual(
            [
                (item.rule, item.slot_ref)
                for item in required_fact_findings("safety_reviewer", schedule, elderly_facts)
            ],
            [("elderly_safety", "s1")],
        )
        aged_65_facts = {
            "travelers": {"adults": 2, "children": [], "adults_aged_65_plus": 1},
            "slots": [{"slot_id": "s1", "poi": {"tags": ["nature", "rocks", "photography"]}}],
        }
        self.assertEqual(
            [
                (item.rule, item.slot_ref)
                for item in required_fact_findings("safety_reviewer", schedule, aged_65_facts)
            ],
            [("elderly_safety", "s1")],
        )

    def test_safety_review_report_schema_preserves_child_and_elderly_rules(self):
        from src.agentic.workflows.review.contract import SafetyReviewReport

        for rule in ("child_safety", "elderly_safety"):
            parsed = SafetyReviewReport.model_validate(
                {
                    "reviewer": "safety_reviewer",
                    "verdict": "request_changes",
                    "findings": [
                        {
                            "slot_ref": "s1",
                            "severity": "medium",
                            "category": rule,
                            "rule": rule,
                            "message": "Age safety concern",
                            "suggestion": "Choose an alternative stop",
                        }
                    ],
                }
            )
            self.assertEqual(parsed.public_report().findings[0].rule, rule)


class ConfirmationGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_budget_and_safety_false_approve_are_repaired_before_return(self):
        from src.agentic.workflows.review.graph import LangChainReviewerGenerator
        from tests.test_review_workflow import Model, registry, request, runtime

        cases: tuple[tuple[ReviewerName, str, dict[str, Any]], ...] = (
            (
                "budget_checker",
                "cost_unverified",
                {
                    "budget": {"total": 100},
                    "slots": [{"slot_id": "s1", "cost_vnd": None, "price_status": "unverified"}],
                },
            ),
            (
                "safety_reviewer",
                "active_restriction",
                {"slots": [{"slot_id": "s1", "restriction": {"status": "active"}}]},
            ),
        )
        for reviewer, rule, facts in cases:
            required = required_fact_findings(reviewer, request().itinerary, facts)
            model = Model([report(reviewer).model_dump(), report(reviewer, required).model_dump()])
            rt, events = runtime(model)
            with patch(
                "src.agentic.workflows.review.graph.collect_facts", AsyncMock(return_value=facts)
            ):
                actual = await LangChainReviewerGenerator(rt, registry()).review(
                    reviewer, request()
                )
            self.assertEqual(len(model.calls), 2)
            self.assertEqual(actual.findings[0].rule, rule)
            rejected = [event for event in events if event.payload.rule == "review_fact_evidence"]
            expected_ref = "ref:" + sha256(b"s1").hexdigest()[:24]
            self.assertEqual(
                [event.payload.violation_refs for event in rejected], [(expected_ref,)]
            )

    def setUp(self):
        self.session = AsyncMock()
        self.service = TripService(self.session)
        self.trip = SimpleNamespace(
            trip_id=uuid4(),
            version=4,
            destination_id="da-lat",
            state_json={
                "itinerary": {"validation": {"status": "valid"}},
                "review_round": 2,
                "review_reports": [
                    {
                        "reviewer": "safety_reviewer",
                        "verdict": "request_changes",
                        "findings": [
                            {
                                "slot_ref": "s1",
                                "rule": "active_restriction",
                                "severity": "high",
                                "message": "Active restriction",
                                "suggestion": "Resolve restriction",
                            }
                        ],
                    }
                ],
            },
        )
        self.get_trip_mock = AsyncMock(return_value=self.trip)
        self.update_trip_state_mock = AsyncMock(return_value=self.trip)
        self.enterContext(patch.object(self.service, "get_trip", self.get_trip_mock))
        self.enterContext(
            patch.object(self.service, "update_trip_state", self.update_trip_state_mock)
        )

    async def test_high_cannot_be_silently_confirmed(self):
        with self.assertRaises(HTTPException) as error:
            await self.service.confirm_itinerary("owner", self.trip.trip_id, expected_version=4)
        self.assertEqual(error.exception.status_code, 409)
        self.update_trip_state_mock.assert_not_awaited()

    async def test_acknowledgement_preserves_high_and_is_bound_to_version(self):
        await self.service.confirm_itinerary(
            "owner", self.trip.trip_id, expected_version=4, acknowledge_high_findings=True
        )
        self.update_trip_state_mock.assert_awaited_once()
        update_args = self.update_trip_state_mock.await_args
        assert update_args is not None
        stored = update_args.kwargs["state_json"]
        self.assertEqual(stored["review_reports"][0]["findings"][0]["severity"], "high")
        self.assertEqual(stored["itinerary"]["review_acknowledgement"]["state_version"], 4)
        self.assertEqual(stored["itinerary_confirmation"], "confirmed")
        self.update_trip_state_mock.reset_mock()
        with self.assertRaises(HTTPException) as error:
            await self.service.confirm_itinerary(
                "owner", self.trip.trip_id, expected_version=3, acknowledge_high_findings=True
            )
        self.assertEqual(error.exception.status_code, 409)
        self.update_trip_state_mock.assert_not_awaited()

    async def test_no_high_keeps_existing_confirmation_contract(self):
        self.trip.state_json["review_reports"] = []
        await self.service.confirm_itinerary("owner", self.trip.trip_id, expected_version=4)
        self.update_trip_state_mock.assert_awaited_once()

    async def test_foreign_owner_still_rejected(self):
        self.get_trip_mock.side_effect = HTTPException(404, "Trip not found")
        with self.assertRaises(HTTPException) as error:
            await self.service.confirm_itinerary(
                "foreign", self.trip.trip_id, expected_version=4, acknowledge_high_findings=True
            )
        self.assertEqual(error.exception.status_code, 404)
        self.update_trip_state_mock.assert_not_awaited()

    def test_acknowledgement_requires_real_boolean(self):
        with self.assertRaises(ValidationError):
            ConfirmItineraryRequest.model_validate(
                {"expected_version": 4, "acknowledge_high_findings": "yes"}
            )
