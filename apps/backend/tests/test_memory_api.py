"""Memory API/service tests with synthetic data and a transactional session double."""

import copy
import json
import unittest
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import Select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.memory.contract import UserPreferenceMemoryItem, UserPreferenceSnapshot
from src.agentic.memory.reader import MemoryReader
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.state.planning import PlanningState
from src.agentic.workflows.planning.nodes.draft_itinerary import build_planner_input
from src.app import app
from src.db import get_db
from src.models.memory_items import MemoryItemModel
from src.modules.memory.memory_service import MemoryService, MemoryWriteReceipts
from src.shared.trip_profile_dto import TripProfile
from tests.auth_helpers import bearer_headers, use_synthetic_auth
from tests.test_memory_dtos import content
from tests.test_planner_agent_refactor import (
    _FakeQueryResult,
    _FakeScalars,
    _InMemoryReadSession,
    _two_day_state,
)


class MemorySession(_InMemoryReadSession):
    def __init__(self) -> None:
        super().__init__(now=datetime.now(UTC))
        self.saved: list[MemoryItemModel] = []
        self.fail_flush = False
        self.rollbacks = 0

    def add(self, row: MemoryItemModel) -> None:
        self.memories.append(row)

    async def delete(self, row: MemoryItemModel) -> None:
        self.memories.remove(row)

    async def flush(self) -> None:
        if self.fail_flush:
            raise OperationalError("synthetic statement", {}, RuntimeError("synthetic unavailable"))

    async def commit(self) -> None:
        self.saved = copy.deepcopy(self.memories)

    async def rollback(self) -> None:
        self.rollbacks += 1
        self.memories = copy.deepcopy(self.saved)

    async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> _FakeQueryResult:
        if not isinstance(statement, Select):
            return _FakeQueryResult(
                []
            )  # pg_advisory_xact_lock, exercised against PG in integration.
        return await super().execute(statement, *args, **kwargs)

    async def scalars(self, statement: Any, *args: Any, **kwargs: Any) -> _FakeScalars:
        rows = self._rows_for(statement)
        if getattr(statement, "_order_by_clauses", ()):
            rows.sort(key=lambda row: (-row.created_at.timestamp(), row.memory_id))
        if getattr(statement, "_limit_clause", None) is not None:
            rows = rows[: statement._limit_clause.value]
        return _FakeScalars(rows)


class MemoryApiTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.db = MemorySession()

        async def session_override() -> AsyncIterator[AsyncSession]:
            yield cast(AsyncSession, self.db)

        app.dependency_overrides[get_db] = session_override
        self.addCleanup(app.dependency_overrides.pop, get_db, None)
        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)

    def headers(self, user: str = "synthetic-memory-a", key: str | None = None) -> dict[str, str]:
        return {**bearer_headers(user), "Idempotency-Key": key or str(uuid4())}

    def create(
        self,
        body: dict[str, Any] | None = None,
        *,
        user: str = "synthetic-memory-a",
        key: str | None = None,
    ):
        return self.client.post(
            "/api/memory", json=body or content(), headers=self.headers(user, key)
        )

    def test_crud_preserves_owner_scope_and_increments_concurrency_timestamp(self) -> None:
        created = self.create()
        self.assertEqual(created.status_code, 201, created.text)
        row = created.json()
        self.assertNotIn("user_id", row)
        self.assertEqual(
            datetime.fromisoformat(row["expires_at"]) - datetime.fromisoformat(row["updated_at"]),
            timedelta(days=90),
        )
        path = f"/api/memory/{row['memory_id']}"
        self.assertEqual(self.client.get(path, headers=self.headers()).json(), row)
        updated = self.client.put(
            path,
            json={
                **content(),
                "value": {"preferred_pace": "packed"},
                "expected_updated_at": row["updated_at"],
            },
            headers=self.headers(),
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertNotEqual(updated.json()["updated_at"], row["updated_at"])
        self.assertEqual(updated.json()["created_at"], row["created_at"])
        stale = self.client.put(
            path,
            json={**content(), "expected_updated_at": row["updated_at"]},
            headers=self.headers(),
        )
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(self.client.delete(path, headers=self.headers()).status_code, 204)
        self.assertEqual(self.client.get(path, headers=self.headers()).status_code, 404)
        self.assertEqual(self.client.get("/api/memory", headers=self.headers()).json()["items"], [])

    def test_cross_user_read_update_delete_and_list_never_expose_owner_a(self) -> None:
        row = self.create().json()
        path = f"/api/memory/{row['memory_id']}"
        foreign = self.headers("synthetic-memory-b")
        self.assertEqual(self.client.get(path, headers=foreign).status_code, 404)
        self.assertEqual(
            self.client.put(
                path, json={**content(), "expected_updated_at": row["updated_at"]}, headers=foreign
            ).status_code,
            404,
        )
        self.assertEqual(self.client.delete(path, headers=foreign).status_code, 404)
        self.assertEqual(self.client.get("/api/memory", headers=foreign).json()["items"], [])
        self.assertEqual(self.client.get(path, headers=self.headers()).status_code, 200)

    def test_scope_filter_includes_global_and_only_matching_destination(self) -> None:
        self.assertEqual(self.create().status_code, 201)
        for destination in ("da-lat", "nha-trang"):
            body = {
                **content("general_note"),
                "scope": "destination",
                "destination_id": destination,
            }
            self.assertEqual(self.create(body).status_code, 201)
        all_items = self.client.get("/api/memory", headers=self.headers()).json()["items"]
        self.assertEqual(len(all_items), 3)
        for destination in ("da-lat", "nha-trang"):
            result = self.client.get(
                "/api/memory", params={"destination_id": destination}, headers=self.headers()
            )
            self.assertEqual(len(result.json()["items"]), 2)
            self.assertTrue(
                all(row["destination_id"] in (None, destination) for row in result.json()["items"])
            )

    def test_cursor_is_stable_and_bound_to_owner_and_destination(self) -> None:
        for index in range(3):
            self.assertEqual(
                self.create(
                    {
                        **content("general_note"),
                        "value": {"note": f"Ưu tiên chụp ảnh lúc {index + 7} giờ"},
                    }
                ).status_code,
                201,
            )
        response = self.client.get("/api/memory?limit=1", headers=self.headers()).json()
        seen = {response["items"][0]["memory_id"]}
        cursor = response["next_cursor"]
        for params, user in (
            ({"cursor": cursor, "destination_id": "da-lat"}, "synthetic-memory-a"),
            ({"cursor": cursor}, "synthetic-memory-b"),
            ({"cursor": cursor + "tampered"}, "synthetic-memory-a"),
        ):
            self.assertEqual(
                self.client.get(
                    "/api/memory", params=params, headers=self.headers(user)
                ).status_code,
                422,
            )
        while response["has_more"]:
            response = self.client.get(
                "/api/memory",
                params={"limit": 1, "cursor": response["next_cursor"]},
                headers=self.headers(),
            ).json()
            memory_id = response["items"][0]["memory_id"]
            self.assertNotIn(memory_id, seen)
            seen.add(memory_id)
        self.assertEqual(len(seen), 3)

    def test_duplicate_is_normalized_but_conflicting_pace_requires_explicit_put(self) -> None:
        first = self.create(content("food_preference")).json()
        raw = content("food_preference")
        raw["value"]["cuisine_or_dish"] = "  SYNTHETIC   DISH "
        duplicate = self.create(raw)
        self.assertEqual(duplicate.status_code, 201, duplicate.text)
        self.assertEqual(duplicate.json()["memory_id"], first["memory_id"])
        raw["value"]["preference"] = "like"
        self.assertEqual(self.create(raw).status_code, 409)
        self.assertEqual(self.create().status_code, 201)
        self.assertEqual(
            self.create({**content(), "value": {"preferred_pace": "packed"}}).status_code, 409
        )

    def test_same_pace_without_optional_details_reuses_existing_memory_without_erasing_it(
        self,
    ) -> None:
        original = self.create().json()  # relaxed with an explicitly verified walking limit
        incoming = {**content(), "value": {"preferred_pace": "relaxed"}}
        repeated = self.create(incoming)
        self.assertEqual(repeated.status_code, 201, repeated.text)
        self.assertEqual(repeated.json(), original)
        self.assertEqual(len(self.db.saved), 1)

    def test_delete_then_recreate_with_fresh_key_does_not_keep_a_business_conflict(self) -> None:
        original = self.create().json()
        path = f"/api/memory/{original['memory_id']}"
        self.assertEqual(self.client.delete(path, headers=self.headers()).status_code, 204)
        self.assertEqual(self.client.get("/api/memory", headers=self.headers()).json()["items"], [])
        recreated = self.create({**content(), "value": {"preferred_pace": "relaxed"}})
        self.assertEqual(recreated.status_code, 201, recreated.text)
        self.assertNotEqual(recreated.json()["memory_id"], original["memory_id"])
        self.assertIsNone(recreated.json()["value"]["max_walking_km_per_day"])

    def test_optional_fact_compatibility_does_not_allow_sensitivity_changes_or_real_conflicts(
        self,
    ) -> None:
        original = self.create().json()
        partial = {**content(), "value": {"preferred_pace": "relaxed"}}
        changed_classification = self.create(
            {**partial, "sensitivity": "sensitive", "consent_to_sensitive_storage": True}
        )
        self.assertEqual(changed_classification.status_code, 409)
        self.assertEqual(
            self.create({**content(), "value": {"preferred_pace": "packed"}}).status_code, 409
        )
        self.assertEqual(
            self.create(
                {**content(), "value": {"preferred_pace": "relaxed", "max_walking_km_per_day": 5}}
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.get(f"/api/memory/{original['memory_id']}", headers=self.headers()).json(),
            original,
        )

    def test_sensitive_consent_has_30_day_ttl_and_rejects_downgrade(self) -> None:
        sensitive_note = {
            **content("general_note"),
            "sensitivity": "sensitive",
            "consent_to_sensitive_storage": True,
        }
        self.assertEqual(self.create(sensitive_note).status_code, 201)
        self.assertEqual(self.create(content("general_note")).status_code, 422)
        body = {**content("dietary_allergy"), "consent_to_sensitive_storage": True}
        row = self.create(body).json()
        self.assertEqual(
            datetime.fromisoformat(row["expires_at"]) - datetime.fromisoformat(row["consent_at"]),
            timedelta(days=30),
        )
        self.assertEqual(self.create(content("dietary_allergy")).status_code, 422)
        path = f"/api/memory/{row['memory_id']}"
        self.assertEqual(
            self.client.put(
                path,
                json={**content(), "expected_updated_at": row["updated_at"]},
                headers=self.headers(),
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.put(
                path,
                json={**content("dietary_allergy"), "expected_updated_at": row["updated_at"]},
                headers=self.headers(),
            ).status_code,
            422,
        )

    def test_unknown_destinations_and_cross_destination_or_missing_pois_are_rejected(self) -> None:
        for body in (
            {**content(), "scope": "destination", "destination_id": "unsupported-city"},
            {**content("visited_poi"), "destination_id": "nha-trang"},
            {
                **content("visited_poi"),
                "value": {"poi_id": "da-lat:poi:synthetic-missing", "visited_date": "2026-01-01"},
            },
        ):
            self.assertEqual(self.create(body).status_code, 422)
        self.assertEqual(
            self.client.get(
                "/api/memory?destination_id=unsupported-city", headers=self.headers()
            ).status_code,
            422,
        )
        response = self.create(content("visited_poi"))
        self.assertEqual(response.status_code, 201, response.text)

    def test_private_identifiers_coordinates_and_disguised_health_are_not_persisted(self) -> None:
        for note in (
            "Tôi bị dị ứng với món này",
            "Synthetic email person@example.test",
            "Synthetic location geo:private",
            "Synthetic tọa độ tại nhà",
            "Synthetic medical condition",
        ):
            response = self.create({**content("general_note"), "value": {"note": note}})
            self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(self.db.saved, [])

    def test_expired_memory_is_hidden_before_purge_and_cannot_be_updated(self) -> None:
        row = self.create().json()
        expired = self.db.memories[0]
        expired.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        self.db.saved = copy.deepcopy(self.db.memories)
        path = f"/api/memory/{row['memory_id']}"
        self.assertEqual(self.client.get(path, headers=self.headers()).status_code, 404)
        self.assertEqual(self.client.get("/api/memory", headers=self.headers()).json()["items"], [])
        self.assertEqual(
            self.client.put(
                path,
                json={**content(), "expected_updated_at": row["updated_at"]},
                headers=self.headers(),
            ).status_code,
            404,
        )

    def test_idempotent_replay_never_extends_ttl_and_changed_payload_conflicts(self) -> None:
        key = str(uuid4())
        first = self.create(key=key).json()
        self.assertEqual(self.create(key=key).json(), first)
        self.assertEqual(
            self.create(
                {**content(), "source": "Người dùng tự thêm trong Hồ sơ."}, key=key
            ).status_code,
            409,
        )
        path = f"/api/memory/{first['memory_id']}"
        update_key = str(uuid4())
        payload = {
            **content(),
            "expected_updated_at": first["updated_at"],
            "value": {"preferred_pace": "moderate"},
        }
        updated = self.client.put(path, json=payload, headers=self.headers(key=update_key))
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(
            self.client.put(path, json=payload, headers=self.headers(key=update_key)).json(),
            updated.json(),
        )
        self.assertEqual(self.client.delete(path, headers=self.headers()).status_code, 204)
        self.assertEqual(self.create(key=key).status_code, 404)

    def test_write_failure_rolls_back_without_returning_internal_details(self) -> None:
        self.db.fail_flush = True
        response = self.create()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.db.saved, [])
        self.assertGreater(self.db.rollbacks, 0)
        self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})
        self.assertNotIn("synthetic statement", response.text)

    def test_auth_owner_injection_bad_cursor_and_missing_write_key(self) -> None:
        self.assertEqual(self.client.get("/api/memory").status_code, 401)
        self.assertEqual(
            self.create({**content(), "user_id": "synthetic-memory-b"}).status_code, 422
        )
        for query in ("user_id=synthetic-memory-b", "limit=0", "limit=101", "cursor=malformed"):
            self.assertEqual(
                self.client.get(f"/api/memory?{query}", headers=self.headers()).status_code, 422
            )
        self.assertEqual(
            self.client.post(
                "/api/memory", json=content(), headers=bearer_headers("synthetic-memory-a")
            ).status_code,
            422,
        )

    def test_openapi_declares_real_routes_response_shapes_and_write_key(self) -> None:
        schema = self.client.get("/openapi.json").json()
        for path, methods in {
            "/api/memory": ("get", "post"),
            "/api/memory/{memory_id}": ("get", "put", "delete"),
        }.items():
            for method in methods:
                operation = schema["paths"][path][method]
                self.assertTrue(operation["security"])
                self.assertIn("401", operation["responses"])
        self.assertIn("/api/memory/proposals/{proposal_id}/confirm", schema["paths"])
        parameters = schema["paths"]["/api/memory"]["post"]["parameters"]
        self.assertTrue(any(p["name"] == "Idempotency-Key" and p["required"] for p in parameters))


