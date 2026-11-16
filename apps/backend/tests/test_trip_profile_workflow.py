# Kiểm tra UC-01 intake chạy qua graph điều phối trip mà không đổi kết quả trả về.
import unittest
from datetime import date
from typing import Any
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder, TraceSink
from src.agentic.workflows.intake.graph import IntakeAgent
from src.agentic.workflows.trip.contract import TripWorkflowResult
from src.modules.trip_profile.trip_profile_service import TripProfileService
from tests.test_trip_workflow_graph import FakeTripProfileGenerator, complete_extraction

SERVICE = "src.modules.trip_profile.trip_profile_service"


class FakeSession:
    async def rollback(self) -> None: ...

    async def commit(self) -> None: ...

    async def execute(self, *args: Any, **kwargs: Any) -> Any:
        raise AssertionError("intake success path must not touch the database")


def fake_runtime_factory(generator: FakeTripProfileGenerator):
    def build(
        *, context: AuthenticatedRunContext, session: Any, trace_sink: TraceSink
    ) -> AgentRuntime:
        del session
        return AgentRuntime(
            context=context,
            model=None,  # type: ignore[arg-type]
            trace=TraceRecorder(context, trace_sink),
            model_provider="fake",
            model_name="fake",
        )

    return build


class TripProfileWorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def test_service_forwards_calendar_dates_through_trip_graph(self) -> None:
        extraction = complete_extraction().model_copy(update={"start_date": None, "end_date": None})
        generator = FakeTripProfileGenerator([extraction])
        with (
            patch(f"{SERVICE}.create_agent_runtime", fake_runtime_factory(generator)),
            patch(f"{SERVICE}.create_intake_agent", lambda runtime: IntakeAgent(generator)),
        ):
            profile, questions, _ = await TripProfileService(FakeSession())._intake(  # type: ignore[arg-type]
                self.context(),
                "Synthetic calendar request",
                selected_start_date=date(2026, 11, 13),
                selected_end_date=date(2026, 11, 15),
            )
        self.assertEqual(profile.route, "plan")
        self.assertEqual(profile.start_date, date(2026, 11, 13))
        self.assertEqual(questions, ())

    def context(self) -> AuthenticatedRunContext:
        return AuthenticatedRunContext(user_id="user-a", trip_id=uuid4(), destination_id="da-lat")

    async def test_intake_runs_through_trip_orchestrator(self) -> None:
        generator = FakeTripProfileGenerator([complete_extraction()])
        with (
            patch(f"{SERVICE}.create_agent_runtime", fake_runtime_factory(generator)),
            patch(f"{SERVICE}.create_intake_agent", lambda runtime: IntakeAgent(generator)),
        ):
            profile, questions, events = await TripProfileService(FakeSession())._intake(  # type: ignore[arg-type]
                self.context(), "Đi Đà Lạt 3 ngày", selected_destination_id="da-lat"
            )

        self.assertEqual(profile.route, "plan")
        self.assertEqual(questions, ())
        orchestrator_steps = [
            event.payload.operation
            for event in events
            if event.event_type == "workflow_step" and event.payload.operation
        ]
        self.assertIn("guard_context", orchestrator_steps)
        self.assertIn("intake", orchestrator_steps)
        nodes = [event.node for event in events]
        for legacy in ("intake_input", "schema_validation", "route_profile"):
            self.assertIn(legacy, nodes)

    async def test_retryable_model_error_still_maps_to_503(self) -> None:
        generator = FakeTripProfileGenerator([ToolError("unavailable", "model", retryable=True)])
        with (
            patch(f"{SERVICE}.create_agent_runtime", fake_runtime_factory(generator)),
            patch(f"{SERVICE}.create_intake_agent", lambda runtime: IntakeAgent(generator)),
            patch.object(TripProfileService, "_flush_events", autospec=True),
        ):
            with self.assertRaises(HTTPException) as caught:
                await TripProfileService(FakeSession())._intake(  # type: ignore[arg-type]
                    self.context(), "Trip details"
                )

        self.assertEqual(caught.exception.status_code, 503)

    async def _intake_error_status(self, errors: list[ToolError]) -> int:
        generator = FakeTripProfileGenerator(errors)
        with (
            patch(f"{SERVICE}.create_agent_runtime", fake_runtime_factory(generator)),
            patch(f"{SERVICE}.create_intake_agent", lambda runtime: IntakeAgent(generator)),
            patch.object(TripProfileService, "_flush_events", autospec=True),
        ):
            with self.assertRaises(HTTPException) as caught:
                await TripProfileService(FakeSession())._intake(  # type: ignore[arg-type]
                    self.context(), "Trip details"
                )
        return caught.exception.status_code

    async def test_provider_permission_denied_maps_to_503_not_422(self) -> None:
        status = await self._intake_error_status(
            [ToolError("permission_denied", "model", retryable=False)]
        )
        self.assertEqual(status, 503)

    async def test_non_retryable_provider_error_maps_to_503(self) -> None:
        status = await self._intake_error_status(
            [ToolError("unavailable", "model", retryable=False)]
        )
        self.assertEqual(status, 503)

    async def test_invalid_model_output_after_repairs_maps_to_422(self) -> None:
        status = await self._intake_error_status(
            [ToolError("invalid_data", "model", retryable=False)] * 3
        )
        self.assertEqual(status, 422)

    async def test_destination_guard_conflict_flushes_trace_before_409(self) -> None:
        generator = FakeTripProfileGenerator([complete_extraction()])

        class GuardedWorkflow:
            def __init__(self, deps: Any) -> None:
                self.deps = deps

            async def run(self, command: str, **kwargs: Any) -> TripWorkflowResult:
                return TripWorkflowResult(
                    command="intake",
                    status="failed",
                    state_version=None,
                    error=ToolError("conflict", "destination_guard"),
                )

        flushed: list[int] = []

        async def record_flush(self: Any, events: list[Any], *args: Any, **kwargs: Any) -> None:
            flushed.append(len(events))

        with (
            patch(f"{SERVICE}.create_agent_runtime", fake_runtime_factory(generator)),
            patch(f"{SERVICE}.create_intake_agent", lambda runtime: IntakeAgent(generator)),
            patch(f"{SERVICE}.create_trip_workflow", GuardedWorkflow),
            patch.object(TripProfileService, "_flush_events", record_flush),
        ):
            with self.assertRaises(HTTPException) as caught:
                await TripProfileService(FakeSession())._intake(  # type: ignore[arg-type]
                    self.context(), "Trip details"
                )

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(len(flushed), 1)
        self.assertGreater(flushed[0], 0)


if __name__ == "__main__":
    unittest.main()
