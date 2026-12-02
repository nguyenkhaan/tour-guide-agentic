"""Synthetic statement/consent tests. No model/provider or shared database is called."""

import unittest
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.app import app
from src.db import get_db
from src.models.trip_states import TripStateModel
from src.modules.memory.memory_service import MemoryService, MemoryWriteReceipts
from src.modules.memory_proposal.memory_proposal_dependency import get_memory_proposal_service
from src.modules.memory_proposal.memory_proposal_service import (
    MemoryProposalService,
    MemoryProposalStore,
    extract_memory_contents,
    prepare_memory_input,
)
from src.shared.memory_dto import CreateMemoryProposalRequest
from tests.auth_helpers import bearer_headers, make_access_token, use_synthetic_auth
from tests.test_memory_api import MemorySession
from tests.test_memory_dtos import content


class MemoryProposalApiTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.now = datetime.now(UTC)
        self.db = MemorySession()
        self.store = MemoryProposalStore()
        self.memory = MemoryService(
            cast(AsyncSession, self.db), clock=lambda: self.now, receipts=MemoryWriteReceipts()
        )
        self.service = MemoryProposalService(self.memory, store=self.store, clock=lambda: self.now)
        self.headers = bearer_headers("synthetic-proposal-a")
        self.other_headers = bearer_headers("synthetic-proposal-b")

        async def db_override() -> AsyncIterator[AsyncSession]:
            yield cast(AsyncSession, self.db)

        app.dependency_overrides[get_db] = db_override
        app.dependency_overrides[get_memory_proposal_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.pop, get_db, None)
        self.addCleanup(app.dependency_overrides.pop, get_memory_proposal_service, None)
        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)

    def propose(self, statement: str = "Tôi thích lịch trình nhẹ nhàng", **kwargs):
        return self.client.post(
            "/api/memory/proposals", json={"statement": statement, **kwargs}, headers=self.headers
        )

    def confirm(self, proposal_id: str, body: dict | None = None, headers: dict | None = None):
        return self.client.post(
            f"/api/memory/proposals/{proposal_id}/confirm",
            json=body or {},
            headers=headers or self.headers,
        )

    def create_memory(self, kind: str = "pace") -> dict:
        result = self.client.post(
            "/api/memory",
            json=content(kind),
            headers={**self.headers, "Idempotency-Key": str(uuid4())},
        )
        self.assertEqual(result.status_code, 201, result.text)
        return result.json()

    def trip(self) -> TripStateModel:
        row = TripStateModel(
            trip_id=uuid4(),
            user_id="synthetic-proposal-a",
            destination_id="da-lat",
            status="draft",
            version=1,
            state_json={},
            deleted_at=None,
            expires_at=self.now + timedelta(days=1),
        )
        self.db.trips.append(row)
        return row

    def test_intake_trip_without_destination_only_offers_available_choices(self) -> None:
        trip = self.trip()
        trip.destination_id = None
        response = self.propose(trip_id=str(trip.trip_id))
        self.assertEqual(response.status_code, 200, response.text)
        proposal = response.json()["proposals"][0]
        self.assertEqual(proposal["available_actions"], ["save", "discard"])
        self.assertEqual(self.db.saved, [])

    def test_proposal_is_not_memory_until_confirm_and_source_is_preserved(self) -> None:
        result = self.propose()
        self.assertEqual(result.status_code, 200, result.text)
        proposal = result.json()["proposals"][0]
        self.assertEqual(proposal["value"]["preferred_pace"], "relaxed")
        self.assertEqual(proposal["source"], "Tôi thích lịch trình nhẹ nhàng")
        self.assertEqual(self.db.saved, [])
        self.assertEqual(self.client.get("/api/memory", headers=self.headers).json()["items"], [])
        path = f"/api/memory/proposals/{proposal['proposal_id']}"
        retrieved = self.client.get(path, headers=self.headers)
        self.assertEqual(retrieved.status_code, 200, retrieved.text)
        self.assertEqual(retrieved.json(), proposal)
        self.assertEqual(self.db.saved, [])
        self.assertEqual(self.client.get(path).status_code, 401)
        confirmed = self.confirm(proposal["proposal_id"])
        self.assertEqual(confirmed.status_code, 201, confirmed.text)
        row = confirmed.json()
        self.assertEqual(row["source"], proposal["source"])
        self.assertNotIn("user_id", row)
        self.assertEqual(len(self.db.saved), 1)
        self.assertEqual(self.confirm(proposal["proposal_id"]).json(), row)
        entry = self.store._items[UUID(proposal["proposal_id"])]
        self.assertIsNone(entry.proposal)
        self.assertEqual(entry.dependencies, ())

    def test_sensitive_requires_separate_consent_and_ttl_starts_at_confirmation(self) -> None:
        proposal = self.propose("Tôi bị dị ứng với đậu phộng").json()["proposals"][0]
        self.assertTrue(proposal["requires_sensitive_consent"])
        self.assertEqual(proposal["sensitivity"], "sensitive")
        self.assertEqual(self.db.saved, [])
        self.assertEqual(self.confirm(proposal["proposal_id"]).status_code, 422)
        self.now += timedelta(minutes=3)
        confirmed = self.confirm(proposal["proposal_id"], {"consent_to_sensitive_storage": True})
        self.assertEqual(confirmed.status_code, 201, confirmed.text)
        row = confirmed.json()
        self.assertEqual(datetime.fromisoformat(row["consent_at"]), self.now)
        self.assertEqual(datetime.fromisoformat(row["expires_at"]), self.now + timedelta(days=30))
        self.assertEqual(
            self.confirm(
                proposal["proposal_id"], {"consent_to_sensitive_storage": False}
            ).status_code,
            409,
        )

    def test_subset_of_sensitive_memory_requires_consent_without_losing_verified_details(
        self,
    ) -> None:
        saved = self.client.post(
            "/api/memory",
            json={**content(), "sensitivity": "sensitive", "consent_to_sensitive_storage": True},
            headers={**self.headers, "Idempotency-Key": str(uuid4())},
        )
        self.assertEqual(saved.status_code, 201, saved.text)
        proposal = self.propose().json()["proposals"][0]
        self.assertTrue(proposal["requires_sensitive_consent"])
        self.assertEqual(proposal["conflicting_memory_ids"], [])
        self.assertEqual(self.confirm(proposal["proposal_id"]).status_code, 422)
        confirmed = self.confirm(proposal["proposal_id"], {"consent_to_sensitive_storage": True})
        self.assertEqual(confirmed.status_code, 201, confirmed.text)
        self.assertEqual(confirmed.json(), saved.json())

    def test_declining_discards_sensitive_payload_and_never_writes(self) -> None:
        proposal = self.propose("Tôi bị dị ứng với đậu phộng").json()["proposals"][0]
        path = f"/api/memory/proposals/{proposal['proposal_id']}"
        self.assertEqual(self.client.delete(path, headers=self.headers).status_code, 204)
        self.assertNotIn(UUID(proposal["proposal_id"]), self.store._items)
        self.assertEqual(self.client.get(path, headers=self.headers).status_code, 404)
        self.assertEqual(
            self.confirm(
                proposal["proposal_id"], {"consent_to_sensitive_storage": True}
            ).status_code,
            404,
        )
        self.assertEqual(self.db.saved, [])

    def test_other_owner_or_other_login_cannot_access_or_confirm_proposal(self) -> None:
        proposal = self.propose().json()["proposals"][0]
        path = f"/api/memory/proposals/{proposal['proposal_id']}"
        new_login = {"Authorization": f"Bearer {make_access_token('synthetic-proposal-a')}"}
        for headers in (self.other_headers, new_login):
            self.assertEqual(self.client.get(path, headers=headers).status_code, 404)
            self.assertEqual(self.client.delete(path, headers=headers).status_code, 404)
            self.assertEqual(
                self.confirm(proposal["proposal_id"], headers=headers).status_code, 404
            )
        self.assertEqual(self.db.saved, [])

    def test_expired_proposals_cannot_be_confirmed_or_loaded(self) -> None:
        proposal = self.propose().json()["proposals"][0]
        self.now += timedelta(minutes=15)
        self.assertEqual(self.confirm(proposal["proposal_id"]).status_code, 404)
        self.assertNotIn(UUID(proposal["proposal_id"]), self.store._items)
        self.assertEqual(self.db.saved, [])

    def test_per_owner_capacity_is_bounded_without_writing_memory(self) -> None:
        for _ in range(20):
            self.assertEqual(self.propose().status_code, 200)
        self.assertEqual(self.propose().status_code, 503)
        self.assertEqual(len(self.store._items), 20)
        self.assertEqual(self.db.saved, [])

    def test_destination_preference_conflicts_only_with_the_same_destination(self) -> None:
        global_memory = self.create_memory()
        proposed = self.propose("Tôi thích lịch trình dày đặc khi đi Đà Lạt")
        self.assertEqual(proposed.status_code, 200, proposed.text)
        proposal = proposed.json()["proposals"][0]
        self.assertEqual(proposal["conflicting_memory_ids"], [])
        local_memory = self.confirm(proposal["proposal_id"])
        self.assertEqual(local_memory.status_code, 201, local_memory.text)

        change = self.propose("Tôi thích đi chậm ở Đà Lạt")
        self.assertEqual(change.status_code, 200, change.text)
        self.assertEqual(
            change.json()["proposals"][0]["conflicting_memory_ids"],
            [local_memory.json()["memory_id"]],
        )
        self.assertNotEqual(global_memory["memory_id"], local_memory.json()["memory_id"])

        trip = self.trip()
        elsewhere = self.propose("Tôi thích đi chậm ở Nha Trang", trip_id=str(trip.trip_id))
        self.assertEqual(elsewhere.status_code, 200, elsewhere.text)
        item = elsewhere.json()["proposals"][0]
        self.assertEqual(item["destination_id"], "nha-trang")
        self.assertEqual(item["available_actions"], ["save", "discard"])
        self.assertEqual(item["conflicting_memory_ids"], [])

    def test_unsupported_destination_returns_422_without_creating_a_proposal(self) -> None:
        trip = self.trip()
        for statement in (
            "I prefer slow pace in Hue",
            "I really prefer slow pace in hue",
            "I prefer slow pace when visiting Hue",
            "I prefer slow pace when I visit Hue",
            "When visiting Hue, I prefer slow pace",
            "Tôi thích đi chậm ở huế",
            "Tôi thích đi chậm tại Huế",
            "Tôi thích đi chậm khi đi du lịch ở Huế",
            "Tôi thích ăn phở ở Huế",
            "Tôi thích ăn tại Huế",
            "Tôi bị dị ứng với đậu phộng khi đi Huế",
            "Tôi cần lối đi không có bậc thang ở Huế",
            "Tôi đã ghé da-lat:poi:001 ngày 2026-01-01 ở Huế",
            "Hãy ghi nhớ tôi thích chụp ảnh ở Huế",
            "I prefer slow pace in Hue and in Da Lat",
        ):
            with self.subTest(statement=statement):
                response = self.propose(statement, trip_id=str(trip.trip_id))
                self.assertEqual(response.status_code, 422, response.text)
                self.assertEqual(
                    response.json()["detail"],
                    "Please specify a supported destination for the preference",
                )
        self.assertEqual(self.store._items, {})
        self.assertEqual(self.db.saved, [])

    def test_pending_conflict_snapshot_cannot_outlive_its_memory_retention(self) -> None:
        self.create_memory()
        self.db.memories[0].expires_at = self.now + timedelta(minutes=1)
        self.db.saved[0].expires_at = self.db.memories[0].expires_at
        proposal = self.propose("Tôi thích lịch trình dày đặc").json()["proposals"][0]
        self.assertEqual(
            datetime.fromisoformat(proposal["confirmation_expires_at"]),
            self.now + timedelta(minutes=1),
        )
        self.now += timedelta(minutes=2)
        self.assertEqual(self.confirm(proposal["proposal_id"]).status_code, 404)
        self.assertNotIn(UUID(proposal["proposal_id"]), self.store._items)

    def test_new_worker_has_no_pending_payload_and_does_not_reconstruct_it(self) -> None:
        proposal = self.propose().json()["proposals"][0]
        self.service.store = MemoryProposalStore()
        self.assertEqual(self.confirm(proposal["proposal_id"]).status_code, 404)
        self.assertEqual(self.db.saved, [])

    def test_production_cleanup_removes_expired_payload_without_a_request(self) -> None:
        from dataclasses import replace

        proposal = self.propose().json()["proposals"][0]
        entry = self.store._items[UUID(proposal["proposal_id"])]
        production = MemoryProposalStore(auto_cleanup=True)
        production.issue(
            (replace(entry, expires_at=datetime.now(UTC) + timedelta(milliseconds=50)),),
            datetime.now(UTC),
        )
        sweeper = production._sweeper
        if sweeper is not None:
            sweeper.join(timeout=2)
        self.assertEqual(production._items, {})

    def test_confirm_payload_cannot_change_content_owner_or_forge_consent_time(self) -> None:
        proposal = self.propose().json()["proposals"][0]
        for extra in (
            {"value": {"preferred_pace": "packed"}},
            {"user_id": "synthetic-proposal-b"},
            {"consent_at": self.now.isoformat()},
            {"trip_id": str(uuid4())},
        ):
            self.assertEqual(self.confirm(proposal["proposal_id"], extra).status_code, 422)
        self.assertEqual(self.db.saved, [])

    def test_existing_conflict_must_be_explicitly_replaced_with_displayed_version(self) -> None:
        existing = self.create_memory()
        proposal = self.propose("Tôi thích lịch trình dày đặc").json()["proposals"][0]
        self.assertEqual(proposal["conflicting_memory_ids"], [existing["memory_id"]])
        self.assertEqual(proposal["conflicting_memories"][0]["updated_at"], existing["updated_at"])
        self.assertEqual(self.confirm(proposal["proposal_id"]).status_code, 409)
        self.assertEqual(
            self.confirm(
                proposal["proposal_id"],
                {"replace_memory_id": str(uuid4()), "expected_updated_at": existing["updated_at"]},
            ).status_code,
            422,
        )
        result = self.confirm(
            proposal["proposal_id"],
            {
                "replace_memory_id": existing["memory_id"],
                "expected_updated_at": existing["updated_at"],
            },
        )
        self.assertEqual(result.status_code, 201, result.text)
        self.assertEqual(result.json()["memory_id"], existing["memory_id"])
        self.assertEqual(result.json()["value"]["preferred_pace"], "packed")
        self.assertEqual(len(self.db.saved), 1)

    def test_changed_conflict_or_deleted_duplicate_requires_new_proposal(self) -> None:
        existing = self.create_memory()
        proposal = self.propose("Tôi thích lịch trình dày đặc").json()["proposals"][0]
        changed = self.client.put(
            f"/api/memory/{existing['memory_id']}",
            json={
                **content(),
                "expected_updated_at": existing["updated_at"],
                "source": "Người dùng chỉnh sửa trong Hồ sơ.",
            },
            headers={**self.headers, "Idempotency-Key": str(uuid4())},
        )
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(
            self.client.get(
                f"/api/memory/proposals/{proposal['proposal_id']}", headers=self.headers
            ).status_code,
            409,
        )
        result = self.confirm(
            proposal["proposal_id"],
            {
                "replace_memory_id": existing["memory_id"],
                "expected_updated_at": existing["updated_at"],
            },
        )
        self.assertEqual(result.status_code, 409)
        duplicate = self.propose().json()["proposals"][0]
        self.assertEqual(
            self.client.delete(
                f"/api/memory/{existing['memory_id']}", headers=self.headers
            ).status_code,
            204,
        )
        decision = {}
        if duplicate["conflicting_memories"]:
            displayed = duplicate["conflicting_memories"][0]
            decision = {
                "replace_memory_id": displayed["memory_id"],
                "expected_updated_at": displayed["updated_at"],
            }
        self.assertEqual(self.confirm(duplicate["proposal_id"], decision).status_code, 404)
        self.assertEqual(
            self.client.get(
                f"/api/memory/proposals/{duplicate['proposal_id']}", headers=self.headers
            ).status_code,
            404,
        )
        self.assertEqual(self.db.saved, [])

    def test_trip_owner_destination_and_version_are_bound_before_confirm(self) -> None:
        trip = self.trip()
        self.assertEqual(self.propose(trip_id=str(uuid4())).status_code, 404)
        self.assertEqual(
            self.propose(
                trip_id=str(trip.trip_id), scope="destination", destination_id="nha-trang"
            ).status_code,
            404,
        )
        result = self.propose(trip_id=str(trip.trip_id), scope="destination")
        self.assertEqual(result.status_code, 200, result.text)
        proposal = result.json()["proposals"][0]
        self.assertEqual(proposal["destination_id"], "da-lat")
        self.assertEqual(proposal["trip_version"], 1)
        trip.version += 1
        self.assertEqual(self.confirm(proposal["proposal_id"]).status_code, 409)
        trip.version = 1
        trip.destination_id = "nha-trang"
        self.assertEqual(self.confirm(proposal["proposal_id"]).status_code, 409)
        trip.user_id = "synthetic-proposal-b"
        self.assertEqual(self.confirm(proposal["proposal_id"]).status_code, 404)
        self.assertEqual(self.db.saved, [])

    def test_confirmation_failure_releases_claim_and_rolls_back(self) -> None:
        proposal = self.propose().json()["proposals"][0]
        self.db.fail_flush = True
        self.assertEqual(self.confirm(proposal["proposal_id"]).status_code, 503)
        self.assertEqual(self.db.saved, [])
        self.assertEqual(self.store._items[UUID(proposal["proposal_id"])].state, "pending")
        self.db.fail_flush = False
        self.assertEqual(self.confirm(proposal["proposal_id"]).status_code, 201)

    def test_in_flight_confirmation_cannot_run_twice_or_be_declined(self) -> None:
        proposal = self.propose().json()["proposals"][0]
        self.store._items[UUID(proposal["proposal_id"])].state = "saving"
        self.assertEqual(self.confirm(proposal["proposal_id"]).status_code, 409)
        self.assertEqual(
            self.client.delete(
                f"/api/memory/proposals/{proposal['proposal_id']}", headers=self.headers
            ).status_code,
            409,
        )
        self.assertEqual(self.db.saved, [])

    def test_changed_or_deleted_confirmed_memory_is_not_replayed_as_old_result(self) -> None:
        proposal = self.propose().json()["proposals"][0]
        created = self.confirm(proposal["proposal_id"]).json()
        updated = self.client.put(
            f"/api/memory/{created['memory_id']}",
            json={
                **content(),
                "source": "Người dùng chỉnh sửa trong Hồ sơ.",
                "expected_updated_at": created["updated_at"],
            },
            headers={**self.headers, "Idempotency-Key": str(uuid4())},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(self.confirm(proposal["proposal_id"]).status_code, 409)
        self.client.delete(f"/api/memory/{created['memory_id']}", headers=self.headers)
        self.assertEqual(self.confirm(proposal["proposal_id"]).status_code, 404)

    def test_authentication_and_extra_owner_fields_are_rejected(self) -> None:
        self.assertEqual(
            self.client.post(
                "/api/memory/proposals", json={"statement": "Tôi thích đi chậm"}
            ).status_code,
            401,
        )
        self.assertEqual(self.propose(user_id="synthetic-proposal-b").status_code, 422)
        self.assertEqual(self.propose(consent_to_sensitive_storage=True).status_code, 422)
        self.assertEqual(self.propose(scope="destination").status_code, 422)

    def test_ambiguous_unrelated_and_third_party_statements_do_not_invent_memory(self) -> None:
        for statement in (
            "Tôi đánh giá chuyến đi 5 sao",
            "Bạn tôi thích ăn phở",
            "Tôi không thích đi chậm",
            "Tôi thích đi chậm; Tôi thích lịch trình dày đặc",
            "Tôi đi chăm sóc gia đình",
        ):
            result = self.propose(statement)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["status"], "needs_clarification")
            self.assertEqual(result.json()["proposals"], [])
        self.assertEqual(self.store._items, {})

    def test_allergy_stays_local_and_private_identifiers_are_rejected(self) -> None:
        self.assertEqual(self.propose("Hãy ghi nhớ synthetic@example.test").status_code, 422)
        self.assertEqual(self.propose("Hãy ghi nhớ mật khẩu thử nghiệm này").status_code, 422)
        self.assertEqual(self.propose("Hãy ghi nhớ latitude=0.000001").status_code, 422)
        # Extraction does not instantiate a runtime/provider; consent is deliberately absent.
        result = self.propose("Tôi bị dị ứng với đậu phộng")
        self.assertEqual(result.status_code, 200)
        self.assertNotIn("consent_at", result.json()["proposals"][0])
        self.assertEqual(self.db.saved, [])

    def test_openapi_exposes_actual_proposal_routes_without_manual_write_key(self) -> None:
        schema = self.client.get("/openapi.json").json()
        operation = schema["paths"]["/api/memory/proposals/{proposal_id}/confirm"]["post"]
        self.assertFalse(
            any(
                parameter["name"] == "Idempotency-Key"
                for parameter in operation.get("parameters", [])
            )
        )
        self.assertIn("MemoryProposalResultResponse", schema["components"]["schemas"])


