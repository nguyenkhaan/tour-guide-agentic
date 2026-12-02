"""Offline workflow evidence: production emits every event; only boundaries are fake."""

import json
import unittest
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import HTTPException
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import StructuredTool
from sqlalchemy.sql.dml import Update

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.memory.tools import MemoryToolSet
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.retrieve_knowledge.contract import (
    KnowledgeFilters,
    RetrieveKnowledgeArguments,
    RetrieveKnowledgeOutput,
)
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.evidence import ExecutionEvidence
from src.agentic.workflows.narration.graph import CitationVerdict, NarrationDraft, NarrationGraph
from src.agentic.workflows.planning.contract import PlannerDraft
from src.agentic.workflows.planning.graph import build_planner_agent
from src.agentic.workflows.planning.review_adapter import PlannerReviewAdapter
from src.agentic.workflows.planning_review.graph import create_planning_review_agent
from src.agentic.workflows.review.graph import (
    LangChainReviewerGenerator,
    ReviewAgent,
    ReviewRequest,
)
from src.agentic.workflows.trip.contract import TripWorkflowDeps
from src.agentic.workflows.trip.graph import create_trip_workflow
from src.agentic.workflows.trip.nodes.checkpoint import save_checkpoint
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.trip_states import TripStateModel
from src.modules.booking.booking_dto import CancelBookingRequest, ConfirmBookingRequest
from src.modules.booking.booking_service import BookingService
from src.modules.memory.memory_service import MemoryService, MemoryWriteReceipts
from src.modules.memory_proposal.memory_proposal_service import (
    MemoryProposalService,
    MemoryProposalStore,
)
from src.modules.trip.trip_service import TripService
from src.modules.trip_profile.trip_profile_service import TripProfileService
from src.services.destination_registry import DestinationRegistry
from src.shared.memory_dto import (
    ConfirmMemoryProposalRequest,
    CreateMemoryProposalRequest,
    CreateMemoryRequest,
)
from src.shared.trip_state_dto import TripState
from tests.test_intake_agent import complete_extraction
from tests.test_memory_api import MemorySession
from tests.test_memory_dtos import content
from tests.test_narration import hit_fixture
from tests.test_planner_graph import _draft, _profile, _stop, _Travel, _Weather
from tests.test_trip_workflow_graph import FakeCheckpointStore, saved_decision

DESTINATIONS = ("da-lat", "nha-trang")
PRIVATE_MARKER = "SYNTHETIC_PRIVATE_WORKFLOW_CONTENT"
PRIVATE_EMAIL = "synthetic-traveller@example.invalid"
PRIVATE_COORDINATES = "11.123456, 108.123456"
OBSERVED_TRACES = {}


class BoundaryModel:
    def __init__(self, outputs):
        self.outputs = iter(outputs)
        self.calls = []

    def structured(self, schema):
        async def invoke(messages):
            self.calls.append(messages)
            output = next(self.outputs)
            if isinstance(output, Exception):
                raise output
            return output

        return RunnableLambda(invoke)


class BookingSession:
    """SQL boundary double; no claim about PostgreSQL approval/CAS enforcement."""

    def __init__(self, trip):
        self.trip = trip
        self.trace_rows = []
        self.commit = AsyncMock()
        self.rollback = AsyncMock()

    @asynccontextmanager
    async def begin_nested(self):
        yield

    async def scalar(self, statement):
        return self.trip

    async def execute(self, statement, parameters=None, **kwargs):
        if isinstance(statement, Update):
            if statement.table.name == "trip_states":
                self.trip.state_json = statement.compile().params["state_json"]
                self.trip.version += 1
            result = self.trip
        else:
            self.trace_rows.append(parameters)
            result = parameters["event_id"]
        return SimpleNamespace(scalar_one_or_none=lambda: result)


class ReviewerModel:
    def __init__(self, timeout):
        self.timeout = timeout

    def structured(self, schema):
        async def invoke(messages):
            prompt = json.loads(messages[1].content)
            reviewer = prompt["reviewer"]
            if reviewer == self.timeout:
                raise TimeoutError()
            findings = [
                {
                    "slot_ref": item["slot_ref"],
                    "rule": item["rule"],
                    "severity": "high" if item["high"] else "medium",
                    "message": PRIVATE_MARKER,
                    "suggestion": "Verify source evidence.",
                }
                for item in prompt["verified_facts"].get("required_fact_findings", [])
            ]
            return schema.model_validate(
                {
                    "reviewer": reviewer,
                    "verdict": "request_changes" if findings else "approve",
                    "findings": findings,
                }
            )

        return RunnableLambda(invoke)


class TraceWorkflowEvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_uc06_two_rounds_record_validation_revision_and_each_reviewer(self):
        for destination in DESTINATIONS:
            destinations = DestinationRegistry()
            pois = destinations.list_pois(destination)
            unknown = next(
                p
                for p in pois
                if p["ticket_price_vnd"] is None and p["category"] != "accommodation"
            )
            verified = min(
                (
                    p
                    for p in pois
                    if p["ticket_price_vnd"] is not None and p["category"] != "accommodation"
                ),
                key=lambda p: p["ticket_price_vnd"],
            )
            drafts = BoundaryModel(
                [
                    _draft([_stop(unknown["poi_id"], (9, 0), (10, 0))]),
                    _draft([_stop(verified["poi_id"], (9, 0), (10, 0))]),
                ]
            )

            class Model:
                def structured(self, schema):
                    return (
                        drafts.structured(schema)
                        if schema is PlannerDraft
                        else ReviewerModel(None).structured(schema)
                    )

            runtime, events = self.runtime(destination, Model())
            tools = AgentToolRegistry(
                destinations, PoiSearchTool(destinations), _Weather(), travel=_Travel()
            )
            planner = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
            profile = _profile().model_copy(
                update={"destination_id": destination, "end_date": _profile().start_date}
            )
            initial = await planner.plan(profile, trip_id=runtime.context.trip_id)
            adapter = PlannerReviewAdapter(planner, profile, runtime.context.trip_id)
            draft = adapter.initial(initial)
            reviewer = ReviewAgent(LangChainReviewerGenerator(runtime, tools), runtime)
            with patch(
                "src.agentic.workflows.planning_review.graph.create_review_agent",
                return_value=reviewer,
            ):
                result = await create_planning_review_agent(runtime, adapter).coordinate(draft)
            self.assertEqual(result.review_rounds_completed, 2)
            self.assertFalse(result.requires_user_attention)
            self.assertEqual(result.draft.itinerary.days[0].slots[0].poi_id, verified["poi_id"])
            requirements = [
                ("review_finding", name, {"round": round_number})
                for round_number in (1, 2)
                for name in ("local_expert", "budget_checker", "safety_reviewer")
            ] + [
                ("validator_run", "validate", {"round": 1}),
                ("workflow_step", "revise", {"round": 2}),
                ("validator_run", "validate", {"round": 2}),
                ("workflow_step", "finish", {"round": 2}),
            ]
            self.assert_evidence(runtime, events, {"review_finding", "model_call", "validator_run"})
            self.check_execution(runtime, events, requirements, "UC06-convergence")

    def check_execution(
        self, runtime, events, requirements, label=None, expected="complete", actual=None
    ):
        evidence = ExecutionEvidence(runtime.context)
        evidence.kind = "workflow_fixture"
        evidence.events.extend(events)
        for event_type, node, payload in requirements:
            evidence.require(event_type, node, **payload)
        actual = actual or {"destination_id": runtime.context.destination_id}
        result = evidence.validate(actual)
        self.assertEqual(result["status"], expected, result["errors"])
        for event_type, node, metadata in requirements:
            missing = next(
                e
                for e in events
                if e.event_type == event_type
                and e.node == node
                and all(getattr(e.payload, key) == value for key, value in metadata.items())
            )
            evidence.events = [e for e in events if e.event_id != missing.event_id]
            negative = evidence.validate(actual)
            self.assertEqual(negative["status"], "incomplete")
            self.assertIn(f"missing_event:{event_type}:{node}", negative["errors"])
        evidence.events = list(events)
        if label:
            OBSERVED_TRACES[f"PS3.1.6-{label}-{runtime.context.destination_id}.jsonl"] = (
                evidence.export(
                    f"ps3.1.6-{label.lower()}-{runtime.context.destination_id}",
                    "workflow-boundaries-v1",
                )
            )
        return result

    def runtime(self, destination, model=None):
        context = AuthenticatedRunContext(
            user_id="synthetic-workflow-owner", trip_id=uuid4(), destination_id=destination
        )
        events = []

        async def sink(event):
            events.append(event)

        return AgentRuntime(
            context, model or BoundaryModel([]), TraceRecorder(context, sink), "test", "test-model"
        ), events

    def assert_evidence(self, runtime, events, required):
        self.assertTrue(events)
        self.assertLessEqual(set(required), {event.event_type for event in events})
        ids = {event.event_id for event in events}
        self.assertEqual(len(ids), len(events))
        for event in events:
            self.assertEqual(event.run_id, runtime.context.run_id)
            self.assertEqual(event.trip_id, runtime.context.trip_id)
            self.assertEqual(event.user_id, runtime.context.user_id)
            self.assertEqual(event.destination_id, runtime.context.destination_id)
            self.assertGreaterEqual(event.payload.duration_ms, 0)
            self.assertIsNotNone(event.timestamp.tzinfo)
            if event.parent_event_id is not None:
                self.assertIn(event.parent_event_id, ids)
            if event.event_type == "model_call":
                self.assertTrue(event.payload.model_config_version)
                self.assertEqual(event.payload.token_source, "unavailable")
                self.assertIsNone(event.payload.input_tokens)
                self.assertIsNone(event.payload.output_tokens)
        serialized = "\n".join(event.model_dump_json() for event in events)
        for private in (PRIVATE_MARKER, PRIVATE_EMAIL, PRIVATE_COORDINATES):
            self.assertNotIn(private, serialized)
        for destination in DESTINATIONS:
            if destination != runtime.context.destination_id:
                self.assertNotIn(destination + ":", serialized)

    async def test_uc01_service_routes_and_validates_both_destinations(self):
        for destination in DESTINATIONS:
            for route in ("plan", "ask_user", "unsupported"):
                with self.subTest(destination=destination, route=route):
                    extraction = complete_extraction(destination_id=destination)
                    if route == "ask_user":
                        extraction = extraction.model_copy(update={"start_date": None})
                    elif route == "unsupported":
                        extraction = extraction.model_copy(
                            update={"destination_id": None, "requested_destination": "Bangkok"}
                        )
                    model = BoundaryModel([extraction])
                    runtime, _ = self.runtime(
                        None if route == "unsupported" else destination, model
                    )

                    def runtime_factory(*, context, session, trace_sink):
                        return replace(runtime, trace=TraceRecorder(context, trace_sink))

                    with patch(
                        "src.modules.trip_profile.trip_profile_service.create_agent_runtime",
                        side_effect=runtime_factory,
                    ):
                        profile, questions, events = await TripProfileService(AsyncMock())._intake(
                            runtime.context,
                            f"{PRIVATE_MARKER} {PRIVATE_EMAIL} {PRIVATE_COORDINATES}",
                        )
                    self.assertEqual(profile.route, route)
                    self.assertLessEqual(len(questions), 3)
                    self.assert_evidence(
                        runtime, events, {"workflow_step", "validator_run", "model_call"}
                    )
                    decision = next(e for e in events if e.node == "route_profile")
                    self.assertEqual(decision.payload.decision, route)
                    self.check_execution(
                        runtime,
                        events,
                        [
                            ("model_call", "extract_profile", {}),
                            ("validator_run", "schema_validation", {"rule": "trip_profile_schema"}),
                            ("workflow_step", "route_profile", {"decision": route}),
                        ],
                        "UC01" if route == "plan" else None,
                        actual={"destination_id": profile.destination_id, "route": profile.route},
                    )
                    for private in (PRIVATE_EMAIL, PRIVATE_COORDINATES):
                        self.assertNotIn(private, str(model.calls))

    async def test_uc02_real_planner_repairs_with_correlated_tool_skill_validator_events(self):
        for destination in DESTINATIONS:
            with self.subTest(destination=destination):
                first = f"{destination}:poi:001"
                second = f"{destination}:poi:003"
                bad = _draft([_stop(first, (9, 0), (11, 0)), _stop(second, (10, 0), (12, 0))])
                good = _draft([_stop(first, (9, 0), (10, 0)), _stop(second, (11, 0), (12, 0))])
                runtime, events = self.runtime(destination, BoundaryModel([bad, good, good, good]))
                destinations = DestinationRegistry()
                tools = AgentToolRegistry(
                    destinations, PoiSearchTool(destinations), _Weather(), travel=_Travel()
                )
                agent = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
                profile = _profile().model_copy(
                    update={"destination_id": destination, "end_date": _profile().start_date}
                )
                result = await agent.plan(profile, trip_id=runtime.context.trip_id)
                self.assertGreaterEqual(result.planner_rounds, 2)
                self.assertLessEqual(result.planner_rounds, 4)
                self.assertNotEqual(result.validation.status, "invalid")
                self.assert_evidence(
                    runtime, events, {"skill_call", "tool_call", "model_call", "validator_run"}
                )
                validations = [e for e in events if e.event_type == "validator_run"]
                self.assertEqual(len(validations), result.planner_rounds)
                self.assertIn("slot_overlap", validations[0].payload.violation_refs)
                self.assertEqual(
                    [e.payload.round for e in validations],
                    list(range(1, result.planner_rounds + 1)),
                )
                self.check_execution(
                    runtime,
                    events,
                    [
                        (
                            "validator_run",
                            "validate_draft",
                            {
                                "operation": "itinerary_validator",
                                "status": "error",
                                "code": "invalid_data",
                                "round": 1,
                            },
                        ),
                        ("model_call", "draft_itinerary", {"round": 2}),
                        (
                            "validator_run",
                            "validate_draft",
                            {"round": result.planner_rounds, "status": "success"},
                        ),
                    ],
                    "UC02-repair",
                )
                skill_ids = {e.event_id for e in events if e.event_type == "skill_call"}
                tool_events = [e for e in events if e.event_type == "tool_call"]
                self.assertTrue(tool_events)
                for event in tool_events:
                    self.assertIn(event.parent_event_id, skill_ids)
                    self.assertEqual(event.payload.permission, "read")
                    self.assertIsNotNone(event.payload.arguments_redacted)
                    self.assertIsNotNone(event.payload.result_summary)
                self.assertTrue(
                    all(
                        s.poi_id.startswith(destination + ":")
                        for d in result.itinerary.days
                        for s in d.slots
                    )
                )
                runtime, events = self.runtime(destination, BoundaryModel([good]))
                result = await build_planner_agent(
                    runtime, tools, SkillRegistry(), destinations
                ).plan(profile, trip_id=runtime.context.trip_id)
                self.assertNotEqual(result.validation.status, "invalid")
                self.check_execution(
                    runtime,
                    events,
                    [
                        ("model_call", "draft_itinerary", {}),
                        ("skill_call", "gather_facts", {"skill_name": "itinerary-planning"}),
                        ("tool_call", "gather_facts", {"tool_name": "get_weather_forecast"}),
                        ("validator_run", "validate_draft", {"operation": "itinerary_validator"}),
                    ],
                    "UC02",
                )

    async def test_uc03_citations_and_empty_or_foreign_evidence_are_conditional(self):
        for destination in DESTINATIONS:
            for evidence_kind in ("local", "empty", "foreign"):
                with self.subTest(destination=destination, evidence=evidence_kind):
                    hit = hit_fixture().model_copy(
                        update={
                            "destination_id": destination,
                            "poi_id": f"{destination}:poi:002",
                            "chunk_id": f"{destination}:chunk:synthetic-evidence",
                            "doc_id": f"{destination}:doc:synthetic-evidence",
                            "text": "Synthetic public evidence.",
                        }
                    )
                    hits = (hit,) if evidence_kind != "empty" else ()
                    if evidence_kind == "foreign":
                        hits = (
                            hit.model_copy(
                                update={
                                    "destination_id": next(
                                        d for d in DESTINATIONS if d != destination
                                    )
                                }
                            ),
                        )
                    model = BoundaryModel(
                        [
                            NarrationDraft(
                                language="en",
                                answer=[
                                    {
                                        "text": "Synthetic public evidence.",
                                        "chunk_ids": [hit.chunk_id],
                                    }
                                ],
                                insufficient_evidence=False,
                            ),
                            CitationVerdict(supported=[True]),
                        ]
                    )
                    runtime, events = self.runtime(destination, model)

                    async def retrieve(query, poi_id=None):
                        return RetrieveKnowledgeOutput(
                            filters=KnowledgeFilters(destination_id=destination, poi_id=poi_id),
                            status="ok" if hits else "no_evidence",
                            retryable=False,
                            hits=hits,
                        )

                    retrieval = StructuredTool.from_function(
                        coroutine=retrieve,
                        name="retrieve_knowledge",
                        description="Synthetic retrieval boundary",
                        args_schema=RetrieveKnowledgeArguments,
                    )
                    result = await NarrationGraph(runtime, retrieval, DestinationRegistry()).run(
                        f"What is recorded? {PRIVATE_EMAIL} {PRIVATE_COORDINATES}",
                        hit.poi_id,
                        "en",
                        "short",
                    )
                    self.assert_evidence(runtime, events, {"tool_call"})
                    if evidence_kind == "local":
                        self.assertEqual(result.status, "completed")
                        self.assertEqual(result.citations[0].chunk_id, hit.chunk_id)
                        self.assert_evidence(runtime, events, {"model_call", "validator_run"})
                        check = next(e for e in events if e.event_type == "validator_run")
                        self.assertEqual(len(check.payload.citation_refs), 1)
                        self.assertTrue(check.payload.citation_refs[0].startswith("ref:"))
                        self.assertNotIn(hit.chunk_id, check.payload.citation_refs)
                        self.check_execution(
                            runtime,
                            events,
                            [
                                (
                                    "tool_call",
                                    "narration_retrieve",
                                    {
                                        "tool_name": "retrieve_knowledge",
                                        "permission": "read",
                                        "result_summary": {"status": "success", "item_count": 1},
                                    },
                                ),
                                (
                                    "validator_run",
                                    "narration_check",
                                    {"rule": "narration_citations"},
                                ),
                            ],
                            "UC03",
                        )
                    else:
                        self.assertTrue(result.insufficient_evidence)
                        self.assertEqual(result.citations, ())
                        self.assertEqual(model.calls, [])
                        self.assertFalse(any(e.event_type == "model_call" for e in events))

    async def test_uc04_checkpoint_resume_preserves_pending_without_claiming_incident_success(self):
        for destination in DESTINATIONS:
            with self.subTest(destination=destination):
                runtime, events = self.runtime(destination)
                store = FakeCheckpointStore()
                deps = TripWorkflowDeps(
                    context=runtime.context, trace=runtime.trace, checkpoint=store
                )
                state = TripState(
                    pending_decision=saved_decision(), completed_slot_ids=["synthetic-completed"]
                )
                before = state.model_dump(mode="json")
                version = await save_checkpoint(
                    deps, state, expected_version=3, node="resume", reason="awaiting_user"
                )
                persisted = TripState.model_validate_json(store.calls[-1][0].model_dump_json())
                self.assertEqual(persisted.last_checkpoint.state_version, version)
                for _ in range(2):
                    result = await create_trip_workflow(deps).run(
                        "resume",
                        trip_state=persisted,
                        state_version=version,
                        destination_id=destination,
                    )
                    self.assertEqual(result.status, "awaiting_user")
                    self.assertEqual(result.pending_decision, state.pending_decision)
                self.assertEqual(state.model_dump(mode="json"), before)
                self.assertEqual(len(store.calls), 1)
                self.assert_evidence(runtime, events, {"checkpoint", "workflow_step"})
                checkpoint = next(e for e in events if e.event_type == "checkpoint")
                self.assertEqual(checkpoint.payload.state_version, version)
                self.assertTrue(checkpoint.payload.checkpoint_ref)
                self.check_execution(
                    runtime,
                    events,
                    [
                        ("checkpoint", "resume", {"state_version": version}),
                        ("workflow_step", "resume", {}),
                        ("workflow_step", "resume", {}),
                    ],
                    "UC04",
                )
                self.assertNotIn(
                    state.pending_decision.decision_id, "".join(e.model_dump_json() for e in events)
                )

    async def test_central_unimplemented_commands_fail_explicitly(self):
        for destination in DESTINATIONS:
            for command in ("incident", "narrate", "approval"):
                with self.subTest(destination=destination, command=command):
                    runtime, events = self.runtime(destination)
                    result = await create_trip_workflow(
                        TripWorkflowDeps(runtime.context, runtime.trace)
                    ).run(command, destination_id=destination)
                    self.assertEqual(result.status, "failed")
                    self.assertEqual(result.error.code, "unavailable")
                    self.assert_evidence(runtime, events, {"workflow_step"})
                    failure = next(e for e in events if e.node == command)
                    self.assertEqual(failure.payload.status, "unavailable")
                    self.assertEqual(failure.payload.code, "unavailable")

    async def test_uc06_three_reviewers_and_timeout_have_distinct_evidence(self):
        for destination in DESTINATIONS:
            for timeout in (None, "budget_checker"):
                with self.subTest(destination=destination, timeout=timeout):
                    runtime, events = self.runtime(destination, ReviewerModel(timeout))
                    destinations = DestinationRegistry()

                    async def unavailable_weather(request):
                        raise ToolError("unavailable", "get_weather_forecast", True)

                    tools = AgentToolRegistry(
                        destinations, PoiSearchTool(destinations), unavailable_weather
                    )
                    agent = ReviewAgent(LangChainReviewerGenerator(runtime, tools), runtime)
                    result = await agent.review(
                        ReviewRequest(
                            destination_id=destination,
                            itinerary={
                                "destination_id": destination,
                                "days": [
                                    {
                                        "date": "2026-12-20",
                                        "slots": [
                                            {
                                                "slot_id": "slot-1",
                                                "note": PRIVATE_MARKER,
                                                "poi_id": f"{destination}:poi:002",
                                                "destination_id": destination,
                                                "cost_vnd": None,
                                            }
                                        ],
                                    }
                                ],
                            },
                            verified_facts={"travelers": {"mobility_requires_confirmation": True}},
                            review_round=1,
                        )
                    )
                    self.assert_evidence(
                        runtime, events, {"tool_call", "model_call", "review_finding"}
                    )
                    findings = [e for e in events if e.event_type == "review_finding"]
                    expected = {"local_expert", "budget_checker", "safety_reviewer"} - (
                        {timeout} if timeout else set()
                    )
                    self.assertEqual({e.node for e in findings}, expected)
                    self.assertTrue(all(e.payload.round == 1 for e in findings))
                    safety = next(e for e in findings if e.node == "safety_reviewer")
                    self.assertEqual(safety.payload.violation_refs, ("slot-1",))
                    self.assertEqual(safety.payload.rule, "mobility_unverified")
                    self.assertEqual(safety.payload.decision, "request_changes")
                    self.assertEqual(result.missing_reviewers, (timeout,) if timeout else ())
                    requirements = [
                        ("review_finding", reviewer, {"round": 1}) for reviewer in sorted(expected)
                    ]
                    if timeout:
                        requirements.append(("workflow_step", timeout, {"code": "timeout"}))
                    self.check_execution(
                        runtime, events, requirements, "UC06" if timeout is None else None
                    )
                    if timeout:
                        failure = next(
                            e
                            for e in events
                            if e.event_type == "workflow_step"
                            and e.node == timeout
                            and e.payload.status != "success"
                        )
                        self.assertEqual(failure.payload.code, "timeout")

    async def test_uc07_confirmed_write_is_read_by_next_trip_without_private_trace(self):
        for destination in DESTINATIONS:
            runtime, _ = self.runtime(destination)
            now = datetime.now(UTC)
            db = MemorySession()
            memory = MemoryService(db, receipts=MemoryWriteReceipts())
            proposals = MemoryProposalService(memory, store=MemoryProposalStore())
            user = AuthenticatedUser(
                runtime.context.user_id, "user", "synthetic-session", now + timedelta(minutes=10)
            )
            db.trips.append(
                TripStateModel(
                    trip_id=runtime.context.trip_id,
                    user_id=user.user_id,
                    destination_id=destination,
                    status="draft",
                    version=1,
                    state_json={
                        "profile": _profile()
                        .model_copy(update={"destination_id": destination})
                        .model_dump(mode="json")
                    },
                    expires_at=now + timedelta(days=1),
                    deleted_at=None,
                )
            )
            proposed = await proposals.propose(
                user.user_id,
                user.jti,
                CreateMemoryProposalRequest(
                    statement="Tôi thích lịch trình nhẹ nhàng",
                    trip_id=runtime.context.trip_id,
                ),
            )
            proposal = proposed.proposals[0]
            bound = await MemoryToolSet.for_user_confirmation(
                proposals, user, proposal.proposal_id, ConfirmMemoryProposalRequest()
            )
            destinations = DestinationRegistry()
            registry = AgentToolRegistry(
                destinations, PoiSearchTool(destinations), _Weather(), session=db, memory=bound
            )
            for action in ("memory_write", "memory_read"):
                events = []

                async def sink(event):
                    events.append(event)

                context = (
                    bound.confirmation_context
                    if action == "memory_write"
                    else bound.confirmation_context.model_copy(
                        update={"trip_id": uuid4(), "run_id": uuid4()}
                    )
                )
                current = replace(runtime, context=context, trace=TraceRecorder(context, sink))
                result = await registry.invoke(
                    action, {}, context=context, trace=current.trace, node=action
                )
                if action == "memory_read":
                    self.assertEqual(result.pace_default, "relaxed")
                    self.assertEqual(result.active_memory_count, 1)
                    self.assertNotEqual(context.trip_id, bound.confirmation_context.trip_id)
                self.assert_evidence(current, events, {"tool_call"})
                self.check_execution(
                    current,
                    events,
                    [
                        (
                            "tool_call",
                            action,
                            {
                                "tool_name": action,
                                "permission": "write" if action == "memory_write" else "read",
                            },
                        )
                    ],
                    "UC07-write" if action == "memory_write" else "UC07-next-trip",
                )
                serialized = "".join(event.model_dump_json() for event in events)
                for private in (
                    str(proposal.proposal_id),
                    user.jti,
                    "Tôi thích lịch trình nhẹ nhàng",
                ):
                    self.assertNotIn(private, serialized)

    async def test_uc07_real_memory_read_filters_owner_destination_expiry_and_hides_content(self):
        db = MemorySession()
        memory = MemoryService(db, receipts=MemoryWriteReceipts())
        for destination in DESTINATIONS:
            await memory.create(
                "synthetic-workflow-owner",
                CreateMemoryRequest.model_validate(
                    {
                        **content(),
                        "scope": "destination",
                        "destination_id": destination,
                    }
                ),
                str(uuid4()),
            )
        await memory.create(
            "synthetic-other-owner", CreateMemoryRequest.model_validate(content()), str(uuid4())
        )
        for destination in DESTINATIONS:
            await memory.create(
                "synthetic-workflow-owner",
                CreateMemoryRequest.model_validate(
                    {
                        **content("mobility"),
                        "scope": "destination",
                        "destination_id": destination,
                        "source": PRIVATE_MARKER,
                        "consent_to_sensitive_storage": True,
                    }
                ),
                str(uuid4()),
            )
        for destination in DESTINATIONS:
            with self.subTest(destination=destination):
                runtime, events = self.runtime(destination)
                destinations = DestinationRegistry()
                registry = AgentToolRegistry(
                    destinations,
                    PoiSearchTool(destinations),
                    _Weather(),
                    memory=MemoryToolSet(memory),
                )
                result = await registry.invoke(
                    "memory_read",
                    {},
                    context=runtime.context,
                    trace=runtime.trace,
                    node="memory_read",
                )
                self.assertEqual(result.active_memory_count, 2)
                self.assertEqual(result.pace_default, "relaxed")
                self.assertTrue(result.has_private_constraints)
                self.check_execution(
                    runtime,
                    events,
                    [
                        (
                            "tool_call",
                            "memory_read",
                            {"tool_name": "memory_read", "permission": "read"},
                        ),
                    ],
                    "UC07",
                )
                reviewer = runtime.context.model_copy(update={"actor": "safety_reviewer"})
                with self.assertRaises(ToolError) as caught:
                    await registry.invoke(
                        "memory_write",
                        {},
                        context=reviewer,
                        trace=runtime.trace,
                        node="safety_reviewer",
                    )
                self.assertEqual(caught.exception.code, "permission_denied")
                self.assert_evidence(runtime, events, {"tool_call", "guardrail"})
                for row in db.memories:
                    if row.user_id == runtime.context.user_id and row.destination_id == destination:
                        row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
                expired = await registry.invoke(
                    "memory_read",
                    {},
                    context=runtime.context,
                    trace=runtime.trace,
                    node="memory_read",
                )
                self.assertEqual(expired.active_memory_count, 0)

    async def test_booking_confirm_cancel_emit_private_safe_approval_events_to_database_sink(self):
        for destination in DESTINATIONS:
            with self.subTest(destination=destination):
                trip_id, confirm_approval, cancel_approval = uuid4(), uuid4(), uuid4()
                service = BookingService()
                option = service.gateway.search_availability(destination)[0]
                hold = {
                    "hold_id": "hold:synthetic-evidence",
                    "option_id": option.option_id,
                    "price_vnd": option.price_vnd,
                    "expires_at": (datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
                    "idempotency_key": "synthetic-hold",
                }
                trip = SimpleNamespace(
                    trip_id=trip_id,
                    destination_id=destination,
                    version=1,
                    state_json=TripState(
                        booking_holds=[hold],
                        booking_approvals={
                            str(confirm_approval): option.price_vnd,
                            str(cancel_approval): option.price_vnd,
                        },
                    ).model_dump(mode="json"),
                )
                db = BookingSession(trip)
                service = BookingService(db, TripService(db))
                with self.assertRaises(HTTPException) as rejected:
                    await service.confirm_booking(
                        "synthetic-workflow-owner",
                        trip_id,
                        ConfirmBookingRequest(
                            hold_id=hold["hold_id"],
                            approval_id=uuid4(),
                            idempotency_key="synthetic-rejected",
                        ),
                    )
                self.assertEqual(rejected.exception.status_code, 409)
                self.assertEqual(len(db.trace_rows), 1)
                denied = db.trace_rows.pop()
                self.assertEqual(denied["event_type"], "guardrail")
                self.assertEqual(denied["destination_id"], destination)
                self.assertEqual(denied["user_id"], "synthetic-workflow-owner")
                self.assertEqual(denied["trip_id"], str(trip_id))
                payload = json.loads(denied["payload"])
                self.assertEqual(payload["decision"], "denied")
                self.assertEqual(payload["code"], "approval_required")
                self.assertEqual(payload["action"], "confirm")
                self.assertEqual(TripState.model_validate(trip.state_json).bookings, [])
                observed = []

                def capture_sink(session, owner):
                    sink = DatabaseTraceSink(session, owner)

                    async def capture(event):
                        observed.append(event)
                        await sink(event)

                    return capture

                with patch(
                    "src.modules.booking.booking_service.DatabaseTraceSink",
                    side_effect=capture_sink,
                ):
                    confirmed = await service.confirm_booking(
                        "synthetic-workflow-owner",
                        trip_id,
                        ConfirmBookingRequest(
                            hold_id=hold["hold_id"],
                            approval_id=confirm_approval,
                            idempotency_key="synthetic-confirm",
                        ),
                    )
                    with self.assertRaises(HTTPException) as rejected_cancel:
                        await service.cancel_booking(
                            "synthetic-workflow-owner",
                            trip_id,
                            CancelBookingRequest(
                                booking_id=confirmed.booking_id,
                                approval_id=uuid4(),
                                idempotency_key="synthetic-rejected-cancel",
                            ),
                        )
                    self.assertEqual(rejected_cancel.exception.status_code, 409)
                    denied_cancel = observed.pop()
                    self.assertEqual(denied_cancel.event_type, "guardrail")
                    self.assertEqual(denied_cancel.payload.decision, "denied")
                    self.assertEqual(denied_cancel.payload.code, "approval_required")
                    self.assertEqual(denied_cancel.payload.action, "cancel")
                    db.trace_rows.pop()
                    self.assertEqual(
                        TripState.model_validate(trip.state_json).bookings[0]["status"], "confirmed"
                    )
                    cancelled = await service.cancel_booking(
                        "synthetic-workflow-owner",
                        trip_id,
                        CancelBookingRequest(
                            booking_id=confirmed.booking_id,
                            approval_id=cancel_approval,
                            idempotency_key="synthetic-cancel",
                        ),
                    )
                self.assertEqual(len(observed), 2)
                for event, action in zip(observed, ("confirmed", "cancelled"), strict=True):
                    context = AuthenticatedRunContext(
                        user_id="synthetic-workflow-owner",
                        trip_id=trip_id,
                        destination_id=destination,
                        run_id=event.run_id,
                    )
                    runtime = SimpleNamespace(context=context)
                    self.assert_evidence(runtime, [event], {"approval_decision"})
                    self.check_execution(
                        runtime,
                        [event],
                        [("approval_decision", "approval", {"action": action})],
                        f"BOOKING-{action}",
                    )
                self.assertEqual((confirmed.status, cancelled.status), ("confirmed", "cancelled"))
                self.assertEqual(
                    TripState.model_validate(trip.state_json).bookings[0]["status"], "cancelled"
                )
                self.assertEqual(len(db.trace_rows), 2)
                for row, action in zip(db.trace_rows, ("confirmed", "cancelled"), strict=True):
                    self.assertTrue(row["run_id"])
                    self.assertEqual(row["event_type"], "approval_decision")
                    self.assertEqual(row["trip_id"], str(trip_id))
                    self.assertEqual(row["destination_id"], destination)
                    self.assertEqual(row["user_id"], "synthetic-workflow-owner")
                    payload = json.loads(row["payload"])
                    self.assertEqual(payload["action"], action)
                    self.assertEqual(payload["rule"], "mock_booking")
                    for private in (str(confirm_approval), str(cancel_approval), hold["hold_id"]):
                        self.assertNotIn(private, row["payload"])


if __name__ == "__main__":
    unittest.main()
