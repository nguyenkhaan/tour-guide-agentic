"""JWT issuance and authentication boundary checks without cloud access."""

import os
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import jwt
from fastapi.testclient import TestClient

from src.api.dtos.auth import LoginRequest, RegisterRequest
from src.app import app
from src.models.audit_access_logs import AuditAccessLogModel
from src.models.user_sessions import UserSessionModel
from src.models.users import UserModel
from src.modules.auth.auth_service import AuthService, _hash_password, _verify_password

SYNTHETIC_JWT_KEY = "synthetic-jwt-key-for-auth-flow-tests-only-0001"


class _Result:
    def __init__(self, value=None):
        self.value = value

    def first(self):
        return self.value


class _MemoryDb:
    def __init__(self):
        self.added = []
        self.commits = 0

    async def execute(self, _statement):
        return _Result()

    def add(self, value):
        self.added.append(value)

    async def commit(self):
        self.commits += 1

    async def flush(self):
        pass


class AuthJwtFlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._previous_jwt_key = os.environ.get("JWT_SECRET")
        os.environ["JWT_SECRET"] = SYNTHETIC_JWT_KEY

    def tearDown(self):
        if self._previous_jwt_key is None:
            os.environ.pop("JWT_SECRET", None)
        else:
            os.environ["JWT_SECRET"] = self._previous_jwt_key

    async def test_login_rejects_wrong_password_and_inactive_user(self):
        now = datetime.now(UTC)
        user = UserModel(
            user_id="synthetic-user",
            email="user@example.test",
            password_hash=_hash_password("correct-password-123"),
            role="user",
            status="active",
            created_at=now,
            updated_at=now,
        )
        db = Mock()
        db.execute = AsyncMock(
            side_effect=[
                _ScalarResult(None),
                _ScalarResult(0),
                _ScalarResult(user),
                _ScalarResult(None),
                _ScalarResult(0),
                _ScalarResult(user),
            ]
        )
        db.commit = AsyncMock()
        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as wrong:
            await AuthService(db).login(
                LoginRequest(email=user.email, password="wrong-password-123")
            )
        self.assertEqual(wrong.exception.status_code, 401)
        user.status = "banned"
        with self.assertRaises(HTTPException) as inactive:
            await AuthService(db).login(
                LoginRequest(email=user.email, password="correct-password-123")
            )
        self.assertEqual(inactive.exception.status_code, 401)
        self.assertEqual(db.commit.await_count, 2)
        events = [call.args[0] for call in db.add.call_args_list]
        self.assertTrue(all(isinstance(event, AuditAccessLogModel) for event in events))
        self.assertTrue(all(event.outcome == "denied" for event in events))
        self.assertTrue(all(user.email not in str(event.resource_id) for event in events))

    async def test_login_rate_limit_returns_429_and_audits(self):
        db = Mock()
        db.execute = AsyncMock(side_effect=[_ScalarResult(None), _ScalarResult(5)])
        db.commit = AsyncMock()
        previous = os.environ.get("JWT_SECRET")
        os.environ["JWT_SECRET"] = SYNTHETIC_JWT_KEY
        from fastapi import HTTPException

        try:
            with self.assertRaises(HTTPException) as limit:
                await AuthService(db).login(
                    LoginRequest(email="user@example.test", password="example-password-123")
                )
        finally:
            if previous is None:
                os.environ.pop("JWT_SECRET", None)
            else:
                os.environ["JWT_SECRET"] = previous
        self.assertEqual(limit.exception.status_code, 429)
        self.assertEqual(db.execute.await_count, 2)
        db.commit.assert_awaited_once()
        self.assertEqual(db.add.call_args.args[0].outcome, "denied")

    async def test_successful_login_issues_tokens_and_audits_without_email(self):
        now = datetime.now(UTC)
        user = UserModel(
            user_id="synthetic-user",
            email="user@example.test",
            password_hash=_hash_password("correct-password-123"),
            role="user",
            status="active",
            created_at=now,
            updated_at=now,
        )
        db = Mock()
        db.execute = AsyncMock(
            side_effect=[
                _ScalarResult(None),
                _ScalarResult(0),
                _ScalarResult(user),
                _ScalarResult(None),
            ]
        )
        db.commit = AsyncMock()
        result = await AuthService(db).login(
            LoginRequest(email=user.email, password="correct-password-123")
        )
        self.assertEqual(result.email, user.email)
        events = [call.args[0] for call in db.add.call_args_list]
        audit = next(item for item in events if isinstance(item, AuditAccessLogModel))
        self.assertEqual(audit.outcome, "allowed")
        self.assertEqual(audit.subject_user_id, user.user_id)
        self.assertNotIn(user.email, str(audit.metadata_json) + str(audit.resource_id))
        db.commit.assert_awaited_once()

    async def test_register_hashes_password_and_issues_scoped_jwt(self):
        db = _MemoryDb()
        previous = os.environ.get("JWT_SECRET")
        os.environ["JWT_SECRET"] = SYNTHETIC_JWT_KEY
        try:
            response = await AuthService(db).register(
                RegisterRequest(email="USER@example.test", password="example-password-123")
            )
        finally:
            if previous is None:
                os.environ.pop("JWT_SECRET", None)
            else:
                os.environ["JWT_SECRET"] = previous
        user = next(item for item in db.added if isinstance(item, UserModel))
        session = next(item for item in db.added if isinstance(item, UserSessionModel))
        self.assertEqual(user.email, "user@example.test")
        self.assertNotEqual(user.password_hash, "example-password-123")
        self.assertTrue(_verify_password("example-password-123", user.password_hash))
        self.assertFalse(_verify_password("wrong-password", user.password_hash))
        self.assertNotEqual(session.refresh_token_hash, response.refresh_token)
        self.assertEqual(db.commits, 1)
        claims = jwt.decode(response.access_token, SYNTHETIC_JWT_KEY, algorithms=["HS256"])
        self.assertEqual(claims["sub"], user.user_id)
        self.assertEqual(claims["sid"], str(session.session_id))
        self.assertEqual(claims["type"], "access")
        self.assertGreater(response.expires_at, datetime.now(UTC))

    async def test_refresh_rotates_session(self):
        user = UserModel(
            user_id="synthetic-user",
            email="user@example.test",
            password_hash="synthetic-hash-value-long-enough-for-model",
            role="user",
            status="active",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        session = UserSessionModel(
            session_id=uuid4(),
            user_id=user.user_id,
            refresh_token_hash="a" * 64,
            device_label=None,
            created_at=datetime.now(UTC),
            expires_at=datetime.now(UTC) + timedelta(days=1),
        )
        db = Mock()
        db.execute = AsyncMock(
            side_effect=[_ScalarResult(session), _ScalarResult(user), _ScalarResult(None)]
        )
        db.commit = AsyncMock()
        previous = os.environ.get("JWT_SECRET")
        os.environ["JWT_SECRET"] = SYNTHETIC_JWT_KEY
        try:
            rotated = await AuthService(db).refresh("synthetic-refresh-token")
        finally:
            if previous is None:
                os.environ.pop("JWT_SECRET", None)
            else:
                os.environ["JWT_SECRET"] = previous
        self.assertIsNotNone(session.revoked_at)
        self.assertNotEqual(rotated.session_id, session.session_id)
        self.assertEqual(db.commit.await_count, 1)
        self.assertEqual(len(db.add.call_args_list), 1)

    async def test_replayed_refresh_token_revokes_active_sessions(self):
        now = datetime.now(UTC)
        session = UserSessionModel(
            session_id=uuid4(),
            user_id="synthetic-user",
            refresh_token_hash="a" * 64,
            device_label=None,
            created_at=now - timedelta(days=1),
            expires_at=now + timedelta(days=1),
            revoked_at=now - timedelta(minutes=1),
        )
        db = Mock()
        db.execute = AsyncMock(side_effect=[_ScalarResult(session), _ScalarResult(None)])
        db.commit = AsyncMock()
        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as error:
            await AuthService(db).refresh("synthetic-refresh-token")
        self.assertEqual(error.exception.status_code, 401)
        self.assertEqual(db.execute.await_count, 2)
        db.commit.assert_awaited_once()


class _ScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalar_one(self):
        return self.value


class AuthMiddlewareTests(unittest.TestCase):
    def test_login_openapi_documents_rate_limit_envelope(self):
        with TestClient(app) as client:
            responses = client.get("/openapi.json").json()["paths"]["/api/auth/login"]["post"][
                "responses"
            ]
        self.assertEqual(
            responses["429"]["content"]["application/json"]["schema"]["$ref"],
            "#/components/schemas/ErrorEnvelope",
        )

    def test_private_api_requires_bearer_and_public_routes_remain_public(self):
        with TestClient(app) as client:
            denied = client.get("/api/profile")
            self.assertEqual(denied.status_code, 401)
            self.assertEqual(set(denied.json()), {"path", "timestamp", "detail"})
            self.assertEqual(client.get("/api/health/liveness").status_code, 200)
            self.assertNotEqual(client.post("/api/auth/register", json={}).status_code, 401)

    def test_invalid_jwt_cannot_reach_role_protected_route(self):
        with TestClient(app) as client:
            response = client.get(
                "/api/admin/configs", headers={"Authorization": "Bearer invalid.jwt"}
            )
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json()["path"], "/api/admin/configs")

    def test_revoked_session_jwt_is_rejected_before_route(self):
        previous = os.environ.get("JWT_SECRET")
        os.environ["JWT_SECRET"] = SYNTHETIC_JWT_KEY
        now = datetime.now(UTC)
        token = jwt.encode(
            {
                "sub": "synthetic-user",
                "sid": str(uuid4()),
                "type": "access",
                "iat": now,
                "exp": now + timedelta(minutes=5),
            },
            SYNTHETIC_JWT_KEY,
            algorithm="HS256",
        )
        try:
            with patch(
                "src.app.get_engine",
                return_value=_FakeEngine((now, now + timedelta(days=1), "active")),
            ):
                with TestClient(app) as client:
                    response = client.get(
                        "/api/auth/session", headers={"Authorization": f"Bearer {token}"}
                    )
        finally:
            if previous is None:
                os.environ.pop("JWT_SECRET", None)
            else:
                os.environ["JWT_SECRET"] = previous
        self.assertEqual(response.status_code, 401)


class _FakeEngine:
    def __init__(self, row):
        self.row = row

    def connect(self):
        return _FakeConnection(self.row)


class _FakeConnection:
    def __init__(self, row):
        self.row = row

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def execute(self, _statement):
        return self

    def one_or_none(self):
        return self.row
