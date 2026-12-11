"""Controlled UC-06 evidence. The reviewer model and tool data are synthetic."""

import asyncio
import json
import unittest
from datetime import date, datetime, time
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest.mock import patch
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException
from langchain_core.runnables import RunnableLambda
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.model.contract import Output, StructuredRunnable
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.evidence import ExecutionEvidence
from src.agentic.workflows.planning.contract import PlanningResult
from src.agentic.workflows.planning.graph import PlannerAgent
from src.agentic.workflows.planning.review_adapter import PlannerReviewAdapter
from src.agentic.workflows.planning_review.graph import PlanningDraft, PlanningReviewAgent
from src.agentic.workflows.review.graph import (
    LangChainReviewerGenerator,
    ReviewAgent,
    ReviewRequest,
)
from src.app import app
from src.modules.trip.trip_dependency import get_trip_planning_service, get_trip_review_service
from src.modules.trip.trip_planning_service import ItineraryRunStore, TripPlanningService
from src.modules.trip.trip_review_service import TripReviewService
from src.modules.trip.trip_service import TripService
from src.services.destination_registry import DestinationRegistry
from src.services.itinerary_validator import ItineraryValidator
from src.shared.itinerary_dto import DayPlanDTO, ItineraryDTO, SlotDTO
from src.shared.review_dto import REVIEWER_NAMES, ReviewReportResponse, ReviewStatusResponse
from src.shared.trip_profile_dto import BudgetVnd, LodgingPreference, Travelers, TripProfile
from tests.auth_helpers import bearer_headers, use_synthetic_auth
from tests.test_trip_workflow_service import FakeSession

ROOT = Path(__file__).resolve().parents[3]
CONTROLLED_EVAL_FILE = "uc06-review-controlled.json"
PLANNING_SERVICE = "src.modules.trip.trip_planning_service"
SUBJECT = "synthetic-uc06-owner"
MODEL = "scripted-required-findings-v1"


class FixturePlanner:
    def __init__(self, fixture, case, *, repair=True):
        self.fixture = fixture
        self.case = case
        self.repair = repair
        self.destination = case["destination_id"]
        self.date = date.fromisoformat(fixture["date"])
        self.validator = ItineraryValidator()

    def profile(self) -> TripProfile:
        return TripProfile(
            destination_id=self.destination,
            start_date=self.date,
            end_date=self.date,
            travelers=Travelers(adults=2),
            budget_vnd=BudgetVnd(
                total=self.case.get("budget_vnd", self.fixture["base_budget_vnd"])
            ),
            lodging=LodgingPreference(mode="none"),
            transport="car",
            route="plan",
        )

    async def plan(self, profile, *, trip_id, feedback=(), **_kwargs) -> PlanningResult:
        base_costs = self.fixture["base_costs_vnd"]
        costs = self.case.get("costs_vnd", base_costs)
        base_leg = self.fixture["base_leg_minutes"]
        leg = self.case.get("leg_minutes", base_leg)
        slots = []
        for index, cost in enumerate(costs, 1):
            ref = f"s{index}"
            destination = self.destination
            if self.case.get("foreign_stop") == index:
                destination = next(
                    d.destination_id
                    for d in DestinationRegistry().catalog()
                    if d.destination_id != self.destination
                )
            if self.repair and any(f"cost_unverified at {ref}:" in item for item in feedback):
                cost = base_costs[index - 1]
            minutes = 0 if index == 1 else leg
            if self.repair and any(
                f"travel_time_unverified at {ref}:" in item for item in feedback
            ):
                minutes = base_leg
            start, end = (time(9), time(11, 30)) if index == 1 else (time(13), time(14))
            slots.append(
                SlotDTO(
                    slot_id=ref,
                    poi_id=f"{destination}:poi:{index:03d}",
                    destination_id=destination,
                    start_time=start,
                    end_time=end,
                    cost_vnd=cost,
                    price_status="unverified" if cost is None else "verified",
                    travel_minutes_from_prev=minutes,
                    travel_status="unverified" if minutes is None else "verified",
                    travel_mode="driving-car",
                    opening_hours="Mo-Su 08:00-17:00",
                    is_outdoor=index == 1,
                )
            )
        itinerary = ItineraryDTO(
            trip_id=str(trip_id),
            destination_id=self.destination,
            days=(DayPlanDTO(day_number=1, date=self.date, slots=tuple(slots)),),
        )
        return PlanningResult(
            itinerary=itinerary,
            validation=self.validator.validate(itinerary, profile),
            planner_rounds=1,
            weather_status={},
            skill_version="synthetic-v1",
        )

    async def invoke(self, name, arguments, *, context, **_kwargs):
        """Synthetic tool boundary. The workflow still validates scope and facts."""
        assert context.destination_id == self.destination
        payload = {"destination_id": self.destination}
        if name == "get_poi":
            payload["poi_id"] = arguments["poi_id"]
        elif name == "retrieve_knowledge":
            payload = {"filters": {"destination_id": self.destination}, "hits": []}
        elif name == "get_travel_time":
            payload.update(
                from_poi_id=arguments["from_poi_id"],
                to_poi_id=arguments["to_poi_id"],
                minutes=self.fixture["base_leg_minutes"],
            )
        elif name == "check_restricted_area":
            active = (
                arguments["poi_id"]
                == f"{self.destination}:poi:{self.case.get('restricted_stop', 0):03d}"
            )
            payload.update(
                poi_id=arguments["poi_id"], status="active" if active else "clear", matched_areas=[]
            )
        elif name == "get_weather_forecast":
            timezone = ZoneInfo("Asia/Ho_Chi_Minh")
            payload.update(
                date=self.date.isoformat(),
                fetched_at=datetime.combine(self.date, time(), timezone).isoformat(),
                status="available",
                hours=[
                    {
                        "time": datetime.combine(self.date, time(hour), timezone).isoformat(),
                        "temperature_c": 20.0,
                        "precipitation_mm": 0.0,
                        "weather_code": 95 if self.case.get("thunderstorm") and hour == 10 else 0,
                    }
                    for hour in range(24)
                ],
            )
        else:
            raise AssertionError(f"Unexpected review tool: {name}")
        return SimpleNamespace(model_dump=lambda **_: payload)


