import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.shared.contract import ToolError
from src.app import app
from src.modules.trip.trip_service import TripService
from src.shared.trip_state_dto import TripState
from tests.integration.base import IsolatedSupabaseIntegrationTestCase
from tests.test_incident_service import planner
from tests.test_planner_graph import _draft, _profile, _stop


class IncidentApiIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.owner = f"incident-{uuid4().hex}"
        self.other = f"incident-{uuid4().hex}"
        await self.create_test_users(self.owner, self.other)
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )
        self.addAsyncCleanup(self.client.aclose)

    async def request(self, method, path, *, user=None, **kwargs):
        return await self.client.request(
            method,
            path,
            headers={"Authorization": f"Bearer {self.create_test_jwt(user or self.owner)}"},
            **kwargs,
        )

    async def seed(self, city, *, start=None):
        assert self.test_sessionmaker is not None
        profile = _profile(start=start) if start is not None else _profile()
        profile = profile.model_copy(
            update={"destination_id": city, "end_date": profile.start_date}
        )
        async with self.test_sessionmaker() as session:
            trip = await TripService(session).create_trip(
                self.owner,
                destination_id=city,
                status="planned",
                start_date=profile.start_date,
                end_date=profile.end_date,
            )
            trip_id = trip.trip_id
        first, affected, replacement = (
            ("003", "001", "007") if city == "da-lat" else ("001", "005", "002")
        )
        morning = _stop(f"{city}:poi:{first}", (8, 30), (10, 0))
        original = _stop(f"{city}:poi:{affected}", (11, 0), (12, 30))
        alternative = _stop(f"{city}:poi:{replacement}", (11, 0), (12, 30))
        context = AuthenticatedRunContext(user_id=self.owner, trip_id=trip_id, destination_id=city)
        result = await planner(context, _draft([morning, original]), AsyncMock()).plan(
            profile, trip_id=trip_id
        )
        self.assertTrue(result.validation.is_valid, result.validation.violations)
        old = result.itinerary
        state = TripState(
            profile=profile,
            itinerary_confirmation="confirmed",
            itinerary={
                "itinerary": old.model_dump(mode="json"),
                "validation": result.validation.model_dump(mode="json"),
            },
            completed_slot_ids=[old.days[0].slots[0].slot_id],
            bookings=[{"status": "confirmed", "slot_id": old.days[0].slots[0].slot_id}],
        )
        async with self.test_sessionmaker() as session:
            await TripService(session).update_trip_state(
                self.owner,
                trip_id,
                expected_version=1,
                state_json=state.model_dump(mode="json"),
                destination_id=city,
            )
        return trip_id, state, old, _draft([morning, alternative])

    async def read(self, trip_id):
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            row = await TripService(session).get_trip(self.owner, trip_id)
            return row.version, TripState.model_validate(row.state_json)

    async def report(self, trip_id, old, draft, *, weather=None):
        def runtime(**kwargs):
            return planner(kwargs["context"], draft, kwargs["trace_sink"], weather=weather)

        with (
            patch("src.modules.trip.incident_service.create_agent_runtime", side_effect=runtime),
            patch(
                "src.modules.trip.incident_service.create_planner_agent",
                side_effect=lambda agent: agent,
            ),
        ):
            return await self.request(
                "POST",
                f"/api/trips/{trip_id}/incident/report",
                json={
                    "expected_version": 2,
                    "incident_type": "heavy_rain",
                    "affected_slot_ids": [old.days[0].slots[1].slot_id],
                },
            )

    async def test_report_resume_and_concurrent_choose_both_destinations(self):
        for city in ("da-lat", "nha-trang"):
            with self.subTest(city=city):
                trip_id, original, old, draft = await self.seed(city)
                path = f"/api/trips/{trip_id}/incident"
                response = await self.report(trip_id, old, draft)
                self.assertEqual(response.status_code, 200, response.text)
                decision = response.json()
                self.assertEqual(decision["status"], "awaiting_user")
                self.assertEqual(decision["state_version"], 4)
                version, state = await self.read(trip_id)
                self.assertEqual(version, 4)
                self.assertEqual(state.itinerary, original.itinerary)
                self.assertEqual(state.pending_decision.decision_id, decision["decision_id"])
                for method, suffix in (("GET", "pending"), ("POST", "resume"), ("POST", "resume")):
                    resumed = await self.request(method, f"{path}/{suffix}")
                    self.assertEqual(resumed.status_code, 200, resumed.text)
                    self.assertEqual(resumed.json(), decision)
                foreign = await self.request("GET", f"{path}/pending", user=self.other)
                self.assertEqual(foreign.status_code, 404)
                option = decision["options"][0]
                self.assertTrue(option["validation"]["is_valid"])
                self.assertEqual(
                    option["itinerary"]["days"][0]["slots"][0],
                    old.days[0].slots[0].model_dump(mode="json"),
                )
                body = {
                    "decision_id": decision["decision_id"],
                    "option_id": option["option_id"],
                    "expected_version": 4,
                }
                results = await asyncio.gather(
                    *(self.request("POST", f"{path}/choose", json=body) for _ in range(2))
                )
                self.assertEqual(
                    sorted(item.status_code for item in results),
                    [200, 409],
                    [item.text for item in results],
                )
                chosen = next(item.json() for item in results if item.status_code == 200)
                self.assertEqual(chosen["itinerary"], option["itinerary"])
                version, state = await self.read(trip_id)
                self.assertEqual(version, 5)
                self.assertIsNone(state.pending_decision)
                self.assertEqual(state.bookings, original.bookings)
                self.assertEqual(state.completed_slot_ids, original.completed_slot_ids)
                self.assertEqual(state.itinerary["itinerary"], option["itinerary"])
                self.assertEqual(
                    (await self.request("GET", f"{path}/pending")).json()["status"], "no_pending"
                )

    async def test_weather_failure_preserves_checkpoint(self):
        start = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date() + timedelta(days=1)
        trip_id, original, old, draft = await self.seed("da-lat", start=start)
        response = await self.report(
            trip_id, old, draft, weather=AsyncMock(side_effect=ToolError("unavailable", "weather"))
        )
        self.assertEqual(response.status_code, 503, response.text)
        version, state = await self.read(trip_id)
        self.assertEqual(version, 3)
        self.assertEqual(state.itinerary, original.itinerary)
        self.assertIsNone(state.pending_decision)
        self.assertEqual(state.last_checkpoint.node, "incident_before_replan")
