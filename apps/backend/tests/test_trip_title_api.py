"""Unit and endpoint tests for PATCH /api/trips/{trip_id} title editing."""

import unittest
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.app import app
from src.modules.trip.trip_dependency import get_trip_service
from src.modules.trip.trip_dto import UpdateTripRequest
from src.modules.trip.trip_service import TripService
from tests.auth_helpers import bearer_headers, use_synthetic_auth


def _make_trip_row(
    *,
    trip_id: UUID | None = None,
    user_id: str = "user-a",
    title: str | None = "Đà Lạt",
    version: int = 1,
    deleted_at: datetime | None = None,
    expires_at: datetime | None = None,
) -> SimpleNamespace:
    now = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
    return SimpleNamespace(
        trip_id=trip_id or uuid4(),
        user_id=user_id,
        destination_id="da-lat",
        requested_destination=None,
        title=title,
        start_date=None,
        end_date=None,
        status="planned",
        version=version,
        created_at=now,
        updated_at=now,
        expires_at=expires_at or (now + timedelta(days=30)),
        deleted_at=deleted_at,
        state_json={},
    )


class _FakeTitleSession:
    def __init__(self, row: SimpleNamespace | None) -> None:
        self.row = row
        self.log: list[str] = []
        self.statements: list[Any] = []

    @asynccontextmanager
    async def begin_nested(self):
        self.log.append("begin_nested")
        yield

    async def execute(self, statement: Any) -> Any:
        self.log.append("execute")
        self.statements.append(statement)
        compiled = str(statement)
        params = statement.compile().params
        row = self.row
        matched = (
            row is not None
            and row.deleted_at is None
            and row.expires_at > datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
            and "trip_states.deleted_at IS NULL" in compiled
            and "trip_states.expires_at > now()" in compiled
            and params.get("user_id_1") == row.user_id
            and params.get("trip_id_1") == row.trip_id
            and params.get("version_2") == row.version
        )
        if not matched or "UPDATE trip_states" not in compiled:
            return SimpleNamespace(scalar_one_or_none=lambda: None)
        assert row is not None
        row.title = params["title"]
        row.version = row.version + 1
        row.updated_at = row.updated_at + timedelta(seconds=1)
        return SimpleNamespace(scalar_one_or_none=lambda: row)

    async def scalar(self, statement: Any) -> Any:
        self.log.append("scalar")
        self.statements.append(statement)
        params = statement.compile().params
        row = self.row
        matched = (
            row is not None
            and row.deleted_at is None
            and row.expires_at > datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
            and params.get("user_id_1") == row.user_id
            and params.get("trip_id_1") == row.trip_id
        )
        return row if matched else None

    async def commit(self) -> None:
        self.log.append("commit")


class _StubTripService:
    def __init__(self, rows: dict[UUID, SimpleNamespace]) -> None:
        self.rows = rows

    async def update_trip_title(
        self,
        user_id: str,
        trip_id: UUID,
        *,
        expected_version: int,
        title: str,
    ) -> SimpleNamespace:
        row = self.rows.get(trip_id)
        if (
            row is None
            or row.user_id != user_id
            or row.deleted_at is not None
            or row.expires_at <= datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
        ):
            raise HTTPException(status_code=404, detail="Trip not found")
        if row.version != expected_version:
            raise HTTPException(
                status_code=409,
                detail="Trip state has changed; reload it and try again",
            )
        row.title = title.strip()
        row.version += 1
        row.updated_at = row.updated_at + timedelta(seconds=1)
        return row


class UpdateTripRequestTests(unittest.TestCase):
    def test_valid_title_is_stripped(self) -> None:
        dto = UpdateTripRequest.model_validate(
            {"title": "  Đà Lạt mùa hoa  ", "expected_version": 2}
        )
        self.assertEqual(dto.title, "Đà Lạt mùa hoa")
        self.assertEqual(dto.expected_version, 2)

    def test_accepts_exact_255_char_title_boundary(self) -> None:
        max_title = "Đ" * 255
        dto = UpdateTripRequest.model_validate({"title": max_title, "expected_version": 1})
        self.assertEqual(dto.title, max_title)

    def test_rejects_non_strict_int_and_invalid_payloads_individually(self) -> None:
        bad_payloads: list[dict[str, Any]] = [
            {"title": "", "expected_version": 1},
            {"title": "   \t\n ", "expected_version": 1},
            {"title": "a" * 256, "expected_version": 1},
            {"title": "  " + ("a" * 254), "expected_version": 1},
            {"title": "Valid", "expected_version": 0},
            {"title": "Valid", "expected_version": -1},
            {"title": "Valid", "expected_version": True},
            {"title": "Valid", "expected_version": "1"},
            {"title": "Valid", "expected_version": 1, "user_id": "user-b"},
            {"expected_version": 1},
            {"title": "Valid"},
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload), self.assertRaises(ValidationError):
                UpdateTripRequest.model_validate(payload)


