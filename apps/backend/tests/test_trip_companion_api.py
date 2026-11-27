"""D-27: trip companion HTTP routes."""

import unittest
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from src.app import app
from src.modules.conversation.message_dto import MessagePageResponse, MessageResponse
from src.modules.trip_companion.companion_dto import (
    CompanionRunRequest,
    CompanionRunResponse,
    CompanionStepResponse,
    TripCompanionResponse,
)
from src.modules.trip_companion.companion_router import get_trip_companion_service
from tests.auth_helpers import bearer_headers, use_synthetic_auth

TRIP = uuid4()
RUN = uuid4()


def _run(status: str = "running") -> CompanionRunResponse:
    now = datetime.now(UTC)
    session_id = uuid4()
    return CompanionRunResponse(
        run_id=RUN,
        trip_id=TRIP,
        destination_id="da-lat",
        agent_session_id=session_id,
        status=status,  # type: ignore[arg-type]
        steps=[CompanionStepResponse(stage="queued", started_at=now)],
        user_message=MessageResponse(
            message_id=uuid4(),
            agent_session_id=session_id,
            role="user",
            content="Tiếp theo đi đâu?",
            created_at=now,
        ),
    )


class _Service:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []

    async def get_companion(self, trip_id: UUID, *, limit: int = 30) -> TripCompanionResponse:
        self.calls.append(("get_companion", (trip_id, limit)))
        return TripCompanionResponse(messages=MessagePageResponse())

    async def list_messages(
        self, trip_id: UUID, *, cursor: str | None = None, limit: int = 30
    ) -> MessagePageResponse:
        self.calls.append(("list_messages", (trip_id, cursor, limit)))
        return MessagePageResponse()

    async def start_run(self, trip_id: UUID, body: CompanionRunRequest) -> CompanionRunResponse:
        self.calls.append(("start_run", (trip_id, body)))
        return _run()

    async def get_run(self, trip_id: UUID, run_id: UUID) -> CompanionRunResponse:
        self.calls.append(("get_run", (trip_id, run_id)))
        return _run()

    async def cancel_run(self, trip_id: UUID, run_id: UUID) -> CompanionRunResponse:
        self.calls.append(("cancel_run", (trip_id, run_id)))
        return _run("cancelled")


class TripCompanionApiTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.service = _Service()
        app.dependency_overrides[get_trip_companion_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)
        self.headers = bearer_headers("user-a")

    def test_routes_require_auth(self) -> None:
        base = f"/api/trips/{TRIP}/companion"
        app.dependency_overrides.clear()
        for method, url in (
            ("GET", base),
            ("GET", f"{base}/messages"),
            ("POST", f"{base}/runs"),
            ("GET", f"{base}/runs/{RUN}"),
            ("POST", f"{base}/runs/{RUN}/cancel"),
        ):
            with self.subTest(url=url):
                response = self.client.request(method, url, json={})
                self.assertEqual(response.status_code, 401)
                self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})

    def test_start_run_returns_202_and_schema(self) -> None:
        response = self.client.post(
            f"/api/trips/{TRIP}/companion/runs",
            json={"content": "  Tiếp theo đi đâu?  ", "client_turn_id": "turn-0001"},
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual(response.json()["status"], "running")
        name, (trip_id, body) = self.service.calls[0]
        self.assertEqual((name, trip_id, body.content), ("start_run", TRIP, "Tiếp theo đi đâu?"))

    def test_invalid_content_returns_422_envelope(self) -> None:
        for content in ("   ", "x" * 1001):
            with self.subTest(length=len(content)):
                response = self.client.post(
                    f"/api/trips/{TRIP}/companion/runs",
                    json={"content": content, "client_turn_id": "turn-0001"},
                    headers=self.headers,
                )
                self.assertEqual(response.status_code, 422)
                self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})
        self.assertEqual(self.service.calls, [])

    def test_cancel_route_calls_service(self) -> None:
        response = self.client.post(
            f"/api/trips/{TRIP}/companion/runs/{RUN}/cancel", headers=self.headers
        )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "cancelled")
        self.assertEqual(self.service.calls, [("cancel_run", (TRIP, RUN))])

    def test_read_routes_pass_cursor_and_limit(self) -> None:
        self.client.get(f"/api/trips/{TRIP}/companion?limit=10", headers=self.headers)
        self.client.get(
            f"/api/trips/{TRIP}/companion/messages?cursor=abc&limit=5", headers=self.headers
        )
        self.client.get(f"/api/trips/{TRIP}/companion/runs/{RUN}", headers=self.headers)

        self.assertEqual(
            self.service.calls,
            [
                ("get_companion", (TRIP, 10)),
                ("list_messages", (TRIP, "abc", 5)),
                ("get_run", (TRIP, RUN)),
            ],
        )


if __name__ == "__main__":
    unittest.main()