class MemoryProposalExtractionTests(unittest.TestCase):
    def test_unclassified_reminder_requires_sensitive_consent(self) -> None:
        result = extract_memory_contents(
            CreateMemoryProposalRequest(statement="Hãy ghi nhớ vảy nến"), None
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].kind, "general_note")
        self.assertEqual(result[0].sensitivity, "sensitive")

    def test_clear_statements_map_to_all_six_supported_kinds(self) -> None:
        for statement, kind in (
            ("Tôi thích lịch trình nhẹ nhàng", "pace"),
            ("Tôi không thích ăn hải sản", "food_preference"),
            ("Tôi bị dị ứng với đậu phộng", "dietary_allergy"),
            ("Tôi cần lối đi không có bậc thang", "mobility"),
            ("Tôi đã ghé da-lat:poi:001 ngày 2026-01-01", "visited_poi"),
            ("Hãy ghi nhớ tôi thích chụp ảnh buổi sáng", "general_note"),
        ):
            with self.subTest(statement=statement):
                result = extract_memory_contents(
                    CreateMemoryProposalRequest(statement=statement), None
                )
                self.assertEqual(len(result), 1)
                self.assertEqual(result[0].kind, kind)
                self.assertEqual(result[0].source, statement)

    def test_destination_qualifier_applies_to_each_kind_and_conflicts_stay_in_scope(self):
        for text in (
            "Tôi thích lịch trình dày đặc",
            "Tôi thích ăn phở",
            "Tôi dị ứng đậu phộng",
            "Tôi cần lối đi không có bậc thang",
            "Tôi thích chụp ảnh",
            "Tôi đã ghé da-lat:poi:001 ngày 2026-01-01",
        ):
            with self.subTest(text=text):
                statement = text + " khi đi Đà Lạt"
                (item,) = extract_memory_contents(
                    CreateMemoryProposalRequest(statement=statement), None
                )
                self.assertEqual((item.scope, item.destination_id), ("destination", "da-lat"))
                self.assertTrue(prepare_memory_input(statement).only_preferences)
        items = extract_memory_contents(
            CreateMemoryProposalRequest(
                statement="Tôi thích đi chậm; Tôi thích lịch trình dày đặc khi đi Đà Lạt"
            ),
            None,
        )
        self.assertEqual([item.scope for item in items], ["global", "destination"])
        with self.assertRaises(HTTPException):
            extract_memory_contents(
                CreateMemoryProposalRequest(
                    statement="Tôi đã ghé nha-trang:poi:001 ngày 2026-01-01 tại Đà Lạt"
                ),
                None,
            )

    def test_temporal_and_food_phrases_do_not_create_a_destination_scope(self) -> None:
        for statement, kind in (
            ("I prefer slow pace", "pace"),
            ("I prefer slow pace in the morning before breakfast", "pace"),
            ("Please remember I like taking photos in the morning", "general_note"),
            ("Tôi thích ăn món Huế", "food_preference"),
            ("Tôi thích ăn tai heo", "food_preference"),
            ("Tôi thích đi chậm trong mọi chuyến đi", "pace"),
        ):
            with self.subTest(statement=statement):
                (item,) = extract_memory_contents(
                    CreateMemoryProposalRequest(statement=statement), None
                )
                self.assertEqual(
                    (item.kind, item.scope, item.destination_id), (kind, "global", None)
                )

        for statement in (
            "I prefer slow pace in Da Lat",
            "Tôi thích đi chậm khi đi du lịch ở Đà Lạt",
        ):
            with self.subTest(statement=statement):
                (item,) = extract_memory_contents(
                    CreateMemoryProposalRequest(statement=statement), None
                )
                self.assertEqual((item.scope, item.destination_id), ("destination", "da-lat"))

    def test_like_and_dislike_are_not_conflated_and_opposites_need_clarification(self) -> None:
        result = extract_memory_contents(
            CreateMemoryProposalRequest(statement="Tôi không thích ăn hải sản"), None
        )
        self.assertEqual(result[0].value.model_dump()["preference"], "dislike")
        result = extract_memory_contents(
            CreateMemoryProposalRequest(statement="Tôi thích ăn phở; Tôi không thích ăn phở"), None
        )
        self.assertEqual(result, ())

    def test_cross_destination_poi_and_incomplete_visited_date_are_rejected(self) -> None:
        with self.assertRaises(HTTPException):
            extract_memory_contents(
                CreateMemoryProposalRequest(
                    statement="Tôi đã ghé nha-trang:poi:001 ngày 2026-01-01",
                    scope="destination",
                    destination_id="da-lat",
                ),
                "da-lat",
            )
        self.assertEqual(
            extract_memory_contents(
                CreateMemoryProposalRequest(statement="Tôi đã ghé da-lat:poi:001"), None
            ),
            (),
        )


if __name__ == "__main__":
    unittest.main()
