"""Trace summary contract, safe projection and request-scoped queries."""

import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.app import app
from src.modules.trip.trip_dependency import get_trip_service
from src.modules.trip.trip_dto import TraceSummaryItem, project_trace_summary_event
from src.modules.trip.trip_service import MAX_TRACE_EVENTS, TripService
from tests.auth_helpers import bearer_headers, use_synthetic_auth


class TraceSummaryTests(unittest.IsolatedAsyncioTestCase):
    def test_paginated_trace_preserves_rich_metadata_without_private_payload(self):
        event = self.event(
            attempt=2,
            retry_count=1,
            input_tokens=7,
            raw_prompt="private-marker",
            rule="private-marker",
        )
        item = TraceSummaryItem.from_event(event)
        self.assertIsNotNone(item.summary)
        self.assertEqual(item.summary.retry_count, 1)
        self.assertEqual(item.summary.input_tokens, 7)
        self.assertNotIn("private-marker", item.model_dump_json())
        self.assertNotIn('"payload"', item.model_dump_json())
        event.node = "private-marker"
        self.assertNotIn("private-marker", TraceSummaryItem.from_event(event).model_dump_json())
        event.payload = ["private-marker"]
        legacy = TraceSummaryItem.from_event(event)
        self.assertIsNone(legacy.summary.input_tokens)
        event.run_id = "private-marker"
        legacy = TraceSummaryItem.from_event(event)
        self.assertIsNone(legacy.run_id)
        self.assertIsNone(legacy.summary)

    def test_legacy_summary_labels_share_paginated_redaction(self):
        event = self.event(tool_name="private_marker", rule="private_marker")
        event.node = "private_marker"
        event.run_id = "private_marker"
        summary = project_trace_summary_event(event).model_dump_json()
        self.assertNotIn("private_marker", summary)
        self.assertIn('"node":"unknown"', summary)
        self.assertIn('"run_id":"unknown"', summary)

    def setUp(self):
        self.trip_id = uuid4()
        self.run_id = str(uuid4())
        self.db = MagicMock()
        self.service = TripService(self.db)
        self.service.get_trip = AsyncMock(
            return_value=SimpleNamespace(trip_id=self.trip_id, destination_id="da-lat")
        )

    def event(self, **payload):
        return SimpleNamespace(
            event_id=uuid4(),
            run_id=self.run_id,
            trip_id=self.trip_id,
            node="draft_itinerary",
            event_type="model_call",
            created_at=datetime.now(UTC),
            payload={"status": "success", "duration_ms": 12, **payload},
        )

    async def test_projects_only_safe_fields_and_keeps_missing_cost_unknown(self):
        result = MagicMock()
        result.all.return_value = [
            self.event(
                input_tokens=10,
                raw_prompt="private",
                approval_token="private",
                latitude=12.345678,
                data_status="private text",
                duration_ms=-1,
                rule="SYNTHETIC_PRIVATE_DIAGNOSIS",
            )
        ]
        self.db.scalars = AsyncMock(return_value=result)
        summary = await self.service.get_trace_summary(
            "user-a", destination_id="da-lat", trip_id=self.trip_id
        )
        body = summary.model_dump(mode="json")
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(body["items"][0]["input_tokens"], 10)
        self.assertIsNone(body["items"][0]["duration_ms"])
        self.assertIsNone(body["total_api_cost_usd"])
        self.assertEqual(body["cost_status"], "unavailable")
        self.assertNotIn("private", str(body))
        self.assertIsNone(body["items"][0]["rule"])
        self.assertNotIn("payload", body["items"][0])
        sql = str(self.db.scalars.call_args.args[0])
        for field in ("user_id", "destination_id", "expires_at"):
            self.assertIn(field, sql)

    async def test_legacy_run_id_is_redacted_in_summary_header(self):
        row = self.event(tool_name="private_marker")
        row.run_id = "private_marker"
        result = MagicMock()
        result.all.return_value = [row]
        self.db.scalars = AsyncMock(return_value=result)
        summary = await self.service.get_trace_summary(
            "user-a", destination_id="da-lat", run_id="private_marker"
        )
        self.assertNotIn("private_marker", summary.model_dump_json())
        self.assertEqual(summary.run_id, "unknown")

    async def test_requires_an_identifier(self):
        with self.assertRaises(HTTPException) as raised:
            await self.service.get_trace_summary("user-a", destination_id="da-lat")
        self.assertEqual(raised.exception.status_code, 422)
        self.db.scalars.assert_not_called()

    async def test_technical_role_is_checked_before_reading(self):
        with self.assertRaises(HTTPException) as raised:
            await self.service.get_trace_summary(
                "user-a",
                destination_id="da-lat",
                run_id=self.run_id,
                technical=True,
                actor_role="user",
            )
        self.assertEqual(raised.exception.status_code, 403)
        self.db.scalars.assert_not_called()

    async def test_technical_audit_failure_prevents_response(self):
        result = MagicMock()
        row = self.event()
        row.user_id = "user-b"
        result.all.return_value = [row]
        self.db.scalars = AsyncMock(return_value=result)
        self.db.commit = AsyncMock(side_effect=RuntimeError("synthetic audit failure"))
        self.db.rollback = AsyncMock()
        with self.assertRaisesRegex(RuntimeError, "synthetic audit failure"):
            await self.service.get_trace_summary(
                "admin-a",
                destination_id="da-lat",
                run_id=self.run_id,
                technical=True,
                actor_role="admin",
            )
        self.db.rollback.assert_awaited_once()

    async def test_truncation_keeps_newest_events_in_chronological_order_without_total(self):
        rows = [self.event(api_cost_usd=0.01) for _ in range(MAX_TRACE_EVENTS + 1)]
        result = MagicMock()
        result.all.return_value = list(reversed(rows))
        self.db.scalars = AsyncMock(return_value=result)
        summary = await self.service.get_trace_summary(
            "user-a", destination_id="da-lat", trip_id=self.trip_id
        )
        self.assertTrue(summary.truncated)
        self.assertEqual([e.event_id for e in summary.items], [e.event_id for e in rows[1:]])
        self.assertIsNone(summary.total_api_cost_usd)
        self.assertEqual(summary.cost_status, "incomplete")

    async def test_missing_attempt_cost_keeps_total_unknown(self):
        result = MagicMock()
        result.all.return_value = [self.event(api_cost_usd=0.01), self.event()]
        self.db.scalars = AsyncMock(return_value=result)
        summary = await self.service.get_trace_summary(
            "user-a", destination_id="da-lat", trip_id=self.trip_id
        )
        self.assertIsNone(summary.total_api_cost_usd)
        self.assertEqual(summary.cost_status, "incomplete")

    async def test_feature_run_detail_scopes_owner_and_preserves_redaction(self):
        row = self.event(raw_prompt="private-marker", api_cost_usd=0.02)
        row.feature = "chatbot"
        row.trip_id = None
        row.destination_id = None
        result = MagicMock()
        result.all.return_value = [row]
        self.db.scalars = AsyncMock(return_value=result)

        detail = await self.service.get_feature_trace_run("user-a", UUID(self.run_id))
        self.assertEqual(detail.feature, "chatbot")
        self.assertIsNone(detail.trip_id)
        self.assertIsNone(detail.destination_id)
        self.assertNotIn("private-marker", detail.model_dump_json())
        sql = str(self.db.scalars.call_args.args[0])
        for field in ("user_id", "expires_at", "deleted_at", "destination_id"):
            self.assertIn(field, sql)

    async def test_feature_run_list_filters_feature_and_owner(self):
        group = SimpleNamespace(
            run_id=self.run_id,
            started_at=datetime.now(UTC),
            ended_at=datetime.now(UTC),
            event_count=1,
        )
        grouped_result = MagicMock()
        grouped_result.all.return_value = [group]
        self.db.execute = AsyncMock(return_value=grouped_result)
        row = self.event()
        row.feature = "itinerary"
        row.destination_id = "da-lat"
        result = MagicMock()
        result.all.return_value = [row]
        self.db.scalars = AsyncMock(return_value=result)

        page = await self.service.list_feature_trace_runs("user-a", "itinerary", limit=20, offset=0)
        self.assertEqual(page.items[0].feature, "itinerary")
        self.assertEqual(str(page.items[0].run_id), self.run_id)
        self.assertIn("user_id", str(self.db.execute.call_args.args[0]))
        self.assertIn("feature", str(self.db.execute.call_args.args[0]))