class MemoryReaderCrudTests(unittest.IsolatedAsyncioTestCase):
    def test_private_memory_and_dietary_tags_do_not_enter_the_model_prompt(self) -> None:
        marker = "synthetic-private-memory-marker"
        prefs = UserPreferenceSnapshot(
            locale="vi",
            dietary_tags=(marker,),
            profile_preferences={"note": marker},
            active_memories=(
                UserPreferenceMemoryItem(
                    memory_id=uuid4(),
                    scope="global",
                    kind="dietary_allergy",
                    sensitivity="sensitive",
                    value={"item": marker},
                    source=marker,
                ),
            ),
        )
        state: PlanningState = {
            "profile": TripProfile.model_validate(_two_day_state()["profile"]),
            "trip_id": uuid4(),
            "round": 1,
            "feedback": [],
            "user_preferences": prefs,
        }
        prompt = build_planner_input(state)
        self.assertNotIn(marker, prompt)
        public_prefs = json.loads(prompt)["user_preferences"]
        self.assertEqual(set(public_prefs), {"default_budget_vnd", "locale"})

    async def test_deleted_memory_is_not_loaded_for_a_new_run(self) -> None:
        db = MemorySession()
        service = MemoryService(cast(AsyncSession, db), receipts=MemoryWriteReceipts())
        from src.shared.memory_dto import CreateMemoryRequest

        created = await service.create(
            "synthetic-memory-a", CreateMemoryRequest.model_validate(content()), str(uuid4())
        )
        await service.delete("synthetic-memory-a", created.memory_id)
        context = AuthenticatedRunContext(
            user_id="synthetic-memory-a", trip_id=uuid4(), destination_id="da-lat"
        )
        snapshot = await MemoryReader(cast(AsyncSession, db)).read_user_preferences(context)
        self.assertEqual(snapshot.active_memories, ())


if __name__ == "__main__":
    unittest.main()
