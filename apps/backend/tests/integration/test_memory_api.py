"""Real PostgreSQL checks, confined to the existing integration_test schema."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text

from src.agentic.memory.planning import PlannerMemoryPolicy
from src.agentic.memory.reader import MemoryReader
from src.agentic.runtime.context import AuthenticatedRunContext
from src.api.dtos.memory import CreateMemoryRequest
from src.app import app
from src.modules.memory.memory_service import MemoryService, MemoryWriteReceipts
from src.services.retention_service import purge_expired_records
from tests.integration.base import IsolatedSupabaseIntegrationTestCase
from tests.test_memory_dtos import content
from tests.test_planner_memory_context import _profile


class MemoryIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def test_api_updated_memory_changes_next_planner_context(self) -> None:
        assert self.test_sessionmaker is not None
        owner = f"memory-planner-{uuid4().hex}"
        await self.create_test_users(owner)
        headers = {
            "Authorization": f"Bearer {self.create_test_jwt(owner)}",
            "Idempotency-Key": str(uuid4()),
        }
        context = AuthenticatedRunContext(user_id=owner, destination_id="da-lat", trip_id=None)
        with TestClient(app) as client:
            body = {**content(), "value": {"preferred_pace": "packed"}}
            created = client.post("/api/memory", json=body, headers=headers)
            self.assertEqual(created.status_code, 201, created.text)
            row = created.json()
            async with self.test_sessionmaker() as session:
                snapshot = await MemoryReader(session).read_user_preferences(context)
            self.assertEqual(
                PlannerMemoryPolicy(_profile(), snapshot).summary.max_activity_minutes_per_day, 600
            )
            changed = client.put(
                f"/api/memory/{row['memory_id']}",
                json={
                    **body,
                    "value": {"preferred_pace": "relaxed"},
                    "expected_updated_at": row["updated_at"],
                },
                headers={**headers, "Idempotency-Key": str(uuid4())},
            )
            self.assertEqual(changed.status_code, 200, changed.text)
            async with self.test_sessionmaker() as session:
                snapshot = await MemoryReader(session).read_user_preferences(context)
            policy = PlannerMemoryPolicy(_profile(), snapshot)
            self.assertEqual(policy.summary.effective_pace, "relaxed")
            self.assertEqual(policy.summary.max_activity_minutes_per_day, 360)
            self.assertEqual(
                client.delete(f"/api/memory/{row['memory_id']}", headers=headers).status_code, 204
            )
            async with self.test_sessionmaker() as session:
                snapshot = await MemoryReader(session).read_user_preferences(context)
            self.assertIsNone(PlannerMemoryPolicy(_profile(), snapshot).summary.effective_pace)

    async def test_pending_sensitive_proposal_does_not_persist_until_confirmed(self) -> None:
        assert self.test_sessionmaker is not None
        owner, foreign = f"proposal-a-{uuid4().hex}", f"proposal-b-{uuid4().hex}"
        await self.create_test_users(owner, foreign)
        headers = {"Authorization": f"Bearer {self.create_test_jwt(owner)}"}
        other = {"Authorization": f"Bearer {self.create_test_jwt(foreign)}"}
        with TestClient(app) as client:
            response = client.post(
                "/api/memory/proposals",
                json={"statement": "Tôi bị dị ứng với đậu phộng"},
                headers=headers,
            )
            self.assertEqual(response.status_code, 200, response.text)
            proposal = response.json()["proposals"][0]
            path = f"/api/memory/proposals/{proposal['proposal_id']}"
            self.assertEqual(
                client.post(f"{path}/confirm", json={}, headers=headers).status_code, 422
            )
            self.assertEqual(
                client.post(
                    f"{path}/confirm", json={"consent_to_sensitive_storage": True}, headers=other
                ).status_code,
                404,
            )
            async with self.test_sessionmaker() as session:
                count = (
                    await session.execute(
                        text("SELECT COUNT(*) FROM memory_items WHERE user_id = :uid"),
                        {"uid": owner},
                    )
                ).scalar_one()
                self.assertEqual(count, 0)
            self.assertEqual(client.delete(path, headers=headers).status_code, 204)
            self.assertEqual(
                client.post(
                    f"{path}/confirm", json={"consent_to_sensitive_storage": True}, headers=headers
                ).status_code,
                404,
            )
            response = client.post(
                "/api/memory/proposals",
                json={"statement": "Tôi bị dị ứng với đậu phộng"},
                headers=headers,
            )
            proposal = response.json()["proposals"][0]
            path = f"/api/memory/proposals/{proposal['proposal_id']}/confirm"
            result = client.post(path, json={"consent_to_sensitive_storage": True}, headers=headers)
            self.assertEqual(result.status_code, 201, result.text)
            row = result.json()
            self.assertEqual(
                datetime.fromisoformat(row["expires_at"])
                - datetime.fromisoformat(row["consent_at"]),
                timedelta(days=30),
            )
            replay = client.post(path, json={"consent_to_sensitive_storage": True}, headers=headers)
            self.assertEqual(replay.status_code, 201, replay.text)
            self.assertEqual(replay.json(), row)
            async with self.test_sessionmaker() as session:
                count = (
                    await session.execute(
                        text("SELECT COUNT(*) FROM memory_items WHERE user_id = :uid"),
                        {"uid": owner},
                    )
                ).scalar_one()
                self.assertEqual(count, 1)

    async def test_api_crud_is_owner_scoped_and_version_guarded_in_postgres(self) -> None:
        owner, foreign = f"memory-a-{uuid4().hex}", f"memory-b-{uuid4().hex}"
        await self.create_test_users(owner, foreign)
        headers = {
            "Authorization": f"Bearer {self.create_test_jwt(owner)}",
            "Idempotency-Key": str(uuid4()),
        }
        other = {
            "Authorization": f"Bearer {self.create_test_jwt(foreign)}",
            "Idempotency-Key": str(uuid4()),
        }
        with TestClient(app) as client:
            result = client.post("/api/memory", json=content(), headers=headers)
            self.assertEqual(result.status_code, 201, result.text)
            row = result.json()
            path = f"/api/memory/{row['memory_id']}"
            partial_body = {**content(), "value": {"preferred_pace": "relaxed"}}
            partial = client.post(
                "/api/memory",
                json=partial_body,
                headers={**headers, "Idempotency-Key": str(uuid4())},
            )
            self.assertEqual(partial.status_code, 201, partial.text)
            self.assertEqual(partial.json(), row)
            self.assertEqual(client.get(path, headers=other).status_code, 404)
            self.assertEqual(client.get("/api/memory", headers=other).json()["items"], [])
            payload = {
                **content(),
                "expected_updated_at": row["updated_at"],
                "value": {"preferred_pace": "packed"},
            }
            self.assertEqual(client.put(path, json=payload, headers=other).status_code, 404)
            self.assertEqual(client.delete(path, headers=other).status_code, 404)
            update_headers = {**headers, "Idempotency-Key": str(uuid4())}
            updated = client.put(path, json=payload, headers=update_headers)
            self.assertEqual(updated.status_code, 200, updated.text)
            self.assertEqual(
                client.put(
                    path, json=payload, headers={**headers, "Idempotency-Key": str(uuid4())}
                ).status_code,
                409,
            )
            self.assertEqual(client.delete(path, headers=headers).status_code, 204)
            self.assertEqual(client.get(path, headers=headers).status_code, 404)
            recreated = client.post(
                "/api/memory",
                json=partial_body,
                headers={**headers, "Idempotency-Key": str(uuid4())},
            )
            self.assertEqual(recreated.status_code, 201, recreated.text)
            self.assertNotEqual(recreated.json()["memory_id"], row["memory_id"])
            self.assertEqual(
                client.delete(
                    f"/api/memory/{recreated.json()['memory_id']}", headers=headers
                ).status_code,
                204,
            )

    async def test_concurrent_workers_deduplicate_and_retention_uses_fixed_clock(self) -> None:
        assert self.test_sessionmaker is not None
        owner = f"memory-{uuid4().hex}"
        await self.create_test_users(owner)
        now = datetime(2030, 1, 1, tzinfo=UTC)
        key = str(uuid4())

        async def save() -> str:
            assert self.test_sessionmaker is not None
            async with self.test_sessionmaker() as session:
                service = MemoryService(session, clock=lambda: now, receipts=MemoryWriteReceipts())
                result = await service.create(
                    owner, CreateMemoryRequest.model_validate(content()), key
                )
                return str(result.memory_id)

        first, second = await asyncio.gather(save(), save())
        self.assertEqual(first, second)
        async with self.test_sessionmaker() as session:
            service = MemoryService(session, clock=lambda: now, receipts=MemoryWriteReceipts())
            sensitive = await service.create(
                owner,
                CreateMemoryRequest.model_validate(
                    {**content("dietary_allergy"), "consent_to_sensitive_storage": True}
                ),
                str(uuid4()),
            )
            self.assertEqual(sensitive.expires_at, now + timedelta(days=30))
            service = MemoryService(session, clock=lambda: now + timedelta(days=31))
            with self.assertRaises(HTTPException) as raised:
                await service.get(owner, sensitive.memory_id)
            self.assertEqual(raised.exception.status_code, 404)
            summary = await purge_expired_records(session, now=now + timedelta(days=31))
            await session.commit()
            self.assertEqual(summary.purged_memories, 1)
            remaining = (
                await session.execute(
                    text("SELECT COUNT(*) FROM memory_items WHERE user_id = :uid"), {"uid": owner}
                )
            ).scalar_one()
            self.assertEqual(remaining, 1)
            summary = await purge_expired_records(session, now=now + timedelta(days=91))
            await session.commit()
            self.assertEqual(summary.purged_memories, 1)
