# Kiểm tra workflow service và checkpoint store ở lớp ứng dụng bằng session/TripService giả.
import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.trip.nodes.checkpoint import save_checkpoint
from src.modules.trip.trip_service import TripCheckpointStore, TripWorkflowService
from src.shared.trip_state_dto import PendingDecision, TripState

SERVICE = "src.modules.trip.trip_service"


class FakeSession:
    def __init__(self, log: list[str]) -> None:
        self.log = log
        self.added: list[Any] = []

    async def rollback(self) -> None:
        self.log.append("rollback")

    async def commit(self) -> None:
        self.log.append("commit")

    def add(self, item: Any) -> None:
        self.added.append(item)

    async def flush(self) -> None:
        self.log.append("flush")

    async def execute(self, *args: Any, **kwargs: Any) -> Any:
        self.log.append("execute")
        return SimpleNamespace(scalar_one_or_none=lambda: 1)


class FakeTripService:
    def __init__(self, log: list[str], state_json: dict[str, Any], *, error: int | None = None):
        self.log = log
        self.row = SimpleNamespace(
            trip_id=uuid4(), version=5, destination_id="da-lat", state_json=state_json
        )
        self.error = error
        self.update_calls: list[dict[str, Any]] = []

    async def get_trip(self, user_id: str, trip_id: Any) -> Any:
        self.log.append("get_trip")
        return self.row

    async def update_trip_state(self, user_id: str, trip_id: Any, **kwargs: Any) -> Any:
        self.update_calls.append(kwargs)
        if self.error is not None:
            raise HTTPException(status_code=self.error, detail="rejected")
        return SimpleNamespace(version=kwargs["expected_version"] + 1)


def decision() -> PendingDecision:
    return PendingDecision(
        decision_id=f"dec-{uuid4().hex[:8]}",
        kind="incident",
        created_at=datetime(2026, 12, 1, 9, tzinfo=UTC),
        state_version=5,
        options=[{"option_id": "a"}],
    )


class TripWorkflowServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_resume_reads_state_closes_read_transaction_and_returns_pending(self) -> None:
        log: list[str] = []
        saved = decision()
        trips = FakeTripService(log, TripState(pending_decision=saved).model_dump(mode="json"))
        service = TripWorkflowService(FakeSession(log), trips)  # type: ignore[arg-type]

        result = await service.run("user-a", trips.row.trip_id, "resume")

        self.assertEqual(result.status, "awaiting_user")
        assert result.pending_decision is not None
        self.assertEqual(result.pending_decision.decision_id, saved.decision_id)
        self.assertEqual(result.state_version, 5)
        self.assertEqual(log[:2], ["get_trip", "rollback"])
        # Trace rows are written only after the graph finished, then committed once.
        self.assertGreater(log.count("execute"), 0)
        first_write = log.index("execute")
        self.assertEqual(log[:first_write], ["get_trip", "rollback", "rollback"])
        self.assertEqual(log.count("commit"), 1)
        self.assertEqual(log[-1], "commit")

    async def test_incompatible_state_json_returns_409_and_closes_read_transaction(
        self,
    ) -> None:
        log: list[str] = []
        trips = FakeTripService(log, {"unexpected_key": True})
        service = TripWorkflowService(FakeSession(log), trips)  # type: ignore[arg-type]

        with self.assertRaises(HTTPException) as caught:
            await service.run("user-a", trips.row.trip_id, "resume")

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.detail, "Trip state is incompatible")
        self.assertEqual(log, ["get_trip", "rollback"])

    async def test_plan_command_is_unavailable_and_state_untouched(self) -> None:
        log: list[str] = []
        trips = FakeTripService(log, {})
        service = TripWorkflowService(FakeSession(log), trips)  # type: ignore[arg-type]

        result = await service.run("user-a", trips.row.trip_id, "plan")

        assert result.error is not None
        self.assertEqual(result.error.code, "unavailable")
        self.assertEqual(trips.update_calls, [])

    async def test_checkpoint_store_maps_409_to_conflict(self) -> None:
        log: list[str] = []
        trips = FakeTripService(log, {}, error=409)
        store = TripCheckpointStore(
            trips,  # type: ignore[arg-type]
            FakeSession(log),  # type: ignore[arg-type]
            user_id="user-a",
            trip_id=trips.row.trip_id,
            destination_id="da-lat",
        )

        with self.assertRaises(ToolError) as caught:
            await store.save(TripState(), expected_version=1, node="n", reason="awaiting_user")

        self.assertEqual(caught.exception.code, "conflict")
        self.assertEqual(trips.update_calls[0]["destination_id"], "da-lat")
        # The failed CAS left a read transaction open (get_trip); it must be closed.
        self.assertEqual(log, ["rollback"])

    async def test_checkpoint_store_maps_404_to_not_found(self) -> None:
        trips = FakeTripService([], {}, error=404)
        store = TripCheckpointStore(
            trips,  # type: ignore[arg-type]
            FakeSession([]),  # type: ignore[arg-type]
            user_id="user-b",
            trip_id=trips.row.trip_id,
            destination_id="da-lat",
        )

        with self.assertRaises(ToolError) as caught:
            await store.save(TripState(), expected_version=1, node="n", reason="awaiting_user")

        self.assertEqual(caught.exception.code, "not_found")

    async def test_checkpoint_store_returns_new_version_and_serializes_state(self) -> None:
        trips = FakeTripService([], {})
        store = TripCheckpointStore(
            trips,  # type: ignore[arg-type]
            FakeSession([]),  # type: ignore[arg-type]
            user_id="user-a",
            trip_id=trips.row.trip_id,
            destination_id="da-lat",
        )

        version = await store.save(
            TripState(completed_slot_ids=["s1"]),
            expected_version=2,
            node="n",
            reason="after_side_effect",
        )

        self.assertEqual(version, 3)
        self.assertEqual(trips.update_calls[0]["expected_version"], 2)
        self.assertEqual(trips.update_calls[0]["state_json"]["completed_slot_ids"], ["s1"])

    async def test_checkpoint_conflict_mid_graph_returns_409_and_keeps_trace(self) -> None:
        log: list[str] = []
        trips = FakeTripService(log, {}, error=409)

        class CheckpointingWorkflow:
            def __init__(self, deps: Any) -> None:
                self.deps = deps

            async def run(self, command: str, **kwargs: Any) -> Any:
                await save_checkpoint(
                    self.deps,
                    TripState(),
                    expected_version=kwargs["state_version"],
                    node="incident",
                    reason="awaiting_user",
                )

        service = TripWorkflowService(FakeSession(log), trips)  # type: ignore[arg-type]
        with patch(f"{SERVICE}.create_trip_workflow", CheckpointingWorkflow):
            with self.assertRaises(HTTPException) as caught:
                await service.run("user-a", trips.row.trip_id, "incident")

        self.assertEqual(caught.exception.status_code, 409)
        # Trace of the failed run (incl. the checkpoint error event) is still persisted.
        self.assertIn("execute", log)
        self.assertEqual(log[-1], "commit")
        self.assertLess(log.index("rollback", 2), log.index("execute"))

    async def test_not_found_checkpoint_maps_to_404(self) -> None:
        log: list[str] = []
        trips = FakeTripService(log, {}, error=404)

        class CheckpointingWorkflow:
            def __init__(self, deps: Any) -> None:
                self.deps = deps

            async def run(self, command: str, **kwargs: Any) -> Any:
                await save_checkpoint(
                    self.deps,
                    TripState(),
                    expected_version=5,
                    node="incident",
                    reason="before_side_effect",
                )

        service = TripWorkflowService(FakeSession(log), trips)  # type: ignore[arg-type]
        with patch(f"{SERVICE}.create_trip_workflow", CheckpointingWorkflow):
            with self.assertRaises(HTTPException) as caught:
                await service.run("user-a", trips.row.trip_id, "incident")

        self.assertEqual(caught.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
