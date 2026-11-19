"""Offline auth, isolation, race, vetted POIs and bounded suggestion workflow tests."""

import unittest
from datetime import date
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.poi_catalog import read_pois
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent, TracePayload
from src.agentic.workflows.suggestions.graph import (
    SuggestionChoice,
    SuggestionsAgent,
    SuggestionSelection,
)
from src.app import app
from src.db import get_db
from src.modules.trip_profile.trip_suggestions_dto import (
    CreateTripSuggestionsRequest,
    TripSuggestionsResponse,
)
from src.modules.trip_profile.trip_suggestions_service import TripSuggestionsService
from src.services.destination_registry import DestinationRegistry
from tests.auth_helpers import bearer_headers, use_synthetic_auth

SERVICE = "src.modules.trip_profile.trip_suggestions_service"
GRAPH = "src.agentic.workflows.suggestions.graph"
TRIP_ID = UUID("00000000-0000-4000-8000-000000000001")


def plan_profile(destination: str = "da-lat") -> dict[str, Any]:
    return {
        "destination_id": destination,
        "start_date": str(date(2026, 12, 1)),
        "end_date": str(date(2026, 12, 3)),
        "travelers": {"adults": 2},
        "budget_vnd": {"total": 3_000_000},
        "interests": ["nature"],
        "language": "vi",
        "route": "plan",
    }


def row_for(
    *,
    version: int = 2,
    destination: str | None = "da-lat",
    route: str = "plan",
    language: str = "vi",
) -> SimpleNamespace:
    profile = plan_profile(destination or "da-lat")
    profile["destination_id"] = destination
    profile["route"] = route
    profile["language"] = language
    if route == "unsupported":
        profile["requested_destination"] = "outside scope"
    return SimpleNamespace(
        trip_id=TRIP_ID,
        destination_id=destination,
        version=version,
        state_json={"profile": profile},
    )


class FakeDb:
    def __init__(self, *rows: SimpleNamespace | None) -> None:
        self.rows = list(rows)
        self.calls = 0
        self.rollbacks = 0
        self.commits = 0

    async def execute(self, statement: Any) -> Any:
        self.calls += 1
        row = self.rows[min(self.calls - 1, len(self.rows) - 1)]
        return SimpleNamespace(scalar_one_or_none=lambda: row)

    async def rollback(self) -> None:
        self.rollbacks += 1

    async def commit(self) -> None:
        self.commits += 1


