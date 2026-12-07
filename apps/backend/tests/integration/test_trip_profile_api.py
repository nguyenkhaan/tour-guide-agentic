"""UC-01 HTTP, workflow, state and trace through an isolated shared-dev schema."""

import unittest
from dataclasses import replace
from datetime import date, datetime
from unittest.mock import patch
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from sqlalchemy import select

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.harness.contract import HarnessModelDecision
from src.agentic.workflows.harness.graph import build_harness_workflow
from src.agentic.workflows.intake.contract import TripProfileExtraction
from src.app import app
from src.core.setting import get_settings
from src.models.trace_events import TraceEventModel
from src.models.trip_states import TripStateModel
from src.services.destination_registry import DestinationRegistry
from tests.auth_helpers import (
    SYNTHETIC_ACCESS_MATERIAL,
    SYNTHETIC_REFRESH_MATERIAL,
    make_access_token,
)
from tests.integration.base import IsolatedSupabaseIntegrationTestCase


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


def extraction_for(route: str, destination_id: str = "da-lat") -> TripProfileExtraction:
    if route == "unsupported":
        return TripProfileExtraction(requested_destination="Bangkok")
    values = {
        "destination_id": destination_id,
        "requested_destination": "Đà Lạt" if destination_id == "da-lat" else "Nha Trang",
        "travelers": {"adults": 2},
        "budget_vnd": {"total": 5_000_000},
    }
    if route == "plan":
        values.update(start_date=date(2026, 12, 1), end_date=date(2026, 12, 3))
    return TripProfileExtraction.model_validate(values)


class DemoHarnessModel:
    def structured(self, schema: type[HarnessModelDecision]) -> RunnableLambda:
        async def invoke(_messages):
            return schema(ready_for_validation=True)

        return RunnableLambda(invoke)


class DemoWeatherHttp:
    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.timeout = False

    async def request(self, _method, _url, *, source, params):
        self.calls.append(params)
        if self.timeout:
            raise ToolError("timeout", source, True)
        day = params["start_date"]
        return {
            "timezone": params["timezone"],
            "hourly_units": {
                "temperature_2m": "°C",
                "precipitation": "mm",
                "weather_code": "wmo code",
            },
            "hourly": {
                "time": [f"{day}T{hour:02}:00" for hour in range(24)],
                "temperature_2m": [22.0] * 24,
                "precipitation": [0.0] * 24,
                "weather_code": [1] * 24,
            },
        }


class TripProfileApiIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        await self.create_test_users("user-a", "user-b")
        settings = replace(
            get_settings(),
            access_secret=SYNTHETIC_ACCESS_MATERIAL,
            refresh_secret=SYNTHETIC_REFRESH_MATERIAL,
        )
        self.settings_patch = patch(
            "src.modules.auth.auth_service.get_settings", return_value=settings
        )
        self.settings_patch.start()
        self.middleware_settings_patch = patch("src.app.get_settings", return_value=settings)
        self.middleware_settings_patch.start()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        self.middleware_settings_patch.stop()
        self.settings_patch.stop()
        await super().asyncTearDown()

    def headers(self, subject: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {make_access_token(subject, 'user')}"}

    async def create(
        self, route: str, subject: str = "user-a", destination_id: str | None = None
    ) -> httpx.Response:
        with patch(
            "src.modules.trip_profile.trip_profile_service.create_agent_runtime",
            side_effect=fake_runtime(extraction_for(route, destination_id or "da-lat")),
        ):
            body = {"request_text": "Synthetic trip request"}
            if destination_id is not None:
                body["destination_id"] = destination_id
            return await self.client.post(
                "/api/trips",
                headers=self.headers(subject),
                json=body,
            )

    async def test_api_profile_drives_harness_with_destination_fixture_and_trace(self) -> None:
        registry = DestinationRegistry()
        weather_http = DemoWeatherHttp()
        weather = WeatherForecastTool(registry, weather_http)

        for destination_id in ("da-lat", "nha-trang"):
            with self.subTest(destination_id=destination_id):
                response = await self.create("plan", destination_id=destination_id)
                self.assertEqual(response.status_code, 201, response.text)
                profile = response.json()
                self.assertEqual(profile["profile"]["route"], "plan")
                self.assertEqual(profile["destination_id"], destination_id)
                context = AuthenticatedRunContext(
                    user_id="user-a",
                    trip_id=UUID(profile["trip_id"]),
                    run_id=UUID(profile["run_id"]),
                    destination_id=profile["destination_id"],
                )
                async with self.test_sessionmaker() as session:
                    runtime = AgentRuntime(
                        context=context,
                        model=DemoHarnessModel(),
                        trace=TraceRecorder(context, DatabaseTraceSink(session, "user-a")),
                        model_provider="test-provider",
                        model_name="test-model",
                    )
                    workflow = build_harness_workflow(
                        runtime,
                        AgentToolRegistry(registry, PoiSearchTool(registry), weather),
                        SkillRegistry(),
                    )
                    today = datetime.now(ZoneInfo(registry.get(destination_id).timezone)).date()
                    result = await workflow.run(today)
                    await session.commit()

                    self.assertEqual(result.status, "requires_planner_validation")
                    self.assertEqual(result.weather_status, "available")
                    self.assertTrue(result.poi_ids)
                    self.assertTrue(
                        all(
                            poi_id.startswith(destination_id + ":poi:") for poi_id in result.poi_ids
                        )
                    )
                    events = (
                        (
                            await session.execute(
                                select(TraceEventModel)
                                .where(
                                    TraceEventModel.run_id == profile["run_id"],
                                    TraceEventModel.user_id == "user-a",
                                    TraceEventModel.destination_id == destination_id,
                                )
                                .order_by(TraceEventModel.created_at)
                            )
                        )
                        .scalars()
                        .all()
                    )
                    self.assertTrue(all(event.trip_id == context.trip_id for event in events))
                    types = [event.event_type for event in events]
                    self.assertLess(types.index("model_call"), types.index("skill_call"))
                    skill = next(event for event in events if event.event_type == "skill_call")
                    self.assertEqual(skill.payload["skill_name"], "itinerary-planning")
                    self.assertTrue(skill.payload["skill_version"])
                    tool_events = [event for event in events if event.event_type == "tool_call"]
                    self.assertEqual(
                        [event.payload["tool_name"] for event in tool_events],
                        ["search_poi", "get_weather_forecast"],
                    )
                    self.assertEqual(
                        len(weather_http.calls), 1 if destination_id == "da-lat" else 2
                    )
                    edges = [
                        event.node
                        for event in events
                        if event.event_type == "workflow_step"
                        and event.payload.get("action") == "edge"
                    ]
                    self.assertEqual(edges, ["load_skill", "prepare_facts", "generate_result"])
                    self.assertEqual(events[-1].node, "harness_result")
                    self.assertEqual(
                        events[-1].payload["data_status"], "requires_planner_validation"
                    )

        self.assertNotEqual(weather_http.calls[0]["latitude"], weather_http.calls[1]["latitude"])

    async def test_harness_weather_timeout_preserves_api_profile(self) -> None:
        response = await self.create("plan")
        self.assertEqual(response.status_code, 201, response.text)
        profile = response.json()
        registry = DestinationRegistry()
        weather_http = DemoWeatherHttp()
        weather_http.timeout = True
        context = AuthenticatedRunContext(
            user_id="user-a",
            trip_id=UUID(profile["trip_id"]),
            run_id=UUID(profile["run_id"]),
            destination_id=profile["destination_id"],
        )
        async with self.test_sessionmaker() as session:
            runtime = AgentRuntime(
                context=context,
                model=DemoHarnessModel(),
                trace=TraceRecorder(context, DatabaseTraceSink(session, "user-a")),
                model_provider="test-provider",
                model_name="test-model",
            )
            workflow = build_harness_workflow(
                runtime,
                AgentToolRegistry(
                    registry, PoiSearchTool(registry), WeatherForecastTool(registry, weather_http)
                ),
                SkillRegistry(),
            )
            result = await workflow.run(datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date())
            await session.commit()
            self.assertEqual(result.weather_status, "unavailable")
            self.assertEqual(result.status, "requires_planner_validation")
            trip = await session.get(TripStateModel, context.trip_id)
            self.assertEqual(trip.version, 1)
            self.assertEqual(trip.state_json["profile"], profile["profile"])
            events = (
                (
                    await session.execute(
                        select(TraceEventModel).where(
                            TraceEventModel.run_id == profile["run_id"],
                            TraceEventModel.event_type == "tool_call",
                        )
                    )
                )
                .scalars()
                .all()
            )
            self.assertEqual(len(weather_http.calls), 1)
            self.assertTrue(any(event.payload.get("code") == "unavailable" for event in events))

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
