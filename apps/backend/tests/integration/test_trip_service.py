"""PS2.3.1 integration tests for the trip module against the isolated schema.

Covers trip state CRUD, compare-and-swap on ``version``, owner and destination
isolation for state/trace/approval/alert/summary, cascade with the trip,
summary snapshots from a stale version and the retention procedure.
"""

import asyncio
import json
import uuid
from datetime import UTC, datetime, timedelta
from time import perf_counter
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.app import app
from src.modules.trip.trip_service import TripService
from tests.integration.base import IsolatedSupabaseIntegrationTestCase


class TripServiceIntegrationTestCase(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.user_a = f"trip-a-{uuid.uuid4().hex[:8]}"
        self.user_b = f"trip-b-{uuid.uuid4().hex[:8]}"
        await self.create_test_users(self.user_a, self.user_b)

    # ------------------------------------------------------------------ helpers

    async def service_call(self, method: str, *args: Any, **kwargs: Any) -> Any:
        """Run one TripService method in its own request-like session."""
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            return await getattr(TripService(session), method)(*args, **kwargs)

    async def assert_http_error(self, status_code: int, method: str, *args: Any, **kwargs: Any):
        with self.assertRaises(HTTPException) as ctx:
            await self.service_call(method, *args, **kwargs)
        self.assertEqual(ctx.exception.status_code, status_code)
        return ctx.exception

    async def execute(self, sql: str, params: dict[str, Any] | None = None) -> Any:
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            result = await session.execute(text(sql), params or {})
            await session.commit()
            return result

    async def assert_db_rejects(self, sql: str, params: dict[str, Any], marker: str) -> None:
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            with self.assertRaises(DBAPIError) as ctx:
                await session.execute(text(sql), params)
            await session.rollback()
        self.assertIn(marker, str(ctx.exception))

    async def planned_trip(self, user_id: str, destination_id: str = "da-lat") -> Any:
        return await self.service_call(
            "create_trip", user_id, destination_id=destination_id, status="planned", title="Trip"
        )

    async def insert_trace(self, trip_id: uuid.UUID, user_id: str, run_id: str) -> None:
        await self.execute(
            "INSERT INTO trace_events (run_id, trip_id, user_id, destination_id, node, event_type) "
            "VALUES (:run, :trip, :user, 'da-lat', 'test_node', 'checkpoint')",
            {"run": run_id, "trip": trip_id, "user": user_id},
        )

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    def bearer(self, user_id: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.create_test_jwt(user_id)}"}

    # ------------------------------------------------------------------ state CRUD

    async def test_feature_trace_runs_include_no_trip_and_enforce_owner(self) -> None:
        run = uuid.uuid4()
        await self.execute(
            "INSERT INTO trace_events (run_id,feature,user_id,destination_id,node,event_type,payload) "
            "VALUES (:run,'chatbot',:owner,NULL,'assistant_chat_respond','model_call',"
            "CAST(:payload AS jsonb))",
            {
                "run": str(run),
                "owner": self.user_a,
                "payload": json.dumps(
                    {"status": "success", "duration_ms": 4, "raw_prompt": "private-marker"}
                ),
            },
        )
        async with self.client() as client:
            listed = await client.get(
                "/api/trips/trace-runs",
                params={"feature": "chatbot"},
                headers=self.bearer(self.user_a),
            )
            self.assertEqual(listed.status_code, 200, listed.text)
            self.assertEqual([item["run_id"] for item in listed.json()["items"]], [str(run)])
            self.assertIsNone(listed.json()["items"][0]["trip_id"])
            self.assertIsNone(listed.json()["items"][0]["destination_id"])
            foreign = await client.get(
                "/api/trips/trace-runs",
                params={"feature": "chatbot"},
                headers=self.bearer(self.user_b),
            )
            self.assertEqual(foreign.json()["items"], [])
            detail = await client.get(
                f"/api/trips/trace-runs/{run}", headers=self.bearer(self.user_a)
            )
            self.assertEqual(detail.status_code, 200, detail.text)
            self.assertEqual(detail.json()["feature"], "chatbot")
            self.assertNotIn("private-marker", detail.text)
            denied = await client.get(
                f"/api/trips/trace-runs/{run}", headers=self.bearer(self.user_b)
            )
            self.assertEqual(denied.status_code, 404)

    async def test_trace_summary_filters_mixed_rows_and_authorizes_technical_reads(self) -> None:
        for destination in ("da-lat", "nha-trang"):
            trip = await self.planned_trip(self.user_a, destination)
            run = uuid.uuid4().hex
            good_id = uuid.uuid4()
            for event_id, owner, dest, event_run, ttl in (
                (good_id, self.user_a, destination, run, 1),
                (uuid.uuid4(), self.user_b, destination, run, 1),
                (
                    uuid.uuid4(),
                    self.user_a,
                    "nha-trang" if destination == "da-lat" else "da-lat",
                    run,
                    1,
                ),
                (uuid.uuid4(), self.user_a, destination, run, -1),
                (uuid.uuid4(), self.user_a, destination, "other-run", 1),
            ):
                await self.execute(
                    "INSERT INTO trace_events(event_id,run_id,trip_id,user_id,destination_id,node,event_type,payload,expires_at) "
                    "VALUES(:id,:run,:trip,:owner,:dest,'get_poi','tool_call',CAST(:payload AS jsonb),"
                    "now()+:ttl*interval '1 day')",
                    {
                        "id": event_id,
                        "run": event_run,
                        "trip": trip.trip_id,
                        "owner": owner,
                        "dest": dest,
                        "ttl": ttl,
                        "payload": json.dumps(
                            {
                                "status": "success",
                                "duration_ms": 1,
                                "raw_prompt": "private",
                                "rule": "private_diagnosis",
                            }
                        ),
                    },
                )
            async with self.client() as client:
                query = {"destination_id": destination, "trip_id": str(trip.trip_id), "run_id": run}
                own = await client.get(
                    "/api/trips/trace-summary", params=query, headers=self.bearer(self.user_a)
                )
                self.assertEqual(own.status_code, 200, own.text)
                self.assertEqual([r["event_id"] for r in own.json()["items"]], [str(good_id)])
                self.assertNotIn("private", own.text)
                denied = await client.get(
                    "/api/trips/trace-summary", params=query, headers=self.bearer(self.user_b)
                )
                self.assertEqual(denied.status_code, 404)
                denied = await client.get(
                    "/api/trips/trace-summary",
                    params={**query, "technical": "true"},
                    headers=self.bearer(self.user_b),
                )
                self.assertEqual(denied.status_code, 403)
                for role in ("operator", "admin"):
                    privileged = await client.get(
                        "/api/trips/trace-summary",
                        params={**query, "technical": "true"},
                        headers={
                            "Authorization": f"Bearer {self.create_test_jwt(self.user_b, role)}"
                        },
                    )
                    self.assertEqual(privileged.status_code, 200, privileged.text)
                    self.assertEqual(
                        [r["event_id"] for r in privileged.json()["items"]], [str(good_id)]
                    )
                audit = (
                    await self.execute(
                        "SELECT count(*) FROM audit_access_logs WHERE action='read_trace_summary' "
                        "AND actor_user_id=:actor AND subject_user_id=:subject AND resource_id=:run",
                        {"actor": self.user_b, "subject": self.user_a, "run": run},
                    )
                ).scalar_one()
                self.assertEqual(audit, 2)
            await self.service_call("delete_trip", self.user_a, trip.trip_id)
            await self.assert_http_error(
                404, "get_trace_summary", self.user_a, destination_id=destination, run_id=run
            )

    async def test_trace_summary_run_without_trip_and_unknown_run(self) -> None:
        run = uuid.uuid4().hex
        await self.execute(
            "INSERT INTO trace_events(run_id,user_id,destination_id,node,event_type,payload) "
            "VALUES(:run,:owner,'da-lat','extract_profile','error',CAST(:payload AS jsonb))",
            {
                "run": run,
                "owner": self.user_a,
                "payload": json.dumps({"status": "error", "duration_ms": 1, "code": "timeout"}),
            },
        )
        result = await self.service_call(
            "get_trace_summary", self.user_a, destination_id="da-lat", run_id=run
        )
        self.assertEqual(result.items[0].code, "timeout")
        self.assertIsNone(result.items[0].trip_id)
        await self.assert_http_error(
            404, "get_trace_summary", self.user_b, destination_id="da-lat", run_id=run
        )
        await self.assert_http_error(
            404, "get_trace_summary", self.user_a, destination_id="nha-trang", run_id=run
        )

    async def test_recorder_persists_redacted_tool_metadata_with_fourteen_day_ttl(self) -> None:
        assert self.test_sessionmaker is not None
        private = "SYNTHETIC_PRIVATE_HEALTH_AND_APPROVAL_CONTENT"
        for destination in ("da-lat", "nha-trang"):
            trip = await self.planned_trip(self.user_a, destination)
            context = AuthenticatedRunContext(
                user_id=self.user_a, trip_id=trip.trip_id, destination_id=destination
            )
            poi = f"{destination}:poi:001"
            async with self.test_sessionmaker() as session:
                recorder = TraceRecorder(context, DatabaseTraceSink(session, self.user_a))
                event_id = await recorder.record(
                    node="get_poi",
                    event_type="tool_call",
                    status="success",
                    started=perf_counter(),
                    metadata={
                        "tool_name": "get_poi",
                        "permission": "read",
                        "raw_prompt": private,
                        "rule": private,
                        "violation_refs": (private,),
                        "arguments_redacted": {
                            "poi_id": poi,
                            "query": private,
                            "approval_id": private,
                        },
                        "result_summary": {"status": "success", "poi_id": poi, "memory": private},
                    },
                )
                await session.commit()
            payload, ttl = (
                await self.execute(
                    "SELECT payload, expires_at-created_at FROM trace_events WHERE event_id=:id",
                    {"id": event_id},
                )
            ).one()
            self.assertEqual(ttl, timedelta(days=14))
            self.assertNotIn(private, json.dumps(payload))
            self.assertEqual(payload["arguments_redacted"], {"poi_id": poi})
            self.assertEqual(payload["result_summary"], {"status": "success", "poi_id": poi})
            async with self.client() as client:
                response = await client.get(
                    "/api/trips/trace-summary",
                    headers=self.bearer(self.user_a),
                    params={
                        "destination_id": destination,
                        "trip_id": str(trip.trip_id),
                        "run_id": str(context.run_id),
                    },
                )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["items"][0]["event_id"], str(event_id))
            for field in ("payload", "arguments_redacted", "result_summary", "user_id", private):
                self.assertNotIn(field, response.text)

    async def test_trace_retention_boundary_uses_fixed_clock(self) -> None:
        trip = await self.planned_trip(self.user_a)
        at = datetime.now(UTC)
        for name, offset in (("expired", -1), ("boundary", 0), ("live", 1)):
            await self.execute(
                "INSERT INTO trace_events(run_id,trip_id,user_id,destination_id,node,event_type,created_at,expires_at) "
                "VALUES(:run,:trip,:owner,'da-lat','test_node','checkpoint',:created,:expiry)",
                {
                    "run": name,
                    "trip": trip.trip_id,
                    "owner": self.user_a,
                    "created": at - timedelta(days=14),
                    "expiry": at + timedelta(microseconds=offset),
                },
            )
        purged = (
            await self.execute("SELECT purged_traces FROM purge_expired_records(:at)", {"at": at})
        ).scalar_one()
        self.assertEqual(purged, 1)
        remaining = (
            (await self.execute("SELECT run_id FROM trace_events ORDER BY run_id")).scalars().all()
        )
        self.assertEqual(remaining, ["boundary", "live"])
        purged = (
            await self.execute(
                "SELECT purged_traces FROM purge_expired_records(:at)",
                {"at": at + timedelta(microseconds=1)},
            )
        ).scalar_one()
        self.assertEqual(purged, 1)

    async def test_create_read_update_delete_trip_state(self) -> None:
        draft = await self.service_call("create_trip", self.user_a)
        self.assertEqual((draft.status, draft.version, draft.destination_id), ("draft", 1, None))

        updated = await self.service_call(
            "update_trip_state",
            self.user_a,
            draft.trip_id,
            expected_version=1,
            state_json={"profile": {"route": "plan"}},
            destination_id="da-lat",
            status="planned",
        )
        self.assertEqual((updated.version, updated.destination_id), (2, "da-lat"))

        fetched = await self.service_call("get_trip", self.user_a, draft.trip_id)
        self.assertEqual(fetched.state_json, {"profile": {"route": "plan"}})
        listed, cursor = await self.service_call("list_trips", self.user_a, limit=10)
        self.assertEqual([trip.trip_id for trip in listed], [draft.trip_id])
        self.assertIsNone(cursor)

        approval = await self.service_call(
            "create_approval",
            self.user_a,
            draft.trip_id,
            action="confirm",
            displayed_price_vnd=150_000,
            idempotency_key="crud-key",
            hold_id="hold-1",
        )
        await self.insert_trace(draft.trip_id, self.user_a, "run-crud")

        path = f"/api/trips/{draft.trip_id}"
        async with self.client() as client:
            for headers, expected in (({}, 401), (self.bearer(self.user_b), 404)):
                denied = await client.delete(path, headers=headers)
                self.assertEqual(denied.status_code, expected, denied.text)
                self.assertEqual(set(denied.json()), {"path", "timestamp", "detail"})
            deleted = await client.delete(path, headers=self.bearer(self.user_a))
            self.assertEqual(deleted.status_code, 204, deleted.text)
            self.assertEqual(deleted.content, b"")
        await self.assert_http_error(404, "get_trip", self.user_a, draft.trip_id)
        rows = (
            await self.execute(
                "SELECT (SELECT status FROM approval_records WHERE approval_id = :aid), "
                "(SELECT count(*) FROM trace_events WHERE trip_id = :tid), "
                "(SELECT deleted_at IS NOT NULL FROM trip_states WHERE trip_id = :tid)",
                {"aid": approval.approval_id, "tid": draft.trip_id},
            )
        ).one()
        self.assertEqual(tuple(rows), ("revoked", 0, True))

    async def test_unsupported_destination_and_invalid_dates_are_rejected(self) -> None:
        await self.assert_http_error(
            422, "create_trip", self.user_a, destination_id="unknown-city", status="planned"
        )
        trip = await self.planned_trip(self.user_a)
        await self.assert_http_error(
            422,
            "update_trip_state",
            self.user_a,
            trip.trip_id,
            expected_version=1,
            state_json={},
            start_date=datetime(2026, 12, 1, tzinfo=UTC).date(),
            end_date=datetime(2026, 12, 9, tzinfo=UTC).date(),
        )

    # ------------------------------------------------------------------ version / resume

    async def test_stale_version_is_rejected(self) -> None:
        trip = await self.planned_trip(self.user_a)
        await self.service_call(
            "update_trip_state", self.user_a, trip.trip_id, expected_version=1, state_json={"a": 1}
        )
        error = await self.assert_http_error(
            409,
            "update_trip_state",
            self.user_a,
            trip.trip_id,
            expected_version=1,
            state_json={"a": 2},
        )
        self.assertIn("reload", error.detail)
        current = await self.service_call("get_trip", self.user_a, trip.trip_id)
        self.assertEqual((current.version, current.state_json), (2, {"a": 1}))

    async def test_two_concurrent_resumes_commit_exactly_once(self) -> None:
        trip = await self.planned_trip(self.user_a)

        async def resume(choice: str) -> int | None:
            try:
                updated = await self.service_call(
                    "update_trip_state",
                    self.user_a,
                    trip.trip_id,
                    expected_version=1,
                    state_json={"choice": choice},
                )
            except HTTPException as error:
                self.assertEqual(error.status_code, 409)
                return None
            return updated.version

        results = await asyncio.gather(resume("first"), resume("second"))
        self.assertEqual(sorted(results, key=lambda v: v is None), [2, None])
        current = await self.service_call("get_trip", self.user_a, trip.trip_id)
        self.assertEqual(current.version, 2)

    async def test_destination_cannot_change_once_set(self) -> None:
        trip = await self.planned_trip(self.user_a)
        await self.assert_http_error(
            409,
            "update_trip_state",
            self.user_a,
            trip.trip_id,
            expected_version=1,
            state_json={},
            destination_id="nha-trang",
        )

    # ------------------------------------------------------------------ owner isolation

    async def test_user_b_cannot_read_or_change_state_trace_or_approval_of_user_a(self) -> None:
        trip = await self.planned_trip(self.user_a)
        approval = await self.service_call(
            "create_approval",
            self.user_a,
            trip.trip_id,
            action="confirm",
            displayed_price_vnd=200_000,
            idempotency_key="iso-key",
            hold_id="hold-iso",
        )
        await self.insert_trace(trip.trip_id, self.user_a, "run-iso")

        self.assertEqual(await self.service_call("list_trips", self.user_b, limit=10), ([], None))
        for method, kwargs in (
            ("get_trip", {}),
            ("update_trip_state", {"expected_version": 1, "state_json": {"stolen": True}}),
            ("delete_trip", {}),
            ("list_trace_events", {}),
            ("list_alerts", {}),
            ("get_summary", {}),
            ("build_run_context", {}),
        ):
            with self.subTest(method=method):
                await self.assert_http_error(404, method, self.user_b, trip.trip_id, **kwargs)
        await self.assert_http_error(
            404,
            "consume_approval",
            self.user_b,
            trip.trip_id,
            approval.approval_id,
            action="confirm",
            current_price_vnd=200_000,
            hold_id="hold-iso",
        )

        traces = await self.service_call("list_trace_events", self.user_a, trip.trip_id)
        self.assertEqual([event.run_id for event in traces], ["run-iso"])
        current = await self.service_call("get_trip", self.user_a, trip.trip_id)
        self.assertEqual((current.version, current.state_json), (1, {}))
        status = (
            await self.execute(
                "SELECT status FROM approval_records WHERE approval_id = :aid",
                {"aid": approval.approval_id},
            )
        ).scalar_one()
        self.assertEqual(status, "pending")

    async def test_http_routes_filter_by_jwt_owner_and_use_error_envelope(self) -> None:
        trip = await self.planned_trip(self.user_a)
        async with self.client() as client:
            own = await client.get("/api/trips", headers=self.bearer(self.user_a))
            other = await client.get("/api/trips", headers=self.bearer(self.user_b))
            foreign = await client.get(
                f"/api/trips/{trip.trip_id}", headers=self.bearer(self.user_b)
            )
            anonymous = await client.get(f"/api/trips/{trip.trip_id}")

        self.assertEqual(own.status_code, 200)
        self.assertEqual([item["trip_id"] for item in own.json()["items"]], [str(trip.trip_id)])
        self.assertNotIn("user_id", own.text)
        self.assertNotIn("state_json", own.text)
        self.assertEqual(other.json(), {"items": [], "next_cursor": None})
        self.assertEqual(foreign.status_code, 404)
        self.assertEqual(set(foreign.json()), {"path", "timestamp", "detail"})
        self.assertEqual(anonymous.status_code, 401)

    async def test_trace_page_owner_destination_expiry_and_redaction(self) -> None:
        trip = await self.planned_trip(self.user_a)
        other_trip = await self.planned_trip(self.user_a)
        run_id = str(uuid.uuid4())
        ids = sorted([uuid.uuid4(), uuid.uuid4()])
        for event_id in ids:
            await self.execute(
                "INSERT INTO trace_events (event_id, run_id, trip_id, user_id, destination_id, "
                "node, event_type, payload, created_at) VALUES (:id, :run, :trip, :user, "
                "'da-lat', 'draft_itinerary', 'model_call', "
                "CAST(:payload AS jsonb), "
                "'2026-11-28T00:00:00Z')",
                {
                    "id": event_id,
                    "run": run_id,
                    "trip": trip.trip_id,
                    "user": self.user_a,
                    "payload": '{"status":"success","duration_ms":15,"prompt":"private-test","provider_request_id":"private-test"}',
                },
            )
        await self.execute(
            "INSERT INTO trace_events (run_id, trip_id, user_id, destination_id, node, event_type, expires_at) "
            "VALUES (:run, :trip, :foreign, 'da-lat', 'private-test', 'checkpoint', now() + interval '1 day'), "
            "(:run, :trip, :owner, 'nha-trang', 'private-test', 'checkpoint', now() + interval '1 day'), "
            "(:run, :trip, :owner, 'da-lat', 'private-test', 'checkpoint', now() - interval '1 day')",
            {"run": run_id, "trip": trip.trip_id, "owner": self.user_a, "foreign": self.user_b},
        )
        path = f"/api/trips/{trip.trip_id}/traces"
        headers = self.bearer(self.user_a)
        async with self.client() as client:
            first = await client.get(path, headers=headers, params={"limit": 1, "run_id": run_id})
            self.assertEqual(first.status_code, 200, first.text)
            first_page = first.json()
            self.assertNotIn("private-test", first.text)
            self.assertEqual(
                set(first_page["items"][0]),
                {
                    "event_id",
                    "run_id",
                    "node",
                    "event_type",
                    "status",
                    "duration_ms",
                    "code",
                    "created_at",
                    "summary",
                },
            )
            self.assertEqual(first_page["items"][0]["event_id"], str(ids[0]))
            self.assertEqual(first_page["items"][0]["duration_ms"], 15)
            cursor = first_page["next_cursor"]
            self.assertIsNotNone(cursor)
            second = await client.get(
                path, headers=headers, params={"limit": 1, "run_id": run_id, "cursor": cursor}
            )
            self.assertEqual(second.status_code, 200)
            self.assertEqual(second.json()["items"][0]["event_id"], str(ids[1]))
            self.assertIsNone(second.json()["next_cursor"])
            self.assertEqual(
                (await client.get(path, headers=self.bearer(self.user_b))).status_code, 404
            )
            self.assertEqual((await client.get(path)).status_code, 401)
            self.assertEqual(
                (await client.get(path, headers=headers, params={"cursor": "bad"})).status_code, 422
            )
            self.assertEqual(
                (
                    await client.get(
                        f"/api/trips/{other_trip.trip_id}/traces",
                        headers=headers,
                        params={"cursor": cursor, "run_id": run_id},
                    )
                ).status_code,
                422,
            )
            self.assertEqual(
                (
                    await client.get(path, headers=headers, params={"run_id": str(uuid.uuid4())})
                ).json()["items"],
                [],
            )

    async def test_review_status_endpoint_returns_empty_or_persisted_owner_scoped_reports(
        self,
    ) -> None:
        empty_trip = await self.planned_trip(self.user_a)
        reviewed_trip = await self.planned_trip(self.user_a)
        await self.service_call(
            "update_trip_state",
            self.user_a,
            reviewed_trip.trip_id,
            expected_version=1,
            state_json={
                "itinerary": {
                    "destination_id": "da-lat",
                    "days": [{"slots": [{"slot_id": "slot-1"}]}],
                },
                "review_round": 1,
                "review_reports": [
                    {
                        "reviewer": "safety_reviewer",
                        "verdict": "request_changes",
                        "findings": [
                            {
                                "slot_ref": "slot-1",
                                "severity": "high",
                                "rule": "restricted_area",
                                "message": "Active restriction.",
                                "suggestion": "Choose another slot.",
                            }
                        ],
                    }
                ],
            },
        )

        async with self.client() as client:
            empty = await client.get(
                f"/api/trips/{empty_trip.trip_id}/reviews", headers=self.bearer(self.user_a)
            )
            reviewed = await client.get(
                f"/api/trips/{reviewed_trip.trip_id}/reviews", headers=self.bearer(self.user_a)
            )
            foreign = await client.get(
                f"/api/trips/{reviewed_trip.trip_id}/reviews", headers=self.bearer(self.user_b)
            )

        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.json()["review_round"], 0)
        self.assertEqual(
            empty.json()["missing_reviewers"],
            ["local_expert", "budget_checker", "safety_reviewer"],
        )
        self.assertEqual(reviewed.status_code, 200)
        self.assertEqual(reviewed.json()["review_round"], 1)
        self.assertEqual(reviewed.json()["reports"][0]["reviewer"], "safety_reviewer")
        self.assertTrue(reviewed.json()["has_high_findings"])
        self.assertNotIn("user_id", reviewed.text)
        self.assertEqual(foreign.status_code, 404)
        self.assertEqual(set(foreign.json()), {"path", "timestamp", "detail"})

    async def test_review_status_endpoint_rejects_trip_without_destination(self) -> None:
        draft = await self.service_call("create_trip", self.user_a)

        async with self.client() as client:
            response = await client.get(
                f"/api/trips/{draft.trip_id}/reviews", headers=self.bearer(self.user_a)
            )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})

    # ------------------------------------------------------------------ approvals

    async def test_approval_is_idempotent_single_use_and_bound_to_price(self) -> None:
        trip = await self.planned_trip(self.user_a)
        request = {
            "action": "confirm",
            "displayed_price_vnd": 300_000,
            "idempotency_key": "pay-key",
            "hold_id": "hold-pay",
        }
        first = await self.service_call("create_approval", self.user_a, trip.trip_id, **request)
        again = await self.service_call("create_approval", self.user_a, trip.trip_id, **request)
        self.assertEqual(first.approval_id, again.approval_id)
        await self.assert_http_error(
            409,
            "create_approval",
            self.user_a,
            trip.trip_id,
            **{**request, "displayed_price_vnd": 999_000},
        )

        consume = {"action": "confirm", "hold_id": "hold-pay"}
        await self.assert_http_error(
            409,
            "consume_approval",
            self.user_a,
            trip.trip_id,
            first.approval_id,
            current_price_vnd=310_000,
            **consume,
        )
        used = await self.service_call(
            "consume_approval",
            self.user_a,
            trip.trip_id,
            first.approval_id,
            current_price_vnd=300_000,
            **consume,
        )
        self.assertEqual(used.status, "consumed")
        self.assertIsNotNone(used.used_at)
        await self.assert_http_error(
            409,
            "consume_approval",
            self.user_a,
            trip.trip_id,
            first.approval_id,
            current_price_vnd=300_000,
            **consume,
        )

    async def test_expired_approval_cannot_be_consumed(self) -> None:
        trip = await self.planned_trip(self.user_a)
        approval_id = (
            await self.execute(
                "INSERT INTO approval_records (user_id, trip_id, destination_id, action, hold_id, "
                "displayed_price_vnd, idempotency_key, created_at, expires_at) "
                "VALUES (:user, :trip, 'da-lat', 'confirm', 'hold-old', 100, 'old-key', "
                "now() - interval '20 minutes', now() - interval '10 minutes') "
                "RETURNING approval_id",
                {"user": self.user_a, "trip": trip.trip_id},
            )
        ).scalar_one()
        await self.assert_http_error(
            409,
            "consume_approval",
            self.user_a,
            trip.trip_id,
            approval_id,
            action="confirm",
            current_price_vnd=100,
            hold_id="hold-old",
        )

    # ------------------------------------------------------------------ alerts and summaries

    async def test_alerts_follow_trip_owner_and_destination(self) -> None:
        trip = await self.planned_trip(self.user_a)
        alert = await self.service_call(
            "create_alert",
            self.user_a,
            trip.trip_id,
            alert_type="rain",
            severity="warning",
            message="Rain expected in the afternoon",
        )
        self.assertEqual((alert.user_id, alert.destination_id), (self.user_a, "da-lat"))

        insert_alert = (
            "INSERT INTO trip_alerts (trip_alert_id, trip_id, user_id, destination_id, alert_type, "
            "severity, message, status, created_at) "
            "VALUES (gen_random_uuid(), :trip, :user, :destination, 'rain', 'info', 'm', 'open', now())"
        )
        await self.assert_db_rejects(
            insert_alert,
            {"trip": trip.trip_id, "user": self.user_b, "destination": "da-lat"},
            "fk_trip_alerts_trip_owner",
        )
        await self.assert_db_rejects(
            insert_alert,
            {"trip": trip.trip_id, "user": self.user_a, "destination": "nha-trang"},
            "fk_trip_alerts_trip_owner",
        )

        path = f"/api/trips/{trip.trip_id}/alerts"
        resolve_path = f"{path}/{alert.trip_alert_id}/resolve"
        async with self.client() as client:
            for headers, expected in (({}, 401), (self.bearer(self.user_b), 404)):
                for denied in (
                    await client.get(path, headers=headers),
                    await client.post(resolve_path, json={"status": "resolved"}, headers=headers),
                ):
                    self.assertEqual(denied.status_code, expected, denied.text)
                    self.assertEqual(set(denied.json()), {"path", "timestamp", "detail"})
            headers = self.bearer(self.user_a)
            listed = await client.get(path, headers=headers, params={"status": "open"})
            self.assertEqual(listed.status_code, 200, listed.text)
            self.assertEqual(
                [item["trip_alert_id"] for item in listed.json()["items"]],
                [str(alert.trip_alert_id)],
            )
            resolved = await client.post(resolve_path, json={"status": "resolved"}, headers=headers)
            self.assertEqual(resolved.status_code, 200, resolved.text)
            self.assertEqual(resolved.json()["status"], "resolved")
            self.assertIsNotNone(resolved.json()["resolved_at"])
            empty = await client.get(path, headers=headers, params={"status": "open"})
            self.assertEqual(empty.status_code, 200, empty.text)
            self.assertEqual(empty.json()["items"], [])
        persisted = await self.service_call(
            "list_alerts", self.user_a, trip.trip_id, status="resolved"
        )
        self.assertEqual([item.trip_alert_id for item in persisted], [alert.trip_alert_id])
        await self.assert_http_error(
            404,
            "resolve_alert",
            self.user_b,
            trip.trip_id,
            alert.trip_alert_id,
            status="dismissed",
        )

    async def test_draft_trip_without_destination_cannot_own_alerts(self) -> None:
        draft = await self.service_call("create_trip", self.user_a)
        await self.assert_http_error(
            409,
            "create_alert",
            self.user_a,
            draft.trip_id,
            alert_type="rain",
            severity="info",
            message="m",
        )

    async def test_summary_rejects_snapshot_from_a_stale_version(self) -> None:
        trip = await self.planned_trip(self.user_a)
        await self.service_call(
            "upsert_summary", self.user_a, trip.trip_id, generated_from_version=1, summary="v1"
        )
        await self.service_call(
            "update_trip_state", self.user_a, trip.trip_id, expected_version=1, state_json={"x": 1}
        )

        await self.assert_http_error(
            409,
            "upsert_summary",
            self.user_a,
            trip.trip_id,
            generated_from_version=1,
            summary="old",
        )
        # The database trigger also rejects a stale snapshot written without the service.
        await self.assert_db_rejects(
            "UPDATE trip_summaries SET summary = 'old' WHERE trip_id = :trip",
            {"trip": trip.trip_id},
            "does not match current trip version",
        )

        summary, current = await self.service_call("get_summary", self.user_a, trip.trip_id)
        self.assertEqual((summary.summary, summary.generated_from_version), ("v1", 1))
        self.assertEqual(current.version, 2)
        fresh = await self.service_call(
            "upsert_summary", self.user_a, trip.trip_id, generated_from_version=2, summary="v2"
        )
        self.assertEqual((fresh.summary, fresh.generated_from_version), ("v2", 2))

        async with self.client() as client:
            response = await client.get(
                f"/api/trips/{trip.trip_id}/summary", headers=self.bearer(self.user_a)
            )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["is_stale"])

    async def test_child_rows_cascade_with_the_trip(self) -> None:
        trip = await self.planned_trip(self.user_a)
        await self.service_call(
            "create_alert",
            self.user_a,
            trip.trip_id,
            alert_type="rain",
            severity="info",
            message="m",
        )
        await self.service_call(
            "upsert_summary", self.user_a, trip.trip_id, generated_from_version=1, summary="s"
        )
        await self.service_call(
            "create_approval",
            self.user_a,
            trip.trip_id,
            action="confirm",
            displayed_price_vnd=1,
            idempotency_key="cascade-key",
            hold_id="hold-c",
        )
        await self.execute("DELETE FROM trip_states WHERE trip_id = :trip", {"trip": trip.trip_id})
        counts = (
            await self.execute(
                "SELECT (SELECT count(*) FROM trip_alerts WHERE trip_id = :trip), "
                "(SELECT count(*) FROM trip_summaries WHERE trip_id = :trip), "
                "(SELECT count(*) FROM approval_records WHERE trip_id = :trip)",
                {"trip": trip.trip_id},
            )
        ).one()
        self.assertEqual(tuple(counts), (0, 0, 0))

    # ------------------------------------------------------------------ retention

    async def test_retention_purges_expired_trip_children_and_old_traces(self) -> None:
        trip = await self.planned_trip(self.user_a)
        await self.service_call(
            "create_alert",
            self.user_a,
            trip.trip_id,
            alert_type="rain",
            severity="info",
            message="m",
        )
        await self.service_call(
            "upsert_summary", self.user_a, trip.trip_id, generated_from_version=1, summary="s"
        )
        await self.insert_trace(trip.trip_id, self.user_a, "run-retention")

        now = datetime.now(UTC)
        after_trace_ttl = (
            await self.execute(
                "SELECT purged_trips, purged_traces FROM purge_expired_records(:at)",
                {"at": now + timedelta(days=15)},
            )
        ).one()
        self.assertEqual(tuple(after_trace_ttl), (0, 1))
        await self.service_call("get_trip", self.user_a, trip.trip_id)

        after_trip_ttl = (
            await self.execute(
                "SELECT purged_trips FROM purge_expired_records(:at)",
                {"at": now + timedelta(days=31)},
            )
        ).scalar_one()
        self.assertEqual(after_trip_ttl, 1)
        counts = (
            await self.execute(
                "SELECT (SELECT count(*) FROM trip_states WHERE trip_id = :trip), "
                "(SELECT count(*) FROM trip_alerts WHERE trip_id = :trip), "
                "(SELECT count(*) FROM trip_summaries WHERE trip_id = :trip)",
                {"trip": trip.trip_id},
            )
        ).one()
        self.assertEqual(tuple(counts), (0, 0, 0))