class ControlledReviewerModel:
    def __init__(self, *, timeout_reviewer=None, invalid_reviewer=None):
        self.timeout_reviewer = timeout_reviewer
        self.invalid_reviewer = invalid_reviewer

    def structured(self, schema: type[Output]) -> StructuredRunnable:
        async def invoke(messages):
            assert issubclass(schema, ReviewReportResponse)
            prompt = json.loads(messages[1].content)
            reviewer = prompt["reviewer"]
            if reviewer == self.timeout_reviewer:
                raise TimeoutError
            facts = prompt["verified_facts"]
            required = list(facts.get("required_fact_findings", []))
            travel = facts.get("required_travel_findings", {})
            required.extend(
                {"rule": travel["rule"], "slot_ref": ref, "high": False}
                for ref in travel.get("slot_refs", [])
            )
            if reviewer == self.invalid_reviewer:
                required.append(
                    {"rule": "travel_time_unverified", "slot_ref": "missing-slot", "high": False}
                )
            return {
                "parsed": schema.model_validate(
                    {
                        "reviewer": reviewer,
                        "verdict": "request_changes" if required else "approve",
                        "findings": [
                            {
                                "rule": item["rule"],
                                "slot_ref": item["slot_ref"],
                                "severity": "high" if item["high"] else "medium",
                                "message": "Synthetic reviewer finding.",
                                "suggestion": "Check the supplied evidence.",
                            }
                            for item in required
                        ],
                    }
                ),
                "parsing_error": None,
            }

        return RunnableLambda(invoke)


def make_runtime(context, sink, model):
    return AgentRuntime(context, model, TraceRecorder(context, sink), "controlled", MODEL)


def coordinator(runtime, adapter, planner):
    reviewer = ReviewAgent(
        LangChainReviewerGenerator(runtime, cast(AgentToolRegistry, planner)), runtime
    )
    return PlanningReviewAgent(adapter, reviewer, planner.validator, runtime=runtime), reviewer


def review_request(draft: PlanningDraft) -> ReviewRequest:
    return ReviewRequest(
        destination_id=draft.itinerary.destination_id,
        itinerary=draft.itinerary.model_dump(mode="json"),
        verified_facts=draft.verified_facts,
        review_round=1,
    )


class InMemoryTripStore:
    """Trip persistence seam for the ASGI replay. No database connection."""

    def __init__(self, profile):
        self.row = SimpleNamespace(
            trip_id=uuid4(),
            destination_id=profile.destination_id,
            version=1,
            state_json={"profile": profile.model_dump(mode="json")},
        )

    async def get_trip(self, user_id, trip_id):
        if user_id != SUBJECT or trip_id != self.row.trip_id:
            raise HTTPException(404, "Trip not found")
        return self.row

    async def update_trip_state(self, user_id, trip_id, *, expected_version, state_json, **_kwargs):
        row = await self.get_trip(user_id, trip_id)
        if row.version != expected_version:
            raise HTTPException(409, "Trip version conflict")
        row.state_json = state_json
        row.version += 1
        return row