class TraceSummaryHttpTests(unittest.TestCase):
    def setUp(self):
        use_synthetic_auth(self)
        self.client = TestClient(app)
        self.service = MagicMock()
        app.dependency_overrides[get_trip_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.pop, get_trip_service)

    def test_summary_requires_authentication(self):
        response = self.client.get("/api/trips/trace-summary?destination_id=da-lat")
        self.assertEqual(response.status_code, 401)
        self.assertIn("timestamp", response.json())

    def test_feature_run_routes_require_authentication(self):
        self.assertEqual(self.client.get("/api/trips/trace-runs?feature=chatbot").status_code, 401)
        self.assertEqual(self.client.get(f"/api/trips/trace-runs/{uuid4()}").status_code, 401)

    def test_openapi_has_explicit_redacted_dto(self):
        schema = self.client.get("/openapi.json").json()
        operation = schema["paths"]["/api/trips/trace-summary"]["get"]
        self.assertIn("TraceSummaryResponse", str(operation["responses"]["200"]))
        self.assertNotIn(
            "payload", schema["components"]["schemas"]["TraceSummaryEvent"]["properties"]
        )

    def test_missing_ids_returns_validation_envelope(self):
        response = self.client.get(
            "/api/trips/trace-summary?destination_id=da-lat", headers=bearer_headers("user-a")
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["path"], "/api/trips/trace-summary")