class TripSuggestionsServiceTests(unittest.IsolatedAsyncioTestCase):
    async def run_service(
        self,
        db: FakeDb,
        *,
        version: int = 2,
        choices: list[SuggestionChoice] | None = None,
        model_error: Exception | None = None,
        spy: dict[str, Any] | None = None,
    ) -> TripSuggestionsResponse:
        agent = SimpleNamespace(choose=AsyncMock(return_value=choices or []))
        sink = AsyncMock()
        if spy is not None:
            spy.update(agent=agent, sink=sink)
        if model_error is not None:
            agent.choose.side_effect = model_error
        if spy is not None and spy.get("emit_model_event"):

            async def emit_model_event(_facts: Any, _ids: Any) -> list[SuggestionChoice]:
                await spy["buffer"](
                    TraceEvent(
                        run_id=spy["context"].run_id,
                        trip_id=TRIP_ID,
                        user_id="user-a",
                        destination_id="da-lat",
                        node="suggestions_model",
                        event_type="model_call",
                        payload=TracePayload(status="success", duration_ms=1),
                    )
                )
                return []

            agent.choose.side_effect = emit_model_event

        def runtime(**kwargs: Any) -> SimpleNamespace:
            if spy is not None:
                spy["buffer"] = kwargs["trace_sink"]
                spy["context"] = kwargs["context"]
            return SimpleNamespace()

        with (
            patch(f"{SERVICE}.create_agent_runtime", side_effect=runtime),
            patch(f"{SERVICE}.SuggestionsAgent", return_value=agent),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=sink),
        ):
            response = await TripSuggestionsService(db).suggest(  # type: ignore[arg-type]
                TRIP_ID, CreateTripSuggestionsRequest(expected_version=version), "user-a"
            )
        return response

    async def test_ready_uses_real_vetted_poi_metadata_and_keeps_trip_unchanged(self) -> None:
        row = row_for()
        original = row.state_json.copy()
        db = FakeDb(row, row)
        response = await self.run_service(
            db,
            choices=[
                SuggestionChoice(
                    poi_id="da-lat:poi:004", reason="Phù hợp với sở thích thiên nhiên."
                )
            ],
        )
        self.assertEqual(response.status, "available")
        self.assertEqual(response.items[0].name, "Hồ Tuyền Lâm")
        self.assertTrue(str(response.items[0].source_url).startswith("https://"))
        self.assertEqual((response.profile_version, row.version, row.state_json), (2, 2, original))
        self.assertEqual(db.calls, 2)
        self.assertGreaterEqual(db.rollbacks, 1)
        self.assertEqual(db.commits, 1)

    async def test_model_returns_no_suggestions(self) -> None:
        response = await self.run_service(FakeDb(row_for(), row_for()))
        self.assertEqual((response.status, response.items), ("none", []))

    async def test_stale_version_conflicts_before_model(self) -> None:
        db = FakeDb(row_for())
        with self.assertRaises(HTTPException) as caught:
            await self.run_service(db, version=1)
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(db.calls, 1)

    async def test_missing_or_other_owner_and_deleted_or_expired_are_404(self) -> None:
        # The live/owner predicates are part of the SELECT. A missing SELECT result
        # represents wrong owner, deleted or expired trips identically.
        for _ in ("owner", "deleted", "expired", "missing"):
            with self.subTest(_=_), self.assertRaises(HTTPException) as caught:
                await self.run_service(FakeDb(None))
            self.assertEqual(caught.exception.status_code, 404)

    async def test_change_during_model_conflicts_and_commits_redacted_trace(self) -> None:
        db = FakeDb(row_for(), row_for(version=3))
        spy: dict[str, Any] = {}
        with self.assertRaises(HTTPException) as caught:
            await self.run_service(db, spy=spy)
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(db.commits, 1)
        saved = [call.args[0] for call in spy["sink"].await_args_list]
        self.assertEqual(saved[-1].payload.code, "conflict")
        self.assertEqual(saved[-1].trip_id, TRIP_ID)

    async def test_change_of_destination_during_model_conflicts(self) -> None:
        db = FakeDb(row_for(), row_for(destination="nha-trang"))
        spy: dict[str, Any] = {}
        with self.assertRaises(HTTPException) as caught:
            await self.run_service(db, spy=spy)
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(db.commits, 1)
        saved = [call.args[0] for call in spy["sink"].await_args_list]
        self.assertTrue(saved)
        self.assertTrue(all(event.trip_id is None for event in saved))
        self.assertTrue(all(event.destination_id == "da-lat" for event in saved))

    async def test_model_events_also_survive_version_conflict(self) -> None:
        db = FakeDb(row_for(), row_for(version=3))
        spy: dict[str, Any] = {"emit_model_event": True}
        with self.assertRaises(HTTPException):
            await self.run_service(db, spy=spy)
        saved = [call.args[0] for call in spy["sink"].await_args_list]
        self.assertEqual([event.event_type for event in saved], ["model_call", "error"])

    async def test_excludes_named_vetted_poi_without_leaking_constraint_to_model(self) -> None:
        row = row_for()
        row.state_json["profile"]["hard_constraints"] = ["Không ghé địa điểm Hồ Tuyền Lâm"]
        spy: dict[str, Any] = {}
        response = await self.run_service(FakeDb(row, row), spy=spy)
        self.assertEqual(response.status, "none")
        facts, allowed_ids = spy["agent"].choose.await_args.args
        self.assertNotIn("da-lat:poi:004", allowed_ids)
        self.assertNotIn("da-lat:poi:004", [poi["poi_id"] for poi in facts["candidates"]])
        self.assertNotIn("hard_constraints", facts)
        self.assertNotIn("Hồ Tuyền Lâm", str(facts))

    async def test_unknown_sensitive_constraint_requires_clarification(self) -> None:
        row = row_for()
        row.state_json["profile"]["hard_constraints"] = ["Tôi bị dị ứng đậu phộng"]
        spy: dict[str, Any] = {}
        response = await self.run_service(FakeDb(row, row), spy=spy)
        self.assertEqual(response.status, "needs_clarification")
        spy["agent"].choose.assert_not_awaited()
        self.assertNotIn("đậu phộng", str(spy["sink"].await_args_list))

    async def test_vetted_poi_after_first_thirty_is_visible(self) -> None:
        registry = DestinationRegistry()
        approved = next(p for p in read_pois(registry, "da-lat") if p.poi_id == "da-lat:poi:004")
        first_thirty = [
            approved.model_copy(
                update={"poi_id": f"da-lat:poi:unknown-{i}", "license": "unapproved"}
            )
            for i in range(30)
        ]
        last = approved.model_copy(update={"poi_id": "da-lat:poi:after-30"})
        with patch(f"{SERVICE}.read_pois", return_value=(*first_thirty, last)):
            candidates = await TripSuggestionsService(FakeDb())._vetted_candidates(  # type: ignore[arg-type]
                registry, "da-lat"
            )
        self.assertEqual([poi.poi_id for poi in candidates], ["da-lat:poi:after-30"])

    async def test_no_model_for_clarification_or_unsupported(self) -> None:
        for route, expected in (
            ("ask_user", "needs_clarification"),
            ("unsupported", "unsupported"),
        ):
            row = row_for(route=route, destination=None)
            response = await self.run_service(FakeDb(row, row))
            self.assertEqual((response.status, response.items), (expected, []))

    async def test_known_disabled_destination(self) -> None:
        row = row_for(destination="da-lat")
        registry = SimpleNamespace(is_known_disabled=lambda _: True)
        with patch(f"{SERVICE}.DestinationRegistry", return_value=registry):
            response = await self.run_service(FakeDb(row, row))
        self.assertEqual(response.status, "temporarily_unavailable")

    async def test_disabled_during_model_discards_stale_suggestions(self) -> None:
        row = row_for()
        db = FakeDb(row, row)
        disabled_registry = SimpleNamespace(is_known_disabled=lambda _: True)
        with patch(
            f"{SERVICE}.DestinationRegistry",
            side_effect=[DestinationRegistry(), disabled_registry],
        ):
            response = await self.run_service(
                db,
                choices=[SuggestionChoice(poi_id="da-lat:poi:004", reason="Thiên nhiên")],
            )
        self.assertEqual((response.status, response.items), ("temporarily_unavailable", []))
        self.assertEqual(db.commits, 1)

    async def test_model_timeout_schema_or_configuration_failure_is_503(self) -> None:
        for error in (
            ToolError("timeout", "model"),
            ToolError("invalid_data", "model"),
        ):
            db = FakeDb(row_for(), row_for())
            with self.subTest(error=error.code), self.assertRaises(HTTPException) as caught:
                await self.run_service(db, model_error=error)
            self.assertEqual(caught.exception.status_code, 503)
            self.assertEqual(db.commits, 1)  # Redacted error trace only.

    async def test_empty_vetted_candidates_skips_model(self) -> None:
        row = row_for()
        with patch.object(
            TripSuggestionsService, "_vetted_candidates", new_callable=AsyncMock
        ) as load:
            load.return_value = []
            result = await self.run_service(FakeDb(row, row))
        self.assertEqual(result.status, "none")