def score(rows):
    eligible = [row for row in rows if not row["cross_destination_rejected"]]
    tp = sum(row["true_positives"] for row in eligible)
    fp = sum(row["false_positives"] for row in eligible)
    fn = sum(row["false_negatives"] for row in eligible)
    return {
        "cases": len(rows),
        "review_cases": len(eligible),
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "recall": tp / (tp + fn) if tp + fn else None,
        "precision": tp / (tp + fp) if tp + fp else None,
        "validator_off_pass": sum(row["validator_off"] != "invalid" for row in rows),
        "validator_on_pass": sum(row["validator_on"] != "invalid" for row in rows),
        "validator_off_valid_without_warnings": sum(
            row["validator_off"] == "valid" for row in rows
        ),
        "validator_on_valid_without_warnings": sum(row["validator_on"] == "valid" for row in rows),
    }


class UC06EvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def run_fixture(self, fixture, case):
        trip_id = uuid4()
        planner = FixturePlanner(fixture, case)
        profile = planner.profile()
        context = AuthenticatedRunContext(
            user_id=SUBJECT, trip_id=trip_id, destination_id=planner.destination
        )

        async def discard_event(_event):
            pass

        runtime = make_runtime(context, discard_event, ControlledReviewerModel())
        initial = await planner.plan(profile, trip_id=trip_id)
        adapter = PlannerReviewAdapter(cast(PlannerAgent, planner), profile, trip_id)
        draft = adapter.initial(initial)
        workflow, reviewer = coordinator(runtime, adapter, planner)
        compared = await workflow.coordinate(draft)

        try:
            request = review_request(draft)
        except ValidationError:
            self.assertFalse(initial.validation.is_valid)
            self.assertEqual(compared.review_results, ())
            diagnostics = None
        else:
            # If the validator preempted the board, measure its first-round
            # detection separately without changing the paired A/B result.
            diagnostics = (
                compared.review_results[0]
                if compared.review_results
                else await reviewer.review(request)
            )
            self.assertEqual(diagnostics.missing_reviewers, ())
        return {
            "case_id": case["case_id"],
            "destination_id": planner.destination,
            "run_id": str(context.run_id),
            "cross_destination_rejected": diagnostics is None,
            "validator_off": initial.validation.status,
            "validator_on": compared.validation.status,
            "rounds_with_reviewers": compared.review_rounds_completed,
            "diagnostic_only": diagnostics is not None and not compared.review_results,
            "observed_findings": sorted(
                {
                    (report.reviewer, finding.rule, finding.slot_ref, finding.severity)
                    for report in (diagnostics.reports if diagnostics else ())
                    for finding in report.findings
                }
            ),
        }

    async def run_api_case(self, fixture, case, *, model=None, repair=True):
        planner = FixturePlanner(fixture, case, repair=repair)
        store = InMemoryTripStore(planner.profile())
        session = cast(AsyncSession, FakeSession([]))
        persistence = cast(TripService, store)
        planning = TripPlanningService(session, persistence, run_store=ItineraryRunStore())
        review_service = TripReviewService(session)
        review_service._trips = persistence
        model = model or ControlledReviewerModel()
        evidence: ExecutionEvidence | None = None

        def controlled_runtime(*, context, trace_sink, **_):
            nonlocal evidence
            evidence = ExecutionEvidence(context)
            return make_runtime(context, trace_sink, model)

        async def capture(event):
            assert evidence is not None
            await evidence.collect(event)

        path = f"/api/trips/{store.row.trip_id}"
        headers = bearer_headers(SUBJECT)
        with (
            patch.dict(
                app.dependency_overrides,
                {
                    get_trip_planning_service: lambda: planning,
                    get_trip_review_service: lambda: review_service,
                },
            ),
            patch(
                f"{PLANNING_SERVICE}.create_agent_runtime",
                side_effect=controlled_runtime,
            ),
            patch(f"{PLANNING_SERVICE}.create_planner_agent", return_value=planner),
            patch(
                f"{PLANNING_SERVICE}.create_planning_review_agent",
                side_effect=lambda runtime, adapter, **_: coordinator(runtime, adapter, planner)[0],
            ),
            patch(f"{PLANNING_SERVICE}.DatabaseTraceSink", return_value=capture),
        ):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                start = await client.post(
                    f"{path}/itinerary/runs", json={"expected_version": 1}, headers=headers
                )
                self.assertEqual(start.status_code, 202, start.text)
                run_id = start.json()["run_id"]
                async with asyncio.timeout(10):
                    while True:
                        polled = await client.get(
                            f"{path}/itinerary/runs/{run_id}", headers=headers
                        )
                        self.assertEqual(polled.status_code, 200)
                        if polled.json()["status"] != "running":
                            break
                        await asyncio.sleep(0.02)
                self.assertEqual(polled.json()["status"], "completed", polled.text)
                response = await client.get(f"{path}/reviews", headers=headers)
                self.assertEqual(response.status_code, 200, response.text)
                snapshot = ReviewStatusResponse.model_validate(response.json())
                foreign = await client.get(
                    f"{path}/reviews", headers=bearer_headers("synthetic-uc06-other")
                )
                self.assertEqual(foreign.status_code, 404)
        result = polled.json()["result"]
        self.assertEqual(snapshot.version, result["version"])
        self.assertEqual(snapshot.trip_id, store.row.trip_id)
        self.assertEqual(snapshot.destination_id, planner.destination)
        self.assertEqual(snapshot.review_round, result["review_round"])
        self.assertEqual(snapshot.has_high_findings, result["has_high_findings"])
        self.assertEqual(snapshot.completion_status == "complete", result["review_complete"])
        if snapshot.missing_reviewers or any(report.findings for report in snapshot.reports):
            self.assertTrue(result["requires_user_attention"])
        self.assertNotIn("user_id", response.json())
        assert evidence is not None
        events = evidence.events
        self.assertTrue(events)
        self.assertTrue(all(event.run_id == UUID(run_id) for event in events))
        self.assertTrue(all(event.trip_id == snapshot.trip_id for event in events))
        self.assertTrue(all(event.destination_id == snapshot.destination_id for event in events))
        return snapshot, evidence

    async def collect_controlled_evidence(self):
        use_synthetic_auth(self)
        fixture = json.loads(
            (ROOT / "evals/fixtures" / CONTROLLED_EVAL_FILE).read_text(encoding="utf-8")
        )
        cases = {case["case_id"]: case for case in fixture["cases"]}
        self.assertGreaterEqual(len(cases), 10)
        self.assertEqual(len(cases), len(fixture["cases"]))
        self.assertTrue(all(case["synthetic"] for case in cases.values()))
        rows = [await self.run_fixture(fixture, case) for case in cases.values()]
        # Gold answers are only loaded after workflow execution.
        gold = {
            entry["case_id"]: entry
            for entry in json.loads(
                (ROOT / "evals/gold" / CONTROLLED_EVAL_FILE).read_text(encoding="utf-8")
            )
        }
        self.assertEqual(set(cases), set(gold))
        for row in rows:
            expected = gold[row["case_id"]]
            actual_set = set(row["observed_findings"])
            expected_set = {tuple(finding) for finding in expected["expected_findings"]}
            self.assertEqual(
                row["cross_destination_rejected"], expected["cross_destination_rejected"]
            )
            row.update(
                true_positives=len(actual_set & expected_set),
                false_positives=len(actual_set - expected_set),
                false_negatives=len(expected_set - actual_set),
            )
        summary = {
            destination: score([row for row in rows if row["destination_id"] == destination])
            for destination in sorted({row["destination_id"] for row in rows})
        }
        summary["total"] = score(rows)
        for result in summary.values():
            self.assertGreaterEqual(result["recall"], 0.75)
            self.assertEqual(result["false_positives"], 0)
            self.assertEqual(result["validator_off_pass"], result["validator_on_pass"])
            self.assertGreater(
                result["validator_on_valid_without_warnings"],
                result["validator_off_valid_without_warnings"],
            )

        api_scenarios = (
            ("clean_approve", "da-lat-clean", ControlledReviewerModel(), None),
            ("unresolved_high", "da-lat-active-restriction", ControlledReviewerModel(), None),
            ("reviewer_disagreement", "nha-trang-missing-price", ControlledReviewerModel(), None),
            (
                "timeout",
                "nha-trang-clean",
                ControlledReviewerModel(timeout_reviewer="safety_reviewer"),
                "safety_reviewer",
            ),
            (
                "invalid_slot_ref",
                "da-lat-clean",
                ControlledReviewerModel(invalid_reviewer="local_expert"),
                "local_expert",
            ),
        )
        api_results = []
        trace = []
        for name, case_id, model, missing in api_scenarios:
            with self.subTest(scenario=name):
                snapshot, evidence = await self.run_api_case(
                    fixture, cases[case_id], model=model, repair=False
                )
                events = evidence.events
                verdicts = {report.reviewer: report.verdict for report in snapshot.reports}
                self.assertEqual(
                    set(verdicts), set(REVIEWER_NAMES) - ({missing} if missing else set())
                )
                self.assertEqual(
                    snapshot.completion_status, "incomplete" if missing else "complete"
                )
                self.assertEqual(snapshot.missing_reviewers, (missing,) if missing else ())
                self.assertEqual(snapshot.has_high_findings, name == "unresolved_high")
                if name == "clean_approve":
                    self.assertEqual(set(verdicts.values()), {"approve"})
                    self.assertEqual(snapshot.review_round, 1)
                if name in ("unresolved_high", "reviewer_disagreement"):
                    self.assertEqual(set(verdicts.values()), {"approve", "request_changes"})
                    self.assertEqual(snapshot.review_round, 2)
                if name == "timeout":
                    self.assertTrue(
                        any(
                            event.node == missing and event.payload.code == "timeout"
                            for event in events
                        )
                    )
                if name == "invalid_slot_ref":
                    self.assertEqual(
                        sum(
                            event.node == missing and event.payload.action == "schema_repair"
                            for event in events
                        ),
                        2,
                    )
                    self.assertTrue(
                        any(
                            event.node == missing and event.payload.code == "invalid_data"
                            for event in events
                        )
                    )
                    self.assertNotIn("missing-slot", snapshot.model_dump_json())
                if name == "unresolved_high":
                    nodes = ("validate", "review", "revise", "finish")
                    self.assertEqual(
                        [
                            (event.node, event.payload.round)
                            for event in events
                            if event.node in nodes
                        ],
                        [
                            ("validate", 1),
                            ("review", 1),
                            ("revise", 2),
                            ("validate", 2),
                            ("review", 2),
                            ("finish", 2),
                        ],
                    )
                    for review_round in (1, 2):
                        self.assertEqual(
                            {
                                e.node
                                for e in events
                                if e.event_type == "review_finding"
                                and e.payload.round == review_round
                            },
                            set(REVIEWER_NAMES),
                        )
                    self.assertEqual(events[-1].node, "persist_itinerary")
                    trace = evidence.export(case_id, fixture["fixture_version"])
                    self.assertEqual(len(trace), len(events))
                    for event in trace:
                        self.assertEqual(
                            set(event),
                            {
                                "case_id",
                                "fixture_version",
                                "schema_version",
                                "synthetic",
                                "event_id",
                                "parent_event_id",
                                "run_id",
                                "trip_id",
                                "destination_id",
                                "event_type",
                                "node",
                                "timestamp",
                                "duration_ms",
                                "status",
                                "code",
                            },
                        )
                        self.assertGreaterEqual(event["duration_ms"], 0)
                reviewer_errors = {
                    event.node: event.payload.code
                    for event in events
                    if event.node == missing
                    and event.payload.action == "review"
                    and event.payload.code
                }
                api_results.append(
                    {
                        "scenario": name,
                        "case_id": case_id,
                        "http_status": 200,
                        "review_round": snapshot.review_round,
                        "verdicts": verdicts,
                        "missing_reviewers": list(snapshot.missing_reviewers),
                        "reviewer_errors": reviewer_errors,
                        "schema_repairs": sum(
                            event.payload.action == "schema_repair" for event in events
                        ),
                        "has_high_findings": snapshot.has_high_findings,
                        "run_id": str(events[0].run_id),
                    }
                )

        self.assertEqual(len(api_results), len(api_scenarios))
        return {
            "synthetic": True,
            "fixture_version": fixture["fixture_version"],
            "provider": "controlled",
            "model": MODEL,
            "summary": summary,
            "cases": rows,
            "api_scenarios": api_results,
        }, trace

    async def test_controlled_eval_and_http_evidence(self):
        _, trace = await self.collect_controlled_evidence()
        published = [
            json.loads(line)
            for line in (ROOT / "docs/traces/PS3.1.3-uc06-controlled.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
        ]
        report = json.loads(
            (ROOT / "docs/reports/PS3.1.3-uc06-evidence.json").read_text(encoding="utf-8")
        )
        scenario = next(
            item for item in report["api_scenarios"] if item["scenario"] == "unresolved_high"
        )
        self.assertTrue(published)
        for event in published:
            self.assertEqual(set(event), set(trace[0]))
            self.assertEqual(event["run_id"], scenario["run_id"])
            self.assertEqual(event["case_id"], scenario["case_id"])
            self.assertEqual(event["fixture_version"], report["fixture_version"])
            self.assertGreaterEqual(event["duration_ms"], 0)
        nodes = {"validate", "review", "revise", "finish", "persist_itinerary"}
        self.assertEqual(
            [event["node"] for event in published if event["node"] in nodes],
            [event["node"] for event in trace if event["node"] in nodes],
        )
