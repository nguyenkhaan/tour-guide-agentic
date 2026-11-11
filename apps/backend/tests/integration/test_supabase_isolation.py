import unittest
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from src.models import (
    MemoryItemModel,
    TripStateModel,
)
from tests.integration.base import IsolatedSupabaseIntegrationTestCase


class SupabaseIsolationIntegrationTestCase(IsolatedSupabaseIntegrationTestCase):
    async def test_trip_state_owner_version_and_expiry_defaults(self) -> None:
        await self.create_test_users("ps125-test-owner")
        async with self.test_sessionmaker() as session:
            result = await session.execute(
                text(
                    "INSERT INTO trip_states (user_id, destination_id) "
                    "VALUES (:owner, :destination) "
                    "RETURNING user_id, destination_id, version, "
                    "expires_at = created_at + interval '30 days' AS expiry_matches"
                ),
                {"owner": "ps125-test-owner", "destination": "da-lat"},
            )
            owner, destination, version, expiry_matches = result.one()
            self.assertEqual(owner, "ps125-test-owner")
            self.assertEqual(destination, "da-lat")
            self.assertEqual(version, 1)
            self.assertTrue(expiry_matches)
            await session.rollback()

    async def test_role_and_schema_isolation(self) -> None:
        """Verify that connection is running as app_test_role on integration_test,
        and that writing directly to public schema is strictly denied by PostgreSQL.
        """
        async with self.test_engine.connect() as conn:
            res = await conn.execute(text("SELECT current_user, current_schema();"))
            user, schema = res.fetchone()
            self.assertEqual(user, "app_test_role")
            self.assertEqual(schema, "integration_test")

            # Attempt to write into public schema must fail with permission denied
            with self.assertRaises(DBAPIError) as ctx:
                await conn.execute(
                    text(
                        "INSERT INTO public.trip_states (trip_id, user_id, status) "
                        "VALUES (gen_random_uuid(), 'unauthorized_attacker', 'draft');"
                    )
                )
            self.assertIn("permission denied", str(ctx.exception).lower())

    async def test_cross_user_isolation(self) -> None:
        """Verify that user_alpha and user_beta data are completely isolated,
        confirming 0 cross-user leak.
        """
        session_factory = self.test_sessionmaker
        user_alpha = f"user-alpha-{uuid.uuid4().hex[:8]}"
        user_beta = f"user-beta-{uuid.uuid4().hex[:8]}"
        await self.create_test_users(user_alpha, user_beta)

        async with session_factory() as session:
            trip_a = TripStateModel(
                trip_id=uuid.uuid4(),
                user_id=user_alpha,
                destination_id="da-lat",
                title="Alpha Dalat Trip",
                status="planned",
                version=1,
            )
            trip_b = TripStateModel(
                trip_id=uuid.uuid4(),
                user_id=user_beta,
                destination_id="da-lat",
                title="Beta Dalat Trip",
                status="planned",
                version=1,
            )
            mem_a = MemoryItemModel(
                memory_id=uuid.uuid4(),
                user_id=user_alpha,
                scope="global",
                destination_id=None,
                kind="food_preference",
                sensitivity="normal",
                value={"preference": "spicy"},
                source="User stated likes spicy food",
                expires_at=datetime.now(UTC) + timedelta(days=90),
            )
            mem_b = MemoryItemModel(
                memory_id=uuid.uuid4(),
                user_id=user_beta,
                scope="global",
                destination_id=None,
                kind="food_preference",
                sensitivity="normal",
                value={"preference": "vegetarian"},
                source="User stated vegetarian",
                expires_at=datetime.now(UTC) + timedelta(days=90),
            )
            session.add_all([trip_a, trip_b, mem_a, mem_b])
            await session.commit()

        # Query as user_alpha
        async with session_factory() as session:
            alpha_trips = (
                (
                    await session.execute(
                        select(TripStateModel).where(TripStateModel.user_id == user_alpha)
                    )
                )
                .scalars()
                .all()
            )
            alpha_memories = (
                (
                    await session.execute(
                        select(MemoryItemModel).where(MemoryItemModel.user_id == user_alpha)
                    )
                )
                .scalars()
                .all()
            )

            self.assertEqual(len(alpha_trips), 1)
            self.assertEqual(alpha_trips[0].title, "Alpha Dalat Trip")
            self.assertEqual(len(alpha_memories), 1)
            self.assertEqual(alpha_memories[0].value, {"preference": "spicy"})

            # Ensure zero cross-user leak from beta
            for trip in alpha_trips:
                self.assertNotEqual(trip.user_id, user_beta)
            for mem in alpha_memories:
                self.assertNotEqual(mem.user_id, user_beta)

    async def test_cross_destination_isolation(self) -> None:
        """Verify that querying with a specific destination_id filter strictly excludes
        records from other destinations (0 cross-destination leak).
        """
        session_factory = self.test_sessionmaker
        user = f"user-dest-{uuid.uuid4().hex[:8]}"
        await self.create_test_users(user)

        async with session_factory() as session:
            trip_dalat = TripStateModel(
                trip_id=uuid.uuid4(),
                user_id=user,
                destination_id="da-lat",
                title="Dalat Exploration",
                status="planned",
                version=1,
            )
            session.add(trip_dalat)
            await session.commit()

        async with session_factory() as session:
            # Query for nha-trang
            nha_trang_trips = (
                (
                    await session.execute(
                        select(TripStateModel).where(
                            TripStateModel.user_id == user,
                            TripStateModel.destination_id == "nha-trang",
                        )
                    )
                )
                .scalars()
                .all()
            )

            # Zero records returned
            self.assertEqual(len(nha_trang_trips), 0)

            # Query for da-lat
            dalat_trips = (
                (
                    await session.execute(
                        select(TripStateModel).where(
                            TripStateModel.user_id == user,
                            TripStateModel.destination_id == "da-lat",
                        )
                    )
                )
                .scalars()
                .all()
            )
            self.assertEqual(len(dalat_trips), 1)
            self.assertEqual(dalat_trips[0].destination_id, "da-lat")

    async def test_optimistic_concurrency_control(self) -> None:
        """Verify Optimistic Concurrency Control (OCC): atomic compare-and-swap
        increments version, and stale version updates fail to update any rows.
        """
        session_factory = self.test_sessionmaker
        user = f"user-occ-{uuid.uuid4().hex[:8]}"
        await self.create_test_users(user)
        trip_id = uuid.uuid4()

        async with session_factory() as session:
            trip = TripStateModel(
                trip_id=trip_id,
                user_id=user,
                destination_id="da-lat",
                title="Initial State",
                status="draft",
                version=1,
            )
            session.add(trip)
            await session.commit()

        # Transaction 1: succeeds with expected_version = 1
        async with session_factory() as session:
            res1 = await session.execute(
                text(
                    "UPDATE trip_states "
                    "SET title = 'Updated State', version = version + 1, updated_at = NOW() "
                    "WHERE trip_id = :trip_id AND user_id = :user_id AND version = :expected_version "
                    "RETURNING version;"
                ),
                {"trip_id": trip_id, "user_id": user, "expected_version": 1},
            )
            row1 = res1.fetchone()
            await session.commit()
            self.assertIsNotNone(row1)
            self.assertEqual(row1[0], 2)

        # Transaction 2: attempts to update with stale version = 1 (fails OCC)
        async with session_factory() as session:
            res2 = await session.execute(
                text(
                    "UPDATE trip_states "
                    "SET title = 'Stale Overwrite', version = version + 1, updated_at = NOW() "
                    "WHERE trip_id = :trip_id AND user_id = :user_id AND version = :stale_version "
                    "RETURNING version;"
                ),
                {"trip_id": trip_id, "user_id": user, "stale_version": 1},
            )
            row2 = res2.fetchone()
            await session.commit()
            # Must return None (0 rows updated), preventing stale resume overwrite
            self.assertIsNone(row2)

    async def test_retention_purge_procedure(self) -> None:
        """Verify that purge_expired_records successfully purges soft-deleted
        trips older than 1 day and expired memory items.
        """
        session_factory = self.test_sessionmaker
        user = f"user-retention-{uuid.uuid4().hex[:8]}"
        await self.create_test_users(user)

        async with session_factory() as session:
            # Trip soft-deleted 2 days ago
            expired_trip = TripStateModel(
                trip_id=uuid.uuid4(),
                user_id=user,
                destination_id="da-lat",
                title="Deleted Trip",
                status="cancelled",
                version=1,
                deleted_at=datetime.now(UTC) - timedelta(days=2),
                expires_at=datetime.now(UTC) + timedelta(days=28),
            )
            # Memory expired 1 day ago
            expired_memory = MemoryItemModel(
                memory_id=uuid.uuid4(),
                user_id=user,
                scope="global",
                destination_id=None,
                kind="general_note",
                sensitivity="normal",
                value={"note": "old note"},
                source="old confirmation",
                expires_at=datetime.now(UTC) - timedelta(days=1),
            )
            session.add_all([expired_trip, expired_memory])
            await session.commit()

        # Run retention purge with current UTC time
        async with session_factory() as session:
            purge_res = await session.execute(text("SELECT * FROM purge_expired_records(NOW());"))
            summary = purge_res.mappings().one()
            await session.commit()

            self.assertGreaterEqual(summary["purged_trips"], 1)
            self.assertGreaterEqual(summary["purged_memories"], 1)

        # Verify records are gone
        async with session_factory() as session:
            trips = (
                (
                    await session.execute(
                        select(TripStateModel).where(TripStateModel.user_id == user)
                    )
                )
                .scalars()
                .all()
            )
            memories = (
                (
                    await session.execute(
                        select(MemoryItemModel).where(MemoryItemModel.user_id == user)
                    )
                )
                .scalars()
                .all()
            )

            self.assertEqual(len(trips), 0)
            self.assertEqual(len(memories), 0)


if __name__ == "__main__":
    unittest.main()
