"""Integration coverage for trip-scoped assistant owner and destination isolation."""

import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx

from src.agentic.workflows.trip_assistant.contract import TripAssistantOutput
from src.app import app
from src.modules.trip.trip_service import TripService
from tests.integration.base import IsolatedSupabaseIntegrationTestCase


class TripAssistantIsolationIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def test_trip_assistant_routes_are_owner_and_trip_scoped(self) -> None:
        owner, foreign = str(uuid4()), str(uuid4())
        await self.create_test_users(owner, foreign)
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as db:
            service = TripService(db)
            trip = await service.create_trip(owner, destination_id="da-lat", status="planned")
            other = await service.create_trip(owner, destination_id="nha-trang", status="planned")
            same_city = await service.create_trip(owner, destination_id="da-lat", status="planned")

        headers = {"Authorization": f"Bearer {self.create_test_jwt(owner)}"}
        other_headers = {"Authorization": f"Bearer {self.create_test_jwt(foreign)}"}
        sessions = f"/api/trips/{trip.trip_id}/assistant/sessions"
        answer = TripAssistantOutput(
            run_id=uuid4(),
            answer=None,
            status="insufficient_evidence",
            citations=(),
            retryable=False,
            progress=(),
        )
        run = AsyncMock(return_value=answer)

        @asynccontextmanager
        async def graph(*args):
            yield SimpleNamespace(run=run)

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            created = await client.post(sessions, json={}, headers=headers)
            self.assertEqual(created.status_code, 201, created.text)
            sid = created.json()["agent_session_id"]
            self.assertEqual(created.json()["destination_id"], "da-lat")
            messages = f"{sessions}/{sid}/messages"
            with (
                patch("src.modules.conversation.conversation_service.create_agent_runtime"),
                patch("src.modules.conversation.conversation_service.trip_assistant_graph", graph),
            ):
                run.return_value = answer.model_copy(
                    update={"status": "provider_unavailable", "retryable": True}
                )
                unavailable = await client.post(
                    messages, json={"content": "What can I visit?"}, headers=headers
                )
                self.assertEqual(unavailable.status_code, 201, unavailable.text)
                self.assertEqual(unavailable.json()["status"], "provider_unavailable")
                self.assertTrue(unavailable.json()["retryable"])
                self.assertIsNone(unavailable.json()["assistant_message"])
                history = await client.get(messages, headers=headers)
                self.assertEqual(history.status_code, 200, history.text)
                self.assertEqual(history.json()["items"], [])
                run.reset_mock()
                run.return_value = answer
                sent = await client.post(
                    messages, json={"content": "What can I visit?"}, headers=headers
                )
                self.assertEqual(sent.status_code, 201, sent.text)
                run.assert_awaited_once()
                for path, request_headers, expected in (
                    (messages, other_headers, 404),
                    (f"/api/trips/{other.trip_id}/assistant/sessions/{sid}/messages", headers, 404),
                    (
                        f"/api/trips/{same_city.trip_id}/assistant/sessions/{sid}/messages",
                        headers,
                        404,
                    ),
                    (messages, {}, 401),
                ):
                    for method in ("GET", "POST"):
                        kwargs = (
                            {"json": {"content": "What can I visit?"}} if method == "POST" else {}
                        )
                        denied = await client.request(
                            method, path, headers=request_headers, **kwargs
                        )
                        self.assertEqual(denied.status_code, expected, denied.text)
                        self.assertEqual(set(denied.json()), {"path", "timestamp", "detail"})
                run.assert_awaited_once()
            for path, request_headers, expected in (
                (sessions, other_headers, 404),
                (sessions, {}, 401),
            ):
                denied = await client.get(path, headers=request_headers)
                self.assertEqual(denied.status_code, expected, denied.text)
                self.assertEqual(set(denied.json()), {"path", "timestamp", "detail"})
                denied = await client.post(path, json={}, headers=request_headers)
                self.assertEqual(denied.status_code, expected, denied.text)
            conflict = await client.post(
                sessions, json={"destination_id": "nha-trang"}, headers=headers
            )
            self.assertEqual(conflict.status_code, 409, conflict.text)
            listed = await client.get(sessions, headers=headers)
            self.assertEqual(listed.status_code, 200, listed.text)
            self.assertEqual([item["agent_session_id"] for item in listed.json()["items"]], [sid])
            for unrelated in (other, same_city):
                empty = await client.get(
                    f"/api/trips/{unrelated.trip_id}/assistant/sessions", headers=headers
                )
                self.assertEqual(empty.status_code, 200, empty.text)
                self.assertEqual(empty.json()["items"], [])
            history = await client.get(messages, headers=headers)
            self.assertEqual(history.status_code, 200, history.text)
            self.assertEqual(history.json()["items"], [sent.json()["user_message"]])


if __name__ == "__main__":
    unittest.main()
