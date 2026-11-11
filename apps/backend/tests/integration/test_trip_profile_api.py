"""UC-01 HTTP, workflow, state and trace through an isolated shared-dev schema."""

import unittest
from dataclasses import replace
from datetime import date
from unittest.mock import patch
from uuid import UUID

import httpx
import jwt
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from sqlalchemy import select

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.intake.contract import TripProfileExtraction
from src.app import app
from src.core.setting import get_settings
from src.models.trace_events import TraceEventModel
from src.models.trip_states import TripStateModel
from tests.integration.base import IsolatedSupabaseIntegrationTestCase

SYNTHETIC_JWT_MATERIAL = "synthetic-jwt-material-for-isolated-tests-only"


class FakeModel:
    def __init__(self, extraction: TripProfileExtraction | Exception) -> None:
        self.extraction = extraction

    def structured(self, schema):
        async def invoke(_messages):
            if isinstance(self.extraction, Exception):
                raise self.extraction
            return {"raw": AIMessage(content=""), "parsed": self.extraction, "parsing_error": None}

        return RunnableLambda(invoke)


def fake_runtime(extraction):
    def build(*, context, session, trace_sink):
        return AgentRuntime(
            context=context,
            model=FakeModel(extraction),
            trace=TraceRecorder(context, trace_sink),
            model_provider="test-provider",
            model_name="test-model",
        )

    return build


def extraction_for(route: str) -> TripProfileExtraction:
    if route == "unsupported":
        return TripProfileExtraction(requested_destination="Bangkok")
    values = {
        "destination_id": "da-lat",
        "requested_destination": "Đà Lạt",
        "travelers": {"adults": 2},
        "budget_vnd": {"total": 5_000_000},
    }
    if route == "plan":
        values.update(start_date=date(2026, 12, 1), end_date=date(2026, 12, 3))
    return TripProfileExtraction.model_validate(values)


class TripProfileApiIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        settings = replace(get_settings(), jwt_secret=SYNTHETIC_JWT_MATERIAL)
        self.settings_patch = patch(
            "src.modules.auth.auth_service.get_settings", return_value=settings
        )
        self.settings_patch.start()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        self.settings_patch.stop()
        await super().asyncTearDown()

    def headers(self, subject: str) -> dict[str, str]:
        token = jwt.encode(
            {"sub": subject}, SYNTHETIC_JWT_MATERIAL, algorithm=get_settings().jwt_algorithm
        )
        return {"Authorization": f"Bearer {token}"}

    async def create(self, route: str, subject: str = "user-a") -> httpx.Response:
        with patch(
            "src.modules.trip_profile.trip_profile_service.create_agent_runtime",
            side_effect=fake_runtime(extraction_for(route)),
        ):
            return await self.client.post(
                "/api/trips",
                headers=self.headers(subject),
                json={"request_text": "Synthetic trip request"},
            )

    async def test_plan_ask_user_and_unsupported_commit_matching_state_and_traces(self) -> None:
        for route, expected_status in (
            ("plan", "ready_for_plan"),
            ("ask_user", "clarifying"),
            ("unsupported", "unsupported"),
        ):
            with self.subTest(route=route):
                response = await self.create(route)
                self.assertEqual(response.status_code, 201, response.text)
                data = response.json()
                self.assertEqual(data["profile"]["route"], route)
                self.assertEqual(data["status"], expected_status)
                self.assertEqual(data["version"], 1)
                self.assertEqual(data["destination_id"], data["profile"]["destination_id"])
                async with self.test_sessionmaker() as session:
                    row = await session.get(TripStateModel, UUID(data["trip_id"]))
                    self.assertIsNotNone(row)
                    self.assertEqual(row.user_id, "user-a")
                    self.assertEqual(row.destination_id, data["destination_id"])
                    result = await session.execute(
                        select(TraceEventModel).where(TraceEventModel.run_id == data["run_id"])
                    )
                    events = result.scalars().all()
                    self.assertEqual(
                        {event.event_type for event in events},
                        {"workflow_step", "model_call", "validator_run"},
                    )
                    self.assertTrue(
                        all(
                            event.destination_id == data["destination_id"]
                            and event.trip_id == row.trip_id
                            for event in events
                        )
                    )

    async def test_jwt_is_required_and_user_id_body_cannot_change_owner(self) -> None:
        unauthorized = await self.client.post(
            "/api/trips", json={"request_text": "Synthetic trip request"}
        )
        self.assertEqual(unauthorized.status_code, 401)
        self.assertEqual(set(unauthorized.json()), {"path", "timestamp", "detail"})
        tampered = await self.client.post(
            "/api/trips",
            headers=self.headers("user-a"),
            json={"request_text": "Synthetic trip request", "user_id": "user-b"},
        )
        self.assertEqual(tampered.status_code, 422)
        self.assertEqual(set(tampered.json()), {"path", "timestamp", "detail"})
        created = await self.create("plan")
        trip_id = created.json()["trip_id"]
        async with self.test_sessionmaker() as session:
            row = await session.get(TripStateModel, UUID(trip_id))
            self.assertEqual(row.user_id, "user-a")

    async def test_update_version_cross_user_and_rollback(self) -> None:
        created = await self.create("ask_user")
        trip_id = created.json()["trip_id"]
        path = f"/api/trips/{trip_id}/profile"
        body = {
            "destination_id": "da-lat",
            "expected_version": 1,
            "request_text": "1 to 3 December",
        }
        other = await self.client.patch(path, headers=self.headers("user-b"), json=body)
        self.assertEqual(other.status_code, 404)
        wrong_destination = await self.client.patch(
            path,
            headers=self.headers("user-a"),
            json={**body, "destination_id": "nha-trang"},
        )
        self.assertEqual(wrong_destination.status_code, 404)
        with patch(
            "src.modules.trip_profile.trip_profile_service.create_agent_runtime",
            side_effect=fake_runtime(extraction_for("plan")),
        ):
            updated = await self.client.patch(path, headers=self.headers("user-a"), json=body)
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["version"], 2)
        stale = await self.client.patch(path, headers=self.headers("user-a"), json=body)
        self.assertEqual(stale.status_code, 409)
        async with self.test_sessionmaker() as session:
            row = await session.get(TripStateModel, UUID(trip_id))
            self.assertEqual(row.version, 2)
            self.assertEqual(row.state_json["profile"]["route"], "plan")

    async def test_model_error_keeps_state_and_records_error_trace(self) -> None:
        created = await self.create("plan")
        trip_id = created.json()["trip_id"]
        with patch(
            "src.modules.trip_profile.trip_profile_service.create_agent_runtime",
            side_effect=fake_runtime(TimeoutError()),
        ):
            response = await self.client.patch(
                f"/api/trips/{trip_id}/profile",
                headers=self.headers("user-a"),
                json={
                    "destination_id": "da-lat",
                    "expected_version": 1,
                    "request_text": "Synthetic update",
                },
            )
        self.assertEqual(response.status_code, 503)
        async with self.test_sessionmaker() as session:
            row = await session.get(TripStateModel, UUID(trip_id))
            self.assertEqual(row.version, 1)
            result = await session.execute(
                select(TraceEventModel).where(
                    TraceEventModel.trip_id == row.trip_id,
                    TraceEventModel.event_type == "error",
                )
            )
            self.assertIsNotNone(result.scalar_one_or_none())

    async def test_trace_failure_rolls_back_profile_update(self) -> None:
        created = await self.create("ask_user")
        trip_id = created.json()["trip_id"]
        profile = created.json()["profile"]
        profile.update(
            start_date="2026-12-01",
            end_date="2026-12-03",
            missing_info=[],
            route="plan",
        )
        with patch(
            "src.agentic.trace.database_sink.DatabaseTraceSink.__call__",
            side_effect=RuntimeError("synthetic trace failure"),
        ):
            client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                base_url="http://test",
            )
            try:
                response = await client.patch(
                    f"/api/trips/{trip_id}/profile",
                    headers=self.headers("user-a"),
                    json={"destination_id": "da-lat", "expected_version": 1, "profile": profile},
                )
            finally:
                await client.aclose()
        self.assertEqual(response.status_code, 500)
        async with self.test_sessionmaker() as session:
            row = await session.get(TripStateModel, UUID(trip_id))
            self.assertEqual(row.version, 1)
            self.assertEqual(row.state_json["profile"]["route"], "ask_user")

    async def test_create_model_error_has_run_trace_without_persisted_trip(self) -> None:
        with patch(
            "src.modules.trip_profile.trip_profile_service.create_agent_runtime",
            side_effect=fake_runtime(TimeoutError()),
        ):
            response = await self.client.post(
                "/api/trips",
                headers=self.headers("user-a"),
                json={"request_text": "Synthetic request"},
            )
        self.assertEqual(response.status_code, 503)
        async with self.test_sessionmaker() as session:
            trip_rows = (await session.execute(select(TripStateModel))).scalars().all()
            error_rows = (
                (
                    await session.execute(
                        select(TraceEventModel).where(TraceEventModel.event_type == "error")
                    )
                )
                .scalars()
                .all()
            )
            self.assertFalse(trip_rows)
            self.assertEqual(len(error_rows), 1)
            self.assertIsNone(error_rows[0].trip_id)


if __name__ == "__main__":
    unittest.main()
