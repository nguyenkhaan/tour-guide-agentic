import asyncio
import unittest
from datetime import date, time
from types import SimpleNamespace
from uuid import uuid4

from langgraph.errors import NodeCancelledError

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.planning.contract import PlanningFacts, PlanningResult
from src.agentic.workflows.planning.review_adapter import PlannerReviewAdapter
from src.agentic.workflows.planning_review.graph import PlanningDraft, PlanningReviewAgent
from src.agentic.workflows.review.graph import ReviewWorkflowResult
from src.shared.itinerary_dto import (
    DayPlanDTO,
    ItineraryDTO,
    SlotDTO,
    ValidationResult,
    ValidationSummary,
    Violation,
)
from src.shared.review_dto import ReviewReportResponse


def _validation() -> ValidationResult:
    return ValidationResult(
        is_valid=True,
        status="valid",
        violations=(),
        summary=ValidationSummary(
            total_cost_vnd=0,
            has_incomplete_budget=False,
            total_activity_minutes={1: 60},
            total_walking_distance_m={1: 0},
            unverified_walking_legs=0,
        ),
    )


def _draft(slot_id: str) -> PlanningDraft:
    return PlanningDraft(
        itinerary=ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 12, 1),
                    slots=(
                        SlotDTO(
                            slot_id=slot_id,
                            poi_id="da-lat:poi:test",
                            destination_id="da-lat",
                            start_time=time(9),
                            end_time=time(10),
                        ),
                    ),
                ),
            ),
        )
    )


def _report(reviewer: str, verdict: str = "approve") -> ReviewReportResponse:
    findings = (
        ()
        if verdict == "approve"
        else (
            {
                "slot_ref": "slot-1",
                "severity": "medium",
                "rule": "budget",
                "message": "Budget needs revision.",
                "suggestion": "Replace the slot.",
            },
        )
    )
    return ReviewReportResponse.model_validate(
        {"reviewer": reviewer, "verdict": verdict, "findings": findings}
    )


class _Reviewer:
    def __init__(self) -> None:
        self.calls = 0

    async def review(self, _request) -> ReviewWorkflowResult:
        self.calls += 1
        reports = (
            _report("local_expert"),
            _report("budget_checker", "request_changes" if self.calls == 1 else "approve"),
            _report("safety_reviewer"),
        )
        return ReviewWorkflowResult(
            review_round=self.calls, reports=reports, missing_reviewers=(), errors={}
        )


class _EmptyChangesReviewer:
    async def review(self, _request) -> ReviewWorkflowResult:
        return ReviewWorkflowResult(
            review_round=1,
            reports=(
                ReviewReportResponse.model_validate(
                    {"reviewer": "local_expert", "verdict": "request_changes", "findings": []}
                ),
                _report("budget_checker"),
                _report("safety_reviewer"),
            ),
            missing_reviewers=(),
            errors={},
        )


class _Planner:
    def __init__(self) -> None:
        self.calls = 0

    async def revise_for_review_findings(self, draft, _reports, *, next_review_round: int):
        self.calls += 1
        self.assert_round = next_review_round
        return _draft("slot-2")


class _SnapshotPlanner:
    def __init__(self, result: PlanningResult) -> None:
        self.result = result
        self.facts = []
        self.feedback = []

    async def plan(
        self, _profile, *, trip_id, feedback, previous_draft, previous_itinerary=None, facts=None
    ):
        self.facts.append(facts)
        self.feedback.append(feedback)
        self.previous_itinerary = previous_itinerary
        return self.result


class _Validator:
    def validate(self, _itinerary) -> ValidationResult:
        return _validation()


class PlanningReviewOrchestrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_invalid_planner_revision_stops_before_second_review(self) -> None:
        initial = PlanningResult(
            itinerary=_draft("slot-1").itinerary,
            validation=_validation(),
            planner_rounds=1,
            weather_status={},
            skill_version="1.1.0",
        )
        violation = Violation(
            rule="restricted_area_active",
            severity="error",
            slot_ref="slot-2",
            message="Synthetic active restriction",
        )
        invalid = initial.validation.model_copy(
            update={"is_valid": False, "status": "invalid", "violations": (violation,)}
        )
        revised = initial.model_copy(
            update={"itinerary": _draft("slot-2").itinerary, "validation": invalid}
        )
        planner = _SnapshotPlanner(revised)
        adapter = PlannerReviewAdapter(planner, object(), uuid4())
        reviewer = _Reviewer()
        result = await PlanningReviewAgent(adapter, reviewer, _Validator()).coordinate(
            adapter.initial(initial)
        )

        self.assertEqual(len(planner.feedback), 1)
        self.assertEqual(result.draft.itinerary, revised.itinerary)
        self.assertEqual(result.validation, invalid)
        self.assertEqual(reviewer.calls, 1)
        self.assertEqual(result.review_rounds_completed, 1)
        self.assertTrue(result.requires_user_attention)

    async def test_coordinator_traces_invalid_validation_and_revision_errors_safely(self) -> None:
        context = AuthenticatedRunContext(
            user_id="synthetic-owner", trip_id=uuid4(), destination_id="da-lat"
        )
        for error in (
            ToolError("timeout", "planner"),
            RuntimeError("synthetic-private-error"),
            asyncio.CancelledError(),
        ):
            events = []

            async def sink(event):
                events.append(event)

            class FailedPlanner:
                async def revise_for_review_findings(self, *args, **kwargs):
                    raise error

            runtime = SimpleNamespace(trace=TraceRecorder(context, sink))
            agent = PlanningReviewAgent(FailedPlanner(), _Reviewer(), _Validator(), runtime=runtime)
            with self.assertRaises(
                NodeCancelledError if isinstance(error, asyncio.CancelledError) else type(error)
            ):
                await agent.coordinate(_draft("slot-1"))
            event = events[-1]
            self.assertEqual((event.node, event.payload.status), ("revise", "error"))
            self.assertEqual(
                event.payload.code, "timeout" if isinstance(error, ToolError) else "unavailable"
            )
            self.assertNotIn("synthetic-private-error", event.model_dump_json())

        class InvalidValidator:
            def validate(self, itinerary):
                return _validation().model_copy(update={"is_valid": False, "status": "invalid"})

        events.clear()
        reviewer = _Reviewer()
        result = await PlanningReviewAgent(
            _Planner(), reviewer, InvalidValidator(), runtime=runtime
        ).coordinate(_draft("slot-1"))
        self.assertTrue(result.requires_user_attention)
        self.assertEqual(reviewer.calls, 0)
        self.assertEqual(events[0].node, "validate")
        self.assertEqual(events[0].payload.code, "invalid_data")
        self.assertEqual(events[0].payload.status, "error")

    async def test_high_findings_after_second_round_require_attention(self) -> None:
        class HighReviewer:
            calls = 0

            async def review(self, request):
                self.calls += 1
                slot_ref = request.itinerary["days"][0]["slots"][0]["slot_id"]
                safety = ReviewReportResponse.model_validate(
                    {
                        "reviewer": "safety_reviewer",
                        "verdict": "request_changes",
                        "findings": [
                            {
                                "slot_ref": slot_ref,
                                "severity": "high",
                                "rule": "restriction",
                                "message": "Restriction is active",
                                "suggestion": "Replace slot",
                            }
                        ],
                    }
                )
                return ReviewWorkflowResult(
                    review_round=self.calls,
                    reports=(_report("local_expert"), _report("budget_checker"), safety),
                )

        planner, reviewer = _Planner(), HighReviewer()
        result = await PlanningReviewAgent(planner, reviewer, _Validator()).coordinate(
            _draft("slot-1")
        )
        self.assertEqual(reviewer.calls, 2)
        self.assertEqual(planner.calls, 1)
        self.assertTrue(result.unresolved_high_findings)
        self.assertTrue(result.requires_user_attention)

    async def test_revises_once_then_runs_bounded_second_review(self) -> None:
        planner, reviewer = _Planner(), _Reviewer()
        result = await PlanningReviewAgent(planner, reviewer, _Validator()).coordinate(
            _draft("slot-1")
        )

        self.assertEqual(planner.calls, 1)
        self.assertEqual(planner.assert_round, 2)
        self.assertEqual(reviewer.calls, 2)
        self.assertEqual(result.review_rounds_completed, 2)
        self.assertFalse(result.requires_user_attention)

    async def test_empty_request_changes_report_does_not_trigger_repair(self) -> None:
        planner = _Planner()
        result = await PlanningReviewAgent(
            planner, _EmptyChangesReviewer(), _Validator()
        ).coordinate(_draft("slot-1"))

        self.assertEqual(planner.calls, 0)
        self.assertEqual(result.review_rounds_completed, 1)
        self.assertTrue(result.requires_user_attention)

    async def test_reviewer_repair_reuses_initial_fact_snapshot(self) -> None:
        facts = PlanningFacts(skill_version="1.1.0")
        draft = _draft("slot-1")
        planning = PlanningResult(
            itinerary=draft.itinerary,
            validation=_validation(),
            planner_rounds=1,
            weather_status={},
            skill_version="1.1.0",
            facts=facts,
        )
        planner = _SnapshotPlanner(planning)
        adapter = PlannerReviewAdapter(planner, object(), uuid4())
        adapter.initial(planning)
        await adapter.revise_for_review_findings(
            draft,
            (_report("budget_checker", "request_changes"),),
            next_review_round=2,
        )

        self.assertEqual(planner.facts, [facts])
        self.assertIs(planner.previous_itinerary, draft.itinerary)

    async def test_reviewer_repair_keeps_structured_replan_preferences(self) -> None:
        facts = PlanningFacts(skill_version="1.1.0")
        draft = _draft("slot-1")
        planning = PlanningResult(
            itinerary=draft.itinerary,
            validation=_validation(),
            planner_rounds=1,
            weather_status={},
            skill_version="1.1.0",
            facts=facts,
        )
        planner = _SnapshotPlanner(planning)
        adapter = PlannerReviewAdapter(planner, object(), uuid4())
        adapter.initial(planning, preference_feedback=["setting: indoor"])
        await adapter.revise_for_review_findings(
            draft,
            (_report("budget_checker", "request_changes"),),
            next_review_round=2,
        )

        self.assertIn("setting: indoor", planner.feedback[0])

    async def test_reports_review_and_revision_progress_in_order(self) -> None:
        events: list[tuple[str, int]] = []

        async def progress(phase: str, review_round: int) -> None:
            events.append((phase, review_round))

        await PlanningReviewAgent(
            _Planner(), _Reviewer(), _Validator(), progress_callback=progress
        ).coordinate(_draft("slot-1"))

        self.assertEqual(
            events,
            [
                ("review_started", 1),
                ("review_finished", 1),
                ("revision_started", 1),
                ("review_started", 2),
                ("review_finished", 2),
            ],
        )

    async def test_reviewer_repair_forwards_planner_progress_when_supported(self) -> None:
        draft = _draft("slot-1")
        planning = PlanningResult(
            itinerary=draft.itinerary,
            validation=_validation(),
            planner_rounds=1,
            weather_status={},
            skill_version="1.1.0",
        )

        class _ProgressPlanner(_SnapshotPlanner):
            async def plan(self, _profile, *, progress_callback=None, **kwargs):
                self.progress_callback = progress_callback
                return self.result

        def callback(_event) -> None:
            return None

        supported = _ProgressPlanner(planning)
        adapter = PlannerReviewAdapter(supported, object(), uuid4(), progress_callback=callback)
        adapter.initial(planning)
        await adapter.revise_for_review_findings(
            draft, (_report("budget_checker", "request_changes"),), next_review_round=2
        )
        self.assertIs(supported.progress_callback, callback)

        legacy = _SnapshotPlanner(planning)
        adapter = PlannerReviewAdapter(legacy, object(), uuid4(), progress_callback=callback)
        adapter.initial(planning)
        await adapter.revise_for_review_findings(
            draft, (_report("budget_checker", "request_changes"),), next_review_round=2
        )
        self.assertEqual(len(legacy.facts), 1)