class SuggestionsGraphTests(unittest.IsolatedAsyncioTestCase):
    async def test_invalid_and_duplicate_ids_are_repaired_at_most_twice(self) -> None:
        trace = TraceRecorder(
            AuthenticatedRunContext(user_id="user-a", trip_id=uuid4(), destination_id="da-lat"),
            AsyncMock(),
        )
        runtime = SimpleNamespace(trace=trace)
        facts = {"language": "en", "candidates": [{"poi_id": "da-lat:poi:004"}]}
        invalid = SuggestionSelection(
            items=[SuggestionChoice(poi_id="nha-trang:poi:001", reason="no")]
        )
        valid = SuggestionSelection(
            items=[SuggestionChoice(poi_id="da-lat:poi:004", reason="nature")]
        )
        with patch(f"{GRAPH}.invoke_structured_model", new_callable=AsyncMock) as invoke:
            invoke.side_effect = [SimpleNamespace(output=invalid), SimpleNamespace(output=valid)]
            result = await SuggestionsAgent(runtime).choose(facts, ["da-lat:poi:004"])  # type: ignore[arg-type]
            self.assertEqual(len(result), 1)
            self.assertEqual(invoke.await_count, 2)
        with patch(f"{GRAPH}.invoke_structured_model", new_callable=AsyncMock) as invoke:
            invoke.return_value = SimpleNamespace(output=invalid)
            with self.assertRaises(ToolError) as caught:
                await SuggestionsAgent(runtime).choose(facts, ["da-lat:poi:004"])  # type: ignore[arg-type]
            self.assertEqual(caught.exception.code, "unavailable")
            self.assertEqual(invoke.await_count, 3)

    async def test_provider_error_does_not_retry_or_return_false_none(self) -> None:
        runtime = SimpleNamespace()
        with patch(
            f"{GRAPH}.invoke_structured_model", side_effect=ToolError("timeout", "model")
        ) as invoke:
            with self.assertRaises(ToolError):
                await SuggestionsAgent(runtime).choose({}, ["da-lat:poi:001"])  # type: ignore[arg-type]
            self.assertEqual(invoke.call_count, 1)


class TripSuggestionsEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)

    def test_authenticated_endpoint_returns_vetted_suggestions(self) -> None:
        row = row_for()
        db = FakeDb(row, row)
        original = row.state_json.copy()

        async def fake_db():
            yield db

        app.dependency_overrides[get_db] = fake_db
        try:
            with (
                patch(f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace()),
                patch(f"{SERVICE}.SuggestionsAgent") as agent_type,
                patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
                TestClient(app) as client,
            ):
                agent_type.return_value.choose = AsyncMock(
                    return_value=[SuggestionChoice(poi_id="da-lat:poi:004", reason="Thiên nhiên")]
                )
                response = client.post(
                    f"/api/trips/{TRIP_ID}/suggestions",
                    headers=bearer_headers("user-a"),
                    json={"expected_version": 2},
                )
            self.assertEqual(response.status_code, 200)
            body = response.json()
            self.assertEqual((body["status"], body["profile_version"]), ("available", 2))
            self.assertEqual(body["items"][0]["poi_id"], "da-lat:poi:004")
            self.assertEqual(row.state_json, original)
            self.assertEqual((row.version, db.commits), (2, 1))
        finally:
            app.dependency_overrides.pop(get_db, None)

    def test_openapi_security_and_strict_schema(self) -> None:
        schema = app.openapi()
        operation = schema["paths"]["/api/trips/{trip_id}/suggestions"]["post"]
        self.assertTrue(operation["security"])
        self.assertIn("503", operation["responses"])
        request = schema["components"]["schemas"]["CreateTripSuggestionsRequest"]
        self.assertEqual(request["additionalProperties"], False)
        self.assertEqual(request["required"], ["expected_version"])
        self.assertNotIn("user_id", request["properties"])

    def test_jwt_missing_and_payload_invalid_use_shared_error_envelope(self) -> None:
        async def fake_db():
            yield SimpleNamespace()

        app.dependency_overrides[get_db] = fake_db
        try:
            with TestClient(app) as client:
                unauthenticated = client.post(
                    f"/api/trips/{TRIP_ID}/suggestions", json={"expected_version": 2}
                )
                malformed = client.post(
                    f"/api/trips/{TRIP_ID}/suggestions",
                    headers=bearer_headers("user-a"),
                    json={"expected_version": 0, "user_id": "user-b"},
                )
            self.assertEqual(unauthenticated.status_code, 401)
            self.assertEqual(malformed.status_code, 422)
            for response in (unauthenticated, malformed):
                self.assertEqual(set(response.json()), {"path", "detail", "timestamp"})
        finally:
            app.dependency_overrides.pop(get_db, None)

    def test_response_rejects_nonavailable_items_and_duplicate_ids(self) -> None:
        base = {
            "trip_id": TRIP_ID,
            "run_id": uuid4(),
            "profile_version": 2,
            "destination_id": "da-lat",
            "message": "ok",
        }
        suggestion = {
            "poi_id": "da-lat:poi:004",
            "name": "Hồ Tuyền Lâm",
            "reason": "nature",
        }
        with self.assertRaises(ValidationError):
            TripSuggestionsResponse(**base, status="none", items=[suggestion])
        with self.assertRaises(ValidationError):
            TripSuggestionsResponse(**base, status="available", items=[suggestion, suggestion])


if __name__ == "__main__":
    unittest.main()
