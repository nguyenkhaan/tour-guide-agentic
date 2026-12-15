"""Task10 HTTP/PostgreSQL proof: knowledge sources stay bound to one owned trip."""

import asyncio
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.workflows.trip_companion.contract import CompanionCitation
from src.agentic.workflows.trip_companion.graph import CompanionOutput
from src.app import app
from src.db import get_db
from src.middlewares.auth_middleware import CurrentUser
from src.modules.trip.trip_service import TripService
from src.modules.trip_companion import companion_runs
from src.modules.trip_companion.companion_router import get_trip_companion_service
from src.modules.trip_companion.companion_service import TripCompanionService
from src.shared.trip_state_dto import TripState
from tests.integration.base import IsolatedSupabaseIntegrationTestCase
from tests.test_trip_companion_context import _trip


class CompanionKnowledgeApiTests(IsolatedSupabaseIntegrationTestCase):
    async def test_knowledge_sources_persist_and_other_owners_cannot_poll(self):
        await self.create_test_users("knowledge-owner", "knowledge-other")
        self.addCleanup(companion_runs.COMPANION_RUNS.clear)
        self.addCleanup(companion_runs.RESERVED.clear)
        snapshot = _trip()
        state = TripState(
            profile=snapshot.profile,
            itinerary={"itinerary": snapshot.itinerary.model_dump(mode="json")},
            itinerary_confirmation="confirmed",
        )
        async with self.test_sessionmaker() as db:
            trip = await TripService(db).create_trip(
                "knowledge-owner",
                destination_id="da-lat",
                status="planned",
                state_json=state.model_dump(mode="json"),
            )
        captured = []
        citation = CompanionCitation(
            evidence_id="knowledge:synthetic-chunk",
            source_type="knowledge",
            section="Lịch sử",
            quote="Nguồn đã kiểm chứng.",
            source_url="https://example.test/history",
        )

        class Graph:
            async def run(self, data, on_stage):
                captured.append(data)
                await on_stage("retrieving_knowledge", "POI 002")
                return CompanionOutput(
                    status="completed", answer="Kiến thức đã kiểm chứng.", citations=(citation,)
                )

        @asynccontextmanager
        async def graph_factory(runtime, destinations, session):
            yield Graph()

        @asynccontextmanager
        async def sessions():
            async with self.test_sessionmaker() as db:
                yield db

        async def override(db: Annotated[AsyncSession, Depends(get_db)], user: CurrentUser):
            return TripCompanionService(
                db,
                user=user,
                session_factory=sessions,
                graph_factory=graph_factory,
                runtime_factory=lambda **kwargs: object(),
            )

        app.dependency_overrides[get_trip_companion_service] = override
        self.addCleanup(app.dependency_overrides.pop, get_trip_companion_service, None)
        owner = {"Authorization": f"Bearer {self.create_test_jwt('knowledge-owner')}"}
        other = {"Authorization": f"Bearer {self.create_test_jwt('knowledge-other')}"}
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            base = f"/api/trips/{trip.trip_id}/companion"
            start = await client.post(
                base + "/runs",
                headers=owner,
                json={
                    "content": "Lịch sử POI trong chuyến?",
                    "client_turn_id": "knowledge-api-turn-001",
                },
            )
            self.assertEqual(start.status_code, 202, start.text)
            run_id = start.json()["run_id"]
            await asyncio.wait_for(
                companion_runs.COMPANION_RUNS[
                    next(key for key in companion_runs.COMPANION_RUNS if str(key) == run_id)
                ].task,
                timeout=10,
            )
            poll = await client.get(base + f"/runs/{run_id}", headers=owner)
            self.assertEqual(poll.status_code, 200, poll.text)
            result = poll.json()
            self.assertEqual(result["status"], "completed", result)
            self.assertEqual(result["citations"][0]["source_type"], "knowledge")
            self.assertEqual(result["trip_id"], str(trip.trip_id))
            self.assertEqual(result["destination_id"], "da-lat")
            denied = await client.get(base + f"/runs/{run_id}", headers=other)
            self.assertEqual(denied.status_code, 404)
            history = await client.get(base + "/messages", headers=owner)
            self.assertEqual(history.status_code, 200, history.text)
            replies = [m for m in history.json()["items"] if m["role"] == "assistant"]
            self.assertEqual(replies[0]["citations_json"][0]["source_type"], "knowledge")
            self.assertIn("da-lat:poi:002", captured[0].context.itinerary_poi_ids)
            self.assertNotIn("secret-mobility-note", str(captured[0].context.payload))
