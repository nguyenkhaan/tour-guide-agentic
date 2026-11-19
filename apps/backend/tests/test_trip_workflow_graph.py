# Kiểm tra graph điều phối trip bằng generator, checkpoint store và trace sink giả.
import unittest
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.intake.contract import (
    ModelResult,
    TripProfileExtraction,
    TripProfilePromptInput,
)
from src.agentic.workflows.intake.graph import IntakeAgent
from src.agentic.workflows.intake.nodes.validate_profile import build_trip_profile
from src.agentic.workflows.planning.contract import PlanningResult
from src.agentic.workflows.trip.contract import IntakeInput, TripWorkflowDeps
from src.agentic.workflows.trip.graph import create_trip_workflow
from src.agentic.workflows.trip.nodes.checkpoint import save_checkpoint, save_checkpoint_update
from src.shared.itinerary_dto import ItineraryDTO, ValidationResult, ValidationSummary
from src.shared.trip_profile_dto import TripProfile
from src.shared.trip_state_dto import CheckpointReason, PendingDecision, TripState


class FakeTripProfileGenerator:
    def __init__(self, responses: list[TripProfileExtraction | ToolError]) -> None:
        self._responses = list(responses)
        self.inputs: list[TripProfilePromptInput] = []

    async def generate_trip_profile(self, prompt_input: TripProfilePromptInput):
        self.inputs.append(prompt_input)
        response = self._responses.pop(0)
        if isinstance(response, ToolError):
            raise response
        return ModelResult(response, None, None, None, "unavailable")


class FakeCheckpointStore:
    def __init__(self, error: ToolError | None = None) -> None:
        self.error = error
        self.calls: list[tuple[TripState, int, str, CheckpointReason]] = []

    async def save(
        self,
        trip_state: TripState,
        *,
        expected_version: int,
        node: str,
        reason: CheckpointReason,
    ) -> int:
        self.calls.append((trip_state, expected_version, node, reason))
        if self.error is not None:
            raise self.error
        return expected_version + 1


def complete_extraction() -> TripProfileExtraction:
    return TripProfileExtraction.model_validate(
        {
            "destination_id": "da-lat",
            "requested_destination": "Da Lat",
            "start_date": date(2026, 12, 1),
            "end_date": date(2026, 12, 3),
            "travelers": {"adults": 2},
            "budget_vnd": {"total": 5_000_000},
        }
    )


def saved_decision() -> PendingDecision:
    return PendingDecision(
        decision_id=f"dec-{uuid4().hex[:8]}",
        kind="incident",
        created_at=datetime(2026, 12, 1, 9, tzinfo=UTC),
        state_version=3,
        options=[{"option_id": "a"}, {"option_id": "b"}],
    )


def ready_state(route: str = "plan") -> TripState:
    profile = build_trip_profile(complete_extraction())[0]
    if route != "plan":
        profile = profile.model_copy(update={"route": route, "missing_info": ["budget"]})
    return TripState(profile=profile)


class FakePlanner:
    def __init__(self, error: ToolError | None = None) -> None:
        self.error = error
        self.calls: list[TripProfile] = []

    async def plan(self, profile: TripProfile, *, trip_id: UUID) -> PlanningResult:
        self.calls.append(profile)
        if self.error is not None:
            raise self.error
        return PlanningResult(
            itinerary=ItineraryDTO(trip_id=str(trip_id), destination_id="da-lat", days=()),
            validation=ValidationResult(
                is_valid=True,
                status="valid",
                violations=(),
                summary=ValidationSummary(
                    total_cost_vnd=0,
                    has_incomplete_budget=False,
                    total_activity_minutes={},
                    total_walking_distance_m={},
                    unverified_walking_legs=0,
                ),
            ),
            planner_rounds=1,
            weather_status={},
            skill_version="1.1.0",
        )


class TripWorkflowGraphTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.events: list[TraceEvent] = []
        self.context = AuthenticatedRunContext(
            user_id="user-a", trip_id=uuid4(), destination_id="da-lat"
        )
        self.trace = TraceRecorder(self.context, self._sink)

    async def _sink(self, event: TraceEvent) -> None:
        self.events.append(event)

    def deps(
        self,
        generator: FakeTripProfileGenerator | None = None,
        store: FakeCheckpointStore | None = None,
        planner: "FakePlanner | None" = None,
    ) -> TripWorkflowDeps:
        return TripWorkflowDeps(
            context=self.context,
            trace=self.trace,
            intake_agent=IntakeAgent(generator) if generator is not None else None,
            checkpoint=store,
            planner_agent=planner,  # type: ignore[arg-type]
        )

    def step_events(self, operation: str) -> list[TraceEvent]:
        return [
            event
            for event in self.events
            if event.event_type == "workflow_step" and event.payload.operation == operation
        ]

    async def test_intake_command_routes_to_existing_intake_agent(self) -> None:
        generator = FakeTripProfileGenerator([complete_extraction()])

        result = await create_trip_workflow(self.deps(generator)).run(
            "intake",
            destination_id="da-lat",
            intake_input=IntakeInput("Đi Đà Lạt 3 ngày", selected_destination_id="da-lat"),
        )

        self.assertEqual(result.status, "completed")
        assert result.intake is not None and result.intake.profile is not None
        self.assertEqual(result.intake.profile.route, "plan")
        self.assertEqual(result.intake.profile.destination_id, "da-lat")
        self.assertEqual(len(generator.inputs), 1)
        self.assertEqual(self.step_events("intake")[0].payload.status, "success")
        self.assertTrue(all(event.destination_id == "da-lat" for event in self.events))

    async def test_intake_model_error_is_returned_not_raised(self) -> None:
        generator = FakeTripProfileGenerator([ToolError("unavailable", "model", retryable=True)])

        result = await create_trip_workflow(self.deps(generator)).run(
            "intake", destination_id="da-lat", intake_input=IntakeInput("Trip details")
        )

        self.assertEqual(result.status, "failed")
        assert result.intake is not None and result.intake.error is not None
        self.assertTrue(result.intake.error.retryable)
        self.assertIs(result.error, result.intake.error)

    async def test_plan_and_narrate_routes_report_unavailable(self) -> None:
        for command in ("narrate", "incident", "approval"):
            with self.subTest(command=command):
                self.events.clear()
                result = await create_trip_workflow(self.deps()).run(
                    command, destination_id="da-lat", state_version=1, trip_state=TripState()
                )
                self.assertEqual(result.status, "failed")
                assert result.error is not None
                self.assertEqual(result.error.code, "unavailable")
                self.assertEqual(self.step_events(command)[0].payload.status, "unavailable")

    async def test_plan_command_runs_planner(self) -> None:
        planner = FakePlanner()

        result = await create_trip_workflow(self.deps(planner=planner)).run(
            "plan", destination_id="da-lat", state_version=2, trip_state=ready_state()
        )

        self.assertEqual(result.status, "completed")
        assert result.planning is not None
        self.assertEqual(result.planning.planner_rounds, 1)
        self.assertEqual(len(planner.calls), 1)
        self.assertEqual(self.step_events("plan")[0].payload.status, "success")

    async def test_plan_requires_ready_profile(self) -> None:
        planner = FakePlanner()
        for state in (ready_state("ask_user"), TripState()):
            with self.subTest(state=state.profile is not None):
                result = await create_trip_workflow(self.deps(planner=planner)).run(
                    "plan", destination_id="da-lat", state_version=2, trip_state=state
                )
                self.assertEqual(result.status, "failed")
                assert result.error is not None
                self.assertEqual(result.error.code, "conflict")
        self.assertEqual(planner.calls, [])

    async def test_plan_without_trip_context_is_rejected(self) -> None:
        planner = FakePlanner()
        self.context = AuthenticatedRunContext(
            user_id="user-a", trip_id=None, destination_id="da-lat"
        )
        self.trace = TraceRecorder(self.context, self._sink)

        result = await create_trip_workflow(self.deps(planner=planner)).run(
            "plan", destination_id="da-lat", state_version=2, trip_state=ready_state()
        )

        self.assertEqual(result.status, "failed")
        assert result.error is not None
        self.assertEqual(result.error.code, "invalid_data")
        self.assertEqual(planner.calls, [])

    async def test_plan_without_planner_is_unavailable(self) -> None:
        result = await create_trip_workflow(self.deps()).run(
            "plan", destination_id="da-lat", state_version=2, trip_state=ready_state()
        )

        self.assertEqual(result.status, "failed")
        assert result.error is not None
        self.assertEqual(result.error.code, "unavailable")

    async def test_plan_planner_error_is_returned(self) -> None:
        planner = FakePlanner(ToolError("invalid_data", "planner"))

        result = await create_trip_workflow(self.deps(planner=planner)).run(
            "plan", destination_id="da-lat", state_version=2, trip_state=ready_state()
        )

        self.assertEqual(result.status, "failed")
        assert result.error is not None
        self.assertEqual(result.error.code, "invalid_data")
        self.assertIsNone(result.planning)

    async def test_destination_mismatch_blocks_every_node(self) -> None:
        generator = FakeTripProfileGenerator([complete_extraction()])

        result = await create_trip_workflow(self.deps(generator)).run(
            "intake", destination_id="nha-trang", intake_input=IntakeInput("Trip details")
        )

        self.assertEqual(result.status, "failed")
        assert result.error is not None
        self.assertEqual(result.error.code, "conflict")
        self.assertEqual(generator.inputs, [])
        self.assertEqual(self.step_events("intake"), [])

    async def test_resume_returns_saved_pending_decision_without_model_or_checkpoint(
        self,
    ) -> None:
        decision = saved_decision()
        generator = FakeTripProfileGenerator([complete_extraction()])
        store = FakeCheckpointStore()

        result = await create_trip_workflow(self.deps(generator, store)).run(
            "resume",
            destination_id="da-lat",
            state_version=3,
            trip_state=TripState(pending_decision=decision),
        )

        self.assertEqual(result.status, "awaiting_user")
        self.assertEqual(result.pending_decision, decision)
        self.assertEqual(result.state_version, 3)
        self.assertEqual(generator.inputs, [])
        self.assertEqual(store.calls, [])

    async def test_resume_without_pending_decision_completes(self) -> None:
        result = await create_trip_workflow(self.deps()).run(
            "resume", destination_id="da-lat", state_version=2, trip_state=TripState()
        )

        self.assertEqual(result.status, "completed")
        self.assertIsNone(result.pending_decision)
        self.assertIsNone(result.error)

    async def test_save_checkpoint_records_version_and_trace(self) -> None:
        store = FakeCheckpointStore()

        version = await save_checkpoint(
            self.deps(store=store),
            TripState(),
            expected_version=3,
            node="incident",
            reason="awaiting_user",
        )

        self.assertEqual(version, 4)
        saved_state, expected, node, reason = store.calls[0]
        self.assertEqual((expected, node, reason), (3, "incident", "awaiting_user"))
        assert saved_state.last_checkpoint is not None
        self.assertEqual(saved_state.last_checkpoint.node, "incident")
        self.assertEqual(saved_state.last_checkpoint.state_version, 4)
        self.assertEqual(saved_state.last_checkpoint.checkpoint_id, f"{self.context.trip_id}:4")
        self.assertEqual(saved_state.checkpoint_at, saved_state.last_checkpoint.saved_at)
        checkpoint_event = next(e for e in self.events if e.event_type == "checkpoint")
        self.assertEqual(checkpoint_event.payload.status, "success")
        self.assertEqual(checkpoint_event.payload.state_version, 4)
        self.assertEqual(checkpoint_event.payload.checkpoint_ref, f"{self.context.trip_id}:4")

    async def test_save_checkpoint_conflict_traces_and_reraises(self) -> None:
        store = FakeCheckpointStore(ToolError("conflict", "checkpoint"))

        with self.assertRaises(ToolError) as caught:
            await save_checkpoint(
                self.deps(store=store),
                TripState(),
                expected_version=1,
                node="incident",
                reason="before_side_effect",
            )

        self.assertEqual(caught.exception.code, "conflict")
        checkpoint_event = next(e for e in self.events if e.event_type == "checkpoint")
        self.assertEqual(checkpoint_event.payload.status, "error")
        self.assertEqual(checkpoint_event.payload.code, "conflict")

    async def test_save_checkpoint_without_store_is_unavailable(self) -> None:
        with self.assertRaises(ToolError) as caught:
            await save_checkpoint(
                self.deps(),
                TripState(),
                expected_version=1,
                node="incident",
                reason="before_side_effect",
            )

        self.assertEqual(caught.exception.code, "unavailable")

    async def test_save_checkpoint_update_carries_new_state_version(self) -> None:
        store = FakeCheckpointStore()

        update = await save_checkpoint_update(
            self.deps(store=store),
            TripState(),
            expected_version=3,
            node="incident",
            reason="awaiting_user",
        )

        self.assertEqual(update, {"state_version": 4})
        self.assertEqual(len(store.calls), 1)


if __name__ == "__main__":
    unittest.main()
