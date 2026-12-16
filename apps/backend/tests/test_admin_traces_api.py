"""Unit tests for read-only admin trace inspection endpoint (/api/admin/traces)."""

from __future__ import annotations

import unittest
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.app import app
from src.db import get_db
from src.models.trace_events import TraceEventModel
from src.modules.operations.operations_dependency import get_operations_service
from src.modules.operations.operations_service import OperationsService


class _FakeScalars:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)


class _FakeResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalars(self) -> _FakeScalars:
        return _FakeScalars(self._rows)


class _FakeTraceSession:
    def __init__(self, rows: list[TraceEventModel]) -> None:
        self._rows = rows

    async def execute(self, _statement: Any, *_args: Any, **_kwargs: Any) -> _FakeResult:
        now = datetime.now(UTC)
        active = [row for row in self._rows if row.expires_at > now]
        return _FakeResult(active)


def _event(
    *,
    run_id: str,
    node: str,
    event_type: str,
    created_at: datetime,
    feature: str = "unknown",
    destination_id: str | None = "da-lat",
    trip_id: UUID | None = None,
    user_id: str | None = "user-demo-1",
    payload: dict[str, Any] | None = None,
    expired: bool = False,
) -> TraceEventModel:
    return TraceEventModel(
        event_id=uuid4(),
        run_id=run_id,
        feature=feature,
        trip_id=trip_id,
        user_id=user_id,
        destination_id=destination_id,
        node=node,
        event_type=event_type,
        payload=payload or {"status": "success", "duration_ms": 12.5},
        created_at=created_at,
        expires_at=created_at + (timedelta(days=-1) if expired else timedelta(days=14)),
    )


class AdminTracesApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._previous_overrides = app.dependency_overrides.copy()

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self._previous_overrides)

    def _client_with_rows(self, rows: list[TraceEventModel]) -> TestClient:
        session = cast(AsyncSession, _FakeTraceSession(rows))

        async def db_override() -> AsyncIterator[AsyncSession]:
            yield session

        app.dependency_overrides[get_db] = db_override
        app.dependency_overrides[get_operations_service] = lambda: OperationsService(session)
        return TestClient(app, raise_server_exceptions=False)

    def test_groups_events_by_run_id_preserves_full_payload_and_tags_shared_uc02_uc06_run(
        self,
    ) -> None:
        now = datetime.now(UTC)
        trip_id = uuid4()
        run_plan_review = str(uuid4())
        run_chat = str(uuid4())
        run_memory = str(uuid4())

        rows = [
            _event(
                run_id=run_plan_review,
                trip_id=trip_id,
                node="gather_facts",
                feature="itinerary",
                event_type="tool_call",
                created_at=now - timedelta(seconds=30),
                payload={
                    "status": "success",
                    "duration_ms": 42.0,
                    "tool_name": "get_poi",
                    "permission": "read",
                    "arguments_redacted": {"poi_id": "da-lat:poi:003"},
                    "result_summary": {"price_status": "verified"},
                },
            ),
            _event(
                run_id=run_plan_review,
                trip_id=trip_id,
                node="safety_reviewer",
                feature="itinerary",
                event_type="review_finding",
                created_at=now - timedelta(seconds=20),
                payload={
                    "status": "success",
                    "duration_ms": 120.5,
                    "decision": "request_changes",
                    "rule": "weather_hazard_rain",
                    "violation_refs": ["day1-slot1"],
                    "round": 1,
                    "input_tokens": 500,
                    "output_tokens": 120,
                    "api_cost_usd": 0.0012,
                },
            ),
            _event(
                run_id=run_chat,
                destination_id="nha-trang",
                node="assistant_chat_respond",
                feature="chatbot",
                event_type="model_call",
                created_at=now - timedelta(seconds=10),
                payload={
                    "status": "success",
                    "duration_ms": 800.0,
                    "model": "openai/gpt-4.1-mini",
                    "input_tokens": 300,
                    "output_tokens": 80,
                    "api_cost_usd": 0.0005,
                },
            ),
            _event(
                run_id=run_memory,
                destination_id="da-lat",
                node="validate_draft",
                feature="memory",
                event_type="validator_run",
                created_at=now - timedelta(seconds=5),
                payload={
                    "status": "success",
                    "duration_ms": 15.0,
                    "rule": "memory_preference_confirmation_required",
                },
            ),
            _event(
                run_id=str(uuid4()),
                node="intake",
                event_type="workflow_step",
                created_at=now - timedelta(days=20),
                expired=True,
            ),
        ]

        with self._client_with_rows(rows) as client:
            response = client.get("/api/admin/traces")

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["total_runs"], 3)
        self.assertEqual(body["total_events"], 4)
        self.assertEqual(body["uc_counts"]["all"], 3)
        self.assertEqual(body["uc_counts"]["UC-02"], 1)
        self.assertEqual(body["uc_counts"]["UC-06"], 1)
        self.assertEqual(body["uc_counts"]["UC-07"], 1)
        self.assertEqual(body["uc_counts"]["other"], 1)

        by_run = {item["run_id"]: item for item in body["runs"]}
        plan_run = by_run[run_plan_review]
        self.assertEqual(plan_run["use_cases"], ["UC-02", "UC-06"])
        self.assertEqual(plan_run["event_count"], 2)
        self.assertEqual(plan_run["tool_call_count"], 1)
        self.assertEqual(plan_run["total_input_tokens"], 500)
        self.assertEqual(plan_run["total_output_tokens"], 120)
        self.assertAlmostEqual(plan_run["total_api_cost_usd"], 0.0012, places=6)
        self.assertEqual(
            plan_run["events"][0]["payload"]["arguments_redacted"], {"poi_id": "da-lat:poi:003"}
        )
        self.assertEqual(plan_run["events"][0]["matched_use_cases"], ["UC-02"])
        self.assertEqual(plan_run["events"][1]["matched_use_cases"], ["UC-02", "UC-06"])
        self.assertEqual(plan_run["events"][1]["payload"]["violation_refs"], ["day1-slot1"])

        self.assertEqual(by_run[run_chat]["use_cases"], ["other"])
        self.assertEqual(by_run[run_memory]["use_cases"], ["UC-07"])

    def test_filters_by_uc_and_destination_while_keeping_full_run_events_and_uc_counts(
        self,
    ) -> None:
        now = datetime.now(UTC)
        run_shared = str(uuid4())
        run_uc03 = str(uuid4())

        rows = [
            _event(
                run_id=run_shared,
                destination_id="da-lat",
                node="draft_itinerary",
                feature="itinerary",
                event_type="model_call",
                created_at=now - timedelta(seconds=20),
            ),
            _event(
                run_id=run_shared,
                destination_id="da-lat",
                node="budget_checker",
                feature="itinerary",
                event_type="review_finding",
                created_at=now - timedelta(seconds=15),
            ),
            _event(
                run_id=run_uc03,
                destination_id="nha-trang",
                node="narration_generate",
                feature="narration",
                event_type="model_call",
                created_at=now - timedelta(seconds=10),
            ),
        ]

        with self._client_with_rows(rows) as client:
            uc06 = client.get("/api/admin/traces", params={"uc": "UC-06"})
            uc02 = client.get("/api/admin/traces", params={"uc": "UC-02"})
            nt = client.get("/api/admin/traces", params={"destination_id": "nha-trang"})

        self.assertEqual(uc06.status_code, 200)
        self.assertEqual([r["run_id"] for r in uc06.json()["runs"]], [run_shared])
        self.assertEqual(len(uc06.json()["runs"][0]["events"]), 2)
        self.assertEqual(uc06.json()["uc_counts"]["UC-03"], 1)

        self.assertEqual(uc02.status_code, 200)
        self.assertEqual([r["run_id"] for r in uc02.json()["runs"]], [run_shared])

        self.assertEqual(nt.status_code, 200)
        self.assertEqual([r["run_id"] for r in nt.json()["runs"]], [run_uc03])
        self.assertEqual(nt.json()["uc_counts"]["UC-03"], 1)
        self.assertEqual(nt.json()["uc_counts"]["UC-06"], 0)

    def test_feature_owns_classification_even_when_node_or_event_type_is_misleading(self) -> None:
        now = datetime.now(UTC)
        chatbot_run = str(uuid4())
        incident_run = str(uuid4())
        unknown_run = str(uuid4())
        rows = [
            _event(
                run_id=chatbot_run,
                feature="chatbot",
                node="safety_reviewer",
                event_type="review_finding",
                created_at=now - timedelta(seconds=3),
            ),
            _event(
                run_id=incident_run,
                feature="incident",
                node="memory_write",
                event_type="compaction",
                created_at=now - timedelta(seconds=2),
            ),
            _event(
                run_id=unknown_run,
                node="narration_generate",
                event_type="model_call",
                created_at=now - timedelta(seconds=1),
            ),
        ]
        with self._client_with_rows(rows) as client:
            response = client.get("/api/admin/traces")
        self.assertEqual(response.status_code, 200, response.text)
        by_run = {run["run_id"]: run for run in response.json()["runs"]}
        self.assertEqual(by_run[chatbot_run]["use_cases"], ["other"])
        self.assertEqual(by_run[incident_run]["use_cases"], ["UC-04", "UC-07"])
        self.assertEqual(by_run[unknown_run]["use_cases"], ["other"])

    def test_uc07_is_tagged_by_memory_node_rule_or_tool_inside_other_features(self) -> None:
        now = datetime.now(UTC)
        narration_run = str(uuid4())
        planner_run = str(uuid4())
        plain_run = str(uuid4())
        rows = [
            _event(
                run_id=narration_run,
                feature="narration",
                node="get_user_preferences",
                event_type="tool_call",
                payload={"status": "success", "tool_name": "get_user_preferences"},
                created_at=now - timedelta(seconds=3),
            ),
            _event(
                run_id=planner_run,
                feature="itinerary",
                node="validate_draft",
                event_type="validator_run",
                payload={"status": "success", "rule": "memory_constraint_conflict"},
                created_at=now - timedelta(seconds=2),
            ),
            _event(
                run_id=plain_run,
                feature="narration",
                node="narration_generate",
                event_type="model_call",
                created_at=now - timedelta(seconds=1),
            ),
        ]
        with self._client_with_rows(rows) as client:
            response = client.get("/api/admin/traces", params={"uc": "UC-07"})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual({run["run_id"] for run in body["runs"]}, {narration_run, planner_run})
        self.assertEqual(body["uc_counts"]["UC-07"], 2)
        self.assertEqual(body["uc_counts"]["UC-03"], 2)
        self.assertEqual(len(body["runs"][0]["events"]), 1)


if __name__ == "__main__":
    unittest.main()
