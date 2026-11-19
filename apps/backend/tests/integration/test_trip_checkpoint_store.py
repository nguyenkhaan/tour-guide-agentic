"""PS2.3.2 integration tests: checkpoint store writes trip_states with CAS on version."""

import asyncio
import uuid

from src.agentic.tools.shared.contract import ToolError
from src.models.trip_states import TripStateModel
from src.modules.trip.trip_service import TripCheckpointStore, TripService
from src.shared.trip_state_dto import TripState
from tests.integration.base import IsolatedSupabaseIntegrationTestCase


class TripCheckpointStoreIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.user_a = f"ckpt-a-{uuid.uuid4().hex[:8]}"
        self.user_b = f"ckpt-b-{uuid.uuid4().hex[:8]}"
        await self.create_test_users(self.user_a, self.user_b)
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            trip = await TripService(session).create_trip(
                self.user_a, destination_id="da-lat", status="planned", title="Trip"
            )
            self.trip_id = trip.trip_id

    async def save(
        self, user_id: str, expected_version: int, state: TripState | None = None
    ) -> int:
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            store = TripCheckpointStore(
                TripService(session),
                session,
                user_id=user_id,
                trip_id=self.trip_id,
                destination_id="da-lat",
            )
            return await store.save(
                state or TripState(),
                expected_version=expected_version,
                node="incident",
                reason="awaiting_user",
            )

    async def row(self) -> TripStateModel:
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            row = await session.get(TripStateModel, self.trip_id)
            assert row is not None
            return row

    async def test_save_increments_version_and_persists_checkpoint(self) -> None:
        from datetime import UTC, datetime

        from src.shared.trip_state_dto import CheckpointRecord

        now = datetime.now(UTC)
        state = TripState(
            checkpoint_at=now,
            last_checkpoint=CheckpointRecord(
                checkpoint_id=f"{self.trip_id}:2", node="incident", state_version=2, saved_at=now
            ),
        )
        self.assertEqual(await self.save(self.user_a, 1, state), 2)
        row = await self.row()
        self.assertEqual(row.version, 2)
        self.assertEqual(row.state_json["last_checkpoint"]["state_version"], 2)
        self.assertEqual(row.destination_id, "da-lat")

    async def test_stale_version_conflicts_and_keeps_state(self) -> None:
        await self.save(self.user_a, 1, TripState(completed_slot_ids=["s1"]))
        with self.assertRaises(ToolError) as caught:
            await self.save(self.user_a, 1, TripState(completed_slot_ids=["stale"]))
        self.assertEqual(caught.exception.code, "conflict")
        row = await self.row()
        self.assertEqual(row.version, 2)
        self.assertEqual(row.state_json["completed_slot_ids"], ["s1"])

    async def test_other_user_cannot_checkpoint(self) -> None:
        with self.assertRaises(ToolError) as caught:
            await self.save(self.user_b, 1)
        self.assertEqual(caught.exception.code, "not_found")
        row = await self.row()
        self.assertEqual(row.version, 1)

    async def test_concurrent_saves_only_one_commits(self) -> None:
        results = await asyncio.gather(
            self.save(self.user_a, 1, TripState(completed_slot_ids=["x"])),
            self.save(self.user_a, 1, TripState(completed_slot_ids=["y"])),
            return_exceptions=True,
        )
        self.assertEqual([r for r in results if r == 2], [2])
        errors = [r for r in results if isinstance(r, ToolError)]
        self.assertEqual([e.code for e in errors], ["conflict"])
        self.assertEqual((await self.row()).version, 2)