class TripServiceTitleTests(unittest.IsolatedAsyncioTestCase):
    async def test_update_trip_title_updates_title_and_bumps_version(self) -> None:
        row = _make_trip_row(user_id="user-a", title="Cũ", version=3)
        session = _FakeTitleSession(row)
        service = TripService(session)  # type: ignore[arg-type]

        updated = await service.update_trip_title(
            "user-a", row.trip_id, expected_version=3, title="  Mới  "
        )

        self.assertEqual(updated.title, "Mới")
        self.assertEqual(updated.version, 4)
        self.assertEqual(session.log, ["begin_nested", "execute", "commit"])

    async def test_update_trip_title_raises_409_on_stale_version(self) -> None:
        row = _make_trip_row(user_id="user-a", title="Cũ", version=4)
        session = _FakeTitleSession(row)
        service = TripService(session)  # type: ignore[arg-type]

        with self.assertRaises(HTTPException) as caught:
            await service.update_trip_title("user-a", row.trip_id, expected_version=3, title="Mới")

        self.assertEqual(caught.exception.status_code, 409)
        self.assertNotIn("commit", session.log)

    async def test_update_trip_title_enforces_owner_deleted_and_expiry_isolation(self) -> None:
        now = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
        cases = [
            ("foreign", _make_trip_row(user_id="user-b")),
            ("deleted", _make_trip_row(user_id="user-a", deleted_at=now)),
            ("expired", _make_trip_row(user_id="user-a", expires_at=now - timedelta(minutes=1))),
            ("missing", None),
        ]
        for label, row in cases:
            with self.subTest(case=label):
                trip_id = row.trip_id if row is not None else uuid4()
                session = _FakeTitleSession(row)
                service = TripService(session)  # type: ignore[arg-type]
                with self.assertRaises(HTTPException) as caught:
                    await service.update_trip_title(
                        "user-a", trip_id, expected_version=1, title="Mới"
                    )
                self.assertEqual(caught.exception.status_code, 404)
                self.assertNotIn("commit", session.log)


class TripTitleEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.row_a = _make_trip_row(user_id="user-a", title="Kế hoạch cũ", version=2)
        self.row_b = _make_trip_row(user_id="user-b", title="Kế hoạch B", version=1)
        self.service = _StubTripService(
            {self.row_a.trip_id: self.row_a, self.row_b.trip_id: self.row_b}
        )
        app.dependency_overrides[get_trip_service] = lambda: self.service
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()

    def test_patch_trip_title_success(self) -> None:
        response = self.client.patch(
            f"/api/trips/{self.row_a.trip_id}",
            headers=bearer_headers("user-a"),
            json={"title": "  Đà Lạt mùa hoa  ", "expected_version": 2},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["trip_id"], str(self.row_a.trip_id))
        self.assertEqual(payload["title"], "Đà Lạt mùa hoa")
        self.assertEqual(payload["version"], 3)

    def test_patch_trip_title_requires_authentication(self) -> None:
        response = self.client.patch(
            f"/api/trips/{self.row_a.trip_id}",
            json={"title": "Đà Lạt", "expected_version": 2},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})

    def test_patch_trip_title_rejects_cross_user_access_with_404(self) -> None:
        response = self.client.patch(
            f"/api/trips/{self.row_b.trip_id}",
            headers=bearer_headers("user-a"),
            json={"title": "Chiếm quyền", "expected_version": 1},
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})

    def test_patch_trip_title_rejects_stale_version_with_409(self) -> None:
        response = self.client.patch(
            f"/api/trips/{self.row_a.trip_id}",
            headers=bearer_headers("user-a"),
            json={"title": "Đà Lạt mới", "expected_version": 1},
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})

    def test_patch_trip_title_rejects_invalid_body_with_422_envelope(self) -> None:
        for body in (
            {"title": "   ", "expected_version": 2},
            {"title": "", "expected_version": 2},
            {"title": "x" * 256, "expected_version": 2},
            {"title": "Hợp lệ", "expected_version": 0},
            {"title": "Hợp lệ", "expected_version": 2, "user_id": "user-b"},
            {"expected_version": 2},
            {"title": "Hợp lệ"},
        ):
            with self.subTest(body=body):
                response = self.client.patch(
                    f"/api/trips/{self.row_a.trip_id}",
                    headers=bearer_headers("user-a"),
                    json=body,
                )
                self.assertEqual(response.status_code, 422)
                self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})

    def test_patch_trip_title_rejects_invalid_uuid_path_with_422_envelope(self) -> None:
        response = self.client.patch(
            "/api/trips/not-a-uuid",
            headers=bearer_headers("user-a"),
            json={"title": "Hợp lệ", "expected_version": 2},
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})

    def test_patch_trip_title_wires_real_trip_service_and_session(self) -> None:
        row = _make_trip_row(user_id="user-a", title="Kế hoạch gốc", version=5)
        session = _FakeTitleSession(row)
        app.dependency_overrides[get_trip_service] = lambda: TripService(session)  # type: ignore[arg-type]

        response = self.client.patch(
            f"/api/trips/{row.trip_id}",
            headers=bearer_headers("user-a"),
            json={"title": "  Kế hoạch mới  ", "expected_version": 5},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["trip_id"], str(row.trip_id))
        self.assertEqual(payload["title"], "Kế hoạch mới")
        self.assertEqual(payload["version"], 6)
        self.assertEqual(session.log, ["begin_nested", "execute", "commit"])


if __name__ == "__main__":
    unittest.main()
