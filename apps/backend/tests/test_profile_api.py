import json
import os
import socket
import unittest
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.sql.elements import BinaryExpression

from src.app import app
from src.db import get_db
from src.models.user_profiles import UserProfileModel
from src.modules.profile.profile_dto import UpdateUserProfileRequest, UserProfileResponse
from src.modules.profile.profile_service import ProfileService

SYNTHETIC_JWT_KEY = "test-only-secret-with-at-least-32-bytes"
BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parents[1]
MOBILE_ROOT = BACKEND_ROOT.parent / "mobile"


def _clone_profile(row: UserProfileModel) -> UserProfileModel:
    return UserProfileModel(
        user_id=row.user_id,
        display_name=row.display_name,
        preferences_json=dict(row.preferences_json or {}),
        default_budget_vnd=row.default_budget_vnd,
        locale=row.locale,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class _ScalarResult:
    def __init__(self, row: UserProfileModel | None) -> None:
        self._row = row

    def scalar_one_or_none(self) -> UserProfileModel | None:
        return self._row


class _InMemoryProfileAsyncSession:
    """In-memory AsyncSession double for UserProfileModel with real commit/rollback staging."""

    def __init__(self) -> None:
        self.committed: dict[str, UserProfileModel] = {}
        self.working: dict[str, UserProfileModel] | None = None
        self.rollback_calls = 0
        self.commit_calls = 0
        self.flush_calls = 0
        self.fail_on_flush: Exception | None = None
        self.fail_on_commit: Exception | None = None
        self.on_before_flush: Any = None

    def _ensure_working(self) -> dict[str, UserProfileModel]:
        if self.working is None:
            self.working = {uid: _clone_profile(row) for uid, row in self.committed.items()}
        return self.working

    async def execute(self, statement: Any) -> _ScalarResult:
        store = self._ensure_working()
        where = getattr(statement, "whereclause", None)
        matched: UserProfileModel | None = None
        if isinstance(where, BinaryExpression):
            target_uid = where.right.value
            matched = store.get(target_uid)
        return _ScalarResult(matched)

    def add(self, row: UserProfileModel) -> None:
        store = self._ensure_working()
        store[row.user_id] = row

    async def flush(self) -> None:
        self.flush_calls += 1
        if self.on_before_flush is not None:
            callback = self.on_before_flush
            self.on_before_flush = None
            callback(self)
        if self.fail_on_flush is not None:
            exc = self.fail_on_flush
            self.fail_on_flush = None
            raise exc

    async def commit(self) -> None:
        self.commit_calls += 1
        if self.fail_on_commit is not None:
            exc = self.fail_on_commit
            self.fail_on_commit = None
            raise exc
        if self.working is not None:
            self.committed = {uid: _clone_profile(row) for uid, row in self.working.items()}
            self.working = None

    async def rollback(self) -> None:
        self.rollback_calls += 1
        self.working = None

    async def close(self) -> None:
        self.working = None


class ProfileDtoAndOpenApiTests(unittest.TestCase):
    def test_profile_dtos_enforce_strict_fields_and_forbid_user_id(self) -> None:
        now = datetime.now(UTC)
        resp = UserProfileResponse(
            display_name="Nguyen Van A",
            preferences_json={"pace": "relaxed"},
            default_budget_vnd=5_000_000,
            locale="vi",
            created_at=now,
            updated_at=now,
        )
        self.assertNotIn("user_id", resp.model_dump())

        with self.assertRaises(ValidationError):
            UserProfileResponse.model_validate({**resp.model_dump(), "user_id": "user-a"})

        with self.assertRaises(ValidationError):
            UpdateUserProfileRequest.model_validate({"user_id": "user-a"})

        with self.assertRaises(ValidationError):
            UpdateUserProfileRequest(default_budget_vnd=-1)

        with self.assertRaises(ValidationError):
            UpdateUserProfileRequest.model_validate({"default_budget_vnd": True})

        with self.assertRaises(ValidationError):
            UpdateUserProfileRequest(display_name="   ")

        with self.assertRaises(ValidationError):
            UpdateUserProfileRequest(locale=" ")

        with self.assertRaises(ValidationError):
            UpdateUserProfileRequest(display_name="a" * 256)

        with self.assertRaises(ValidationError):
            UpdateUserProfileRequest(locale="a" * 17)

        zero_budget = UpdateUserProfileRequest(default_budget_vnd=0)
        self.assertEqual(zero_budget.default_budget_vnd, 0)

    def test_profile_routes_and_mobile_openapi_contract_stay_synced(self) -> None:
        live_schema = app.openapi()
        paths = live_schema["paths"]
        self.assertIn("/api/profile", paths)
        for method in ("get", "patch"):
            op = paths["/api/profile"][method]
            self.assertTrue(op["security"])
            resp_ref = op["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
            self.assertEqual(resp_ref.rsplit("/", 1)[-1], "UserProfileResponse")
            for code in ("401", "422", "503"):
                self.assertIn(code, op["responses"])

        user_profile_schema = live_schema["components"]["schemas"]["UserProfileResponse"]
        self.assertNotIn("user_id", user_profile_schema["properties"])

        mobile_openapi_text = (MOBILE_ROOT / "openapi.json").read_text(encoding="utf-8")
        self.assertNotIn("<<<<<<<", mobile_openapi_text)
        self.assertNotIn(">>>>>>>", mobile_openapi_text)
        mobile_openapi = json.loads(mobile_openapi_text)
        self.assertIn("/api/profile", mobile_openapi["paths"])
        self.assertIn("/api/trips", mobile_openapi["paths"])
        self.assertIn("UserProfileResponse", mobile_openapi["components"]["schemas"])
        self.assertIn("UpdateUserProfileRequest", mobile_openapi["components"]["schemas"])

        generated_ts = (MOBILE_ROOT / "src/api/generated/schema.ts").read_text(encoding="utf-8")
        self.assertNotIn("<<<<<<<", generated_ts)
        self.assertNotIn(">>>>>>>", generated_ts)
        self.assertIn('"/api/profile"', generated_ts)
        self.assertIn('"/api/trips"', generated_ts)
        self.assertIn("UserProfileResponse", generated_ts)
        self.assertIn("UpdateUserProfileRequest", generated_ts)

        run_ci_text = (REPO_ROOT / "scripts/run-ci.sh").read_text(encoding="utf-8")
        for test_mod in (
            "tests.test_profile_api",
            "tests.test_conversation_api",
            "tests.test_media_api",
        ):
            self.assertIn(test_mod, run_ci_text)


class ProfileApiHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.prev_jwt = os.environ.get("JWT_SECRET")
        os.environ["JWT_SECRET"] = SYNTHETIC_JWT_KEY
        self.fake_db = _InMemoryProfileAsyncSession()

        async def _override_get_db() -> AsyncIterator[Any]:
            try:
                yield self.fake_db
            except Exception:
                await self.fake_db.rollback()
                raise
            finally:
                await self.fake_db.close()

        app.dependency_overrides[get_db] = _override_get_db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.pop(get_db, None)
        if self.prev_jwt is None:
            os.environ.pop("JWT_SECRET", None)
        else:
            os.environ["JWT_SECRET"] = self.prev_jwt

    def _auth_headers(self, subject: str) -> dict[str, str]:
        token = jwt.encode({"sub": subject}, SYNTHETIC_JWT_KEY, algorithm="HS256")
        return {"Authorization": f"Bearer {token}"}

    def test_requires_authentication(self) -> None:
        for method in ("GET", "PATCH"):
            with self.subTest(method=method):
                resp = self.client.request(method, "/api/profile", json={})
                self.assertEqual(resp.status_code, 401)
                body = resp.json()
                self.assertEqual(set(body), {"path", "timestamp", "detail"})
                self.assertEqual(body["path"], "/api/profile")

                bad_auth = self.client.request(
                    method,
                    "/api/profile",
                    headers={"Authorization": "Bearer invalid.jwt.token"},
                    json={},
                )
                self.assertEqual(bad_auth.status_code, 401)
                self.assertEqual(set(bad_auth.json()), {"path", "timestamp", "detail"})

    def test_get_profile_auto_provisions_default_and_isolates_users(self) -> None:
        resp_a = self.client.get("/api/profile", headers=self._auth_headers("user_a"))
        self.assertEqual(resp_a.status_code, 200, resp_a.text)
        data_a = resp_a.json()
        self.assertNotIn("user_id", data_a)
        self.assertIsNone(data_a["display_name"])
        self.assertEqual(data_a["preferences_json"], {})
        self.assertIsNone(data_a["default_budget_vnd"])
        self.assertIsNone(data_a["locale"])
        self.assertIn("created_at", data_a)
        self.assertIn("updated_at", data_a)
        self.assertIn("user_a", self.fake_db.committed)

        # Calling GET again returns the existing row without overwriting created_at.
        resp_a2 = self.client.get("/api/profile", headers=self._auth_headers("user_a"))
        self.assertEqual(resp_a2.status_code, 200)
        self.assertEqual(resp_a2.json()["created_at"], data_a["created_at"])

        # User B gets their own isolated default profile.
        resp_b = self.client.get("/api/profile", headers=self._auth_headers("user_b"))
        self.assertEqual(resp_b.status_code, 200)
        self.assertIn("user_b", self.fake_db.committed)

    def test_patch_profile_updates_fields_preserves_unpatched_and_validates(self) -> None:
        resp = self.client.patch(
            "/api/profile",
            headers=self._auth_headers("user_a"),
            json={"display_name": "Nguyen Van A", "default_budget_vnd": 5_000_000},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()
        self.assertNotIn("user_id", data)
        self.assertEqual(data["display_name"], "Nguyen Van A")
        self.assertEqual(data["default_budget_vnd"], 5_000_000)
        self.assertEqual(data["preferences_json"], {})
        self.assertIsNone(data["locale"])

        # Second partial update preserves display_name and default_budget_vnd.
        resp2 = self.client.patch(
            "/api/profile",
            headers=self._auth_headers("user_a"),
            json={"locale": "vi"},
        )
        self.assertEqual(resp2.status_code, 200)
        data2 = resp2.json()
        self.assertEqual(data2["display_name"], "Nguyen Van A")
        self.assertEqual(data2["default_budget_vnd"], 5_000_000)
        self.assertEqual(data2["locale"], "vi")

        # User B does not see User A's updates.
        resp_b = self.client.get("/api/profile", headers=self._auth_headers("user_b"))
        self.assertEqual(resp_b.status_code, 200)
        self.assertIsNone(resp_b.json()["display_name"])

        # Validation failures return 422 ErrorEnvelope.
        for bad_payload in (
            {"default_budget_vnd": -1},
            {"default_budget_vnd": True},
            {"user_id": "user_b"},
            {"display_name": "   "},
            {"locale": "en-US-too-long-value"},
        ):
            with self.subTest(bad_payload=bad_payload):
                bad = self.client.patch(
                    "/api/profile",
                    headers=self._auth_headers("user_a"),
                    json=bad_payload,
                )
                self.assertEqual(bad.status_code, 422)
                self.assertEqual(set(bad.json()), {"path", "timestamp", "detail"})

    def test_patch_profile_sanitizes_sensitive_preferences_without_corrupting_budget(self) -> None:
        secret_key_name = "api" + "_key"
        bearer_val = "Bearer " + "synthetic.jwt.payload"
        payload = {
            "preferences_json": {
                "pace": "relaxed",
                "budget_vnd": 5_000_000,
                secret_key_name: "synthetic-value-1234",
                "notes": [
                    f"Header {bearer_val}",
                    "Email traveler@example.com phone 0912345678 coords 11.9404, 108.4583",
                ],
            }
        }
        resp = self.client.patch(
            "/api/profile",
            headers=self._auth_headers("user_a"),
            json=payload,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        prefs = resp.json()["preferences_json"]
        self.assertEqual(prefs["pace"], "relaxed")
        self.assertEqual(prefs["budget_vnd"], 5_000_000)
        self.assertEqual(prefs[secret_key_name], "[REDACTED]")
        joined_notes = " ".join(prefs["notes"])
        self.assertNotIn("synthetic.jwt.payload", joined_notes)
        self.assertNotIn("traveler@example.com", joined_notes)
        self.assertNotIn("0912345678", joined_notes)
        self.assertNotIn("11.9404", joined_notes)
        self.assertIn("[REDACTED]", joined_notes)

    def test_patch_profile_allows_zero_budget_explicit_clear_and_nested_redaction(self) -> None:
        headers = self._auth_headers("user_a")
        nested_resp = self.client.patch(
            "/api/profile",
            headers=headers,
            json={
                "display_name": "Traveler A",
                "default_budget_vnd": 0,
                "locale": "vi",
                "preferences_json": {
                    "nested": {
                        "access_token": "synthetic-secret",
                        "lat": 11.94,
                        "lon": 108.45,
                        "safe": "da-lat",
                    }
                },
            },
        )
        self.assertEqual(nested_resp.status_code, 200, nested_resp.text)
        nested_data = nested_resp.json()
        self.assertEqual(nested_data["default_budget_vnd"], 0)
        self.assertEqual(nested_data["preferences_json"]["nested"]["access_token"], "[REDACTED]")
        self.assertEqual(nested_data["preferences_json"]["nested"]["lat"], "[REDACTED]")
        self.assertEqual(nested_data["preferences_json"]["nested"]["lon"], "[REDACTED]")
        self.assertEqual(nested_data["preferences_json"]["nested"]["safe"], "da-lat")

        cleared = self.client.patch(
            "/api/profile",
            headers=headers,
            json={
                "display_name": None,
                "default_budget_vnd": None,
                "locale": None,
                "preferences_json": None,
            },
        )
        self.assertEqual(cleared.status_code, 200, cleared.text)
        cleared_data = cleared.json()
        self.assertIsNone(cleared_data["display_name"])
        self.assertIsNone(cleared_data["default_budget_vnd"])
        self.assertIsNone(cleared_data["locale"])
        self.assertEqual(cleared_data["preferences_json"], {})
        self.assertEqual(cleared_data["created_at"], nested_data["created_at"])

    def test_database_unavailable_returns_503_error_envelope(self) -> None:
        headers = self._auth_headers("user_a")
        prev_override = app.dependency_overrides.get(get_db)

        def _make_failing_db(exc: Exception) -> Any:
            async def _failing_db() -> AsyncIterator[Any]:
                raise exc
                yield

            return _failing_db

        try:
            for failure in (
                OperationalError("SELECT 1", {}, Exception("db down")),
                ConnectionRefusedError("refused"),
                socket.gaierror("dns error"),
            ):
                with self.subTest(failure=type(failure).__name__):
                    app.dependency_overrides[get_db] = _make_failing_db(failure)
                    resp = self.client.get("/api/profile", headers=headers)
                    self.assertEqual(resp.status_code, 503)
                    body = resp.json()
                    self.assertEqual(set(body), {"path", "timestamp", "detail"})
                    self.assertEqual(body["path"], "/api/profile")
                    self.assertEqual(body["detail"], "Database service is unavailable")
        finally:
            if prev_override is not None:
                app.dependency_overrides[get_db] = prev_override
            else:
                app.dependency_overrides.pop(get_db, None)


class ProfileServiceRollbackAndRaceTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_profile_recovers_from_integrity_error_race(self) -> None:
        db = _InMemoryProfileAsyncSession()
        service = ProfileService(db)  # type: ignore[arg-type]
        now = datetime.now(UTC)

        def _simulate_concurrent_insert(session: _InMemoryProfileAsyncSession) -> None:
            session.committed["user_a"] = UserProfileModel(
                user_id="user_a",
                display_name="Raced Profile",
                preferences_json={"pace": "moderate"},
                default_budget_vnd=3_000_000,
                locale="vi",
                created_at=now,
                updated_at=now,
            )

        db.on_before_flush = _simulate_concurrent_insert
        db.fail_on_flush = IntegrityError("dup", {}, Exception("duplicate key"))

        result = await service.get_profile("user_a")
        self.assertEqual(result.display_name, "Raced Profile")
        self.assertEqual(result.default_budget_vnd, 3_000_000)
        self.assertEqual(db.rollback_calls, 1)

    async def test_update_profile_recovers_from_integrity_error_race(self) -> None:
        db = _InMemoryProfileAsyncSession()
        service = ProfileService(db)  # type: ignore[arg-type]
        now = datetime.now(UTC)

        def _simulate_concurrent_insert(session: _InMemoryProfileAsyncSession) -> None:
            session.committed["user_a"] = UserProfileModel(
                user_id="user_a",
                display_name="Raced Initial",
                preferences_json={"pace": "packed"},
                default_budget_vnd=1_000_000,
                locale="en",
                created_at=now,
                updated_at=now,
            )

        db.on_before_flush = _simulate_concurrent_insert
        db.fail_on_flush = IntegrityError("dup", {}, Exception("duplicate key"))

        result = await service.update_profile(
            UpdateUserProfileRequest(
                display_name="Patched After Race", default_budget_vnd=4_500_000
            ),
            "user_a",
        )
        self.assertEqual(result.display_name, "Patched After Race")
        self.assertEqual(result.default_budget_vnd, 4_500_000)
        self.assertEqual(result.locale, "en")
        self.assertEqual(db.rollback_calls, 1)

    async def test_update_profile_rolls_back_on_db_error_without_partial_commit(self) -> None:
        db = _InMemoryProfileAsyncSession()
        service = ProfileService(db)  # type: ignore[arg-type]
        await service.update_profile(
            UpdateUserProfileRequest(display_name="Initial Name", default_budget_vnd=2_000_000),
            "user_a",
        )

        db.fail_on_commit = SQLAlchemyError("simulated commit failure")
        with self.assertRaises(SQLAlchemyError):
            await service.update_profile(
                UpdateUserProfileRequest(display_name="Broken Update"),
                "user_a",
            )

        self.assertEqual(db.rollback_calls, 1)
        self.assertEqual(db.committed["user_a"].display_name, "Initial Name")

    async def test_http_500_on_db_error_uses_redacted_error_envelope(self) -> None:
        fake_db = _InMemoryProfileAsyncSession()
        fake_db.fail_on_commit = RuntimeError("postgresql://user:supersecret@host/db crashed")

        async def _override_get_db() -> AsyncIterator[Any]:
            yield fake_db

        prev_jwt = os.environ.get("JWT_SECRET")
        os.environ["JWT_SECRET"] = SYNTHETIC_JWT_KEY
        app.dependency_overrides[get_db] = _override_get_db
        try:
            with patch.dict(os.environ, {"JWT_SECRET": SYNTHETIC_JWT_KEY}):
                token = jwt.encode({"sub": "user_a"}, SYNTHETIC_JWT_KEY, algorithm="HS256")
                client = TestClient(app, raise_server_exceptions=False)
                resp = client.get("/api/profile", headers={"Authorization": f"Bearer {token}"})
                self.assertEqual(resp.status_code, 500)
                body = resp.json()
                self.assertEqual(set(body), {"path", "timestamp", "detail"})
                self.assertEqual(body["detail"], "The server could not complete the request")
                self.assertNotIn("supersecret", body["detail"])
                self.assertEqual(fake_db.rollback_calls, 1)
        finally:
            app.dependency_overrides.pop(get_db, None)
            if prev_jwt is None:
                os.environ.pop("JWT_SECRET", None)
            else:
                os.environ["JWT_SECRET"] = prev_jwt


if __name__ == "__main__":
    unittest.main()
