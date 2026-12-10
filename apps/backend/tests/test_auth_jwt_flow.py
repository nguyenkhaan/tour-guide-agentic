"""Stateless JWT issuance and authentication/authorization guards without cloud access."""

import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

import jwt
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.app import app
from src.middlewares.auth_middleware import AuthenticatedUser
from src.middlewares.role_middleware import role_middleware
from src.models.audit_access_logs import AuditAccessLogModel
from src.models.base_model import UserRole
from src.models.user_sessions import UserSessionModel
from src.models.users import UserModel
from src.modules.auth.auth_dto import (
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetVerifyRequest,
    RegisterRequest,
)
from src.modules.auth.auth_service import (
    AuthService,
    _hash_password,
    _verify_password,
    decode_access_token,
)
from src.modules.auth.password_reset_service import (
    PasswordResetService,
    build_password_reset_message,
    sender_header,
)
from tests.auth_helpers import (
    SYNTHETIC_ACCESS_MATERIAL,
    SYNTHETIC_REFRESH_MATERIAL,
    make_token,
    use_synthetic_auth,
)

ONE_MINUTE = timedelta(minutes=1)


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


class _ScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalar_one(self):
        return self.value


def _user(status: str = "active", role: str = "user") -> UserModel:
    now = datetime.now(UTC)
    return UserModel(
        user_id="synthetic-user",
        email="user@example.test",
        password_hash=_hash_password("correct-password-123"),
        role=role,
        status=status,
        created_at=now,
        updated_at=now,
    )


class AuthJwtFlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        use_synthetic_auth(self)

    async def test_password_reset_verifies_and_consumes_credential_and_revokes_refresh(self):
        user = _user()
        db = AsyncMock()
        db.execute.return_value = _ScalarResult(user)
        db.add = Mock()
        db.get.return_value = None
        auth = AuthService(db)
        prior = auth._issue(user).refresh_token
        service = PasswordResetService(db)
        delivery = await service.request(user.email)
        self.assertIsNotNone(delivery)
        assert delivery is not None
        _, otp = delivery
        challenge = db.add.call_args.args[0]
        db.get.return_value = challenge
        self.assertNotEqual(challenge.digest, otp)
        self.assertIsNone(await service.request(user.email))
        result = await service.verify(PasswordResetVerifyRequest(email=user.email, otp=otp))
        with self.assertRaises(HTTPException):
            await service.verify(PasswordResetVerifyRequest(email=user.email, otp=otp))
        body = PasswordResetConfirmRequest(
            email=user.email, reset_token=result.reset_token, password="new-synthetic-password"
        )
        await service.confirm(body)
        self.assertTrue(_verify_password(body.password, user.password_hash))
        self.assertIsNotNone(user.password_reset_at)
        with self.assertRaises(HTTPException):
            await service.confirm(body)
        with self.assertRaises(HTTPException):
            await auth.refresh(prior)
        await auth.refresh(auth._issue(user).refresh_token)

    async def test_password_reset_limits_invalid_attempts_and_expiration(self):
        user = _user()
        db = AsyncMock()
        db.execute.return_value = _ScalarResult(user)
        db.add = Mock()
        db.get.return_value = None
        service = PasswordResetService(db)
        delivery = await service.request(user.email)
        assert delivery is not None
        _, otp = delivery
        challenge = db.add.call_args.args[0]
        db.get.return_value = challenge
        wrong = "000000" if otp != "000000" else "111111"
        for _ in range(5):
            with self.assertRaises(HTTPException):
                await service.verify(PasswordResetVerifyRequest(email=user.email, otp=wrong))
        self.assertIsNone(challenge.digest)
        with self.assertRaises(HTTPException):
            await service.verify(PasswordResetVerifyRequest(email=user.email, otp=otp))
        challenge.requested_at -= timedelta(minutes=2)
        delivery = await service.request(user.email)
        assert delivery is not None
        challenge.expires_at = datetime.now(UTC) - ONE_MINUTE
        with self.assertRaises(HTTPException):
            await service.verify(PasswordResetVerifyRequest(email=user.email, otp=delivery[1]))
        db.execute.return_value = _ScalarResult(None)
        self.assertIsNone(await service.request("missing@example.test"))

    def test_password_reset_sender_shows_brand_name_for_bare_address(self):
        from email.utils import parseaddr

        header = sender_header(" tga@example.test ")
        self.assertEqual(header, "TGALangThang <tga@example.test>")
        self.assertEqual(parseaddr(header), ("TGALangThang", "tga@example.test"))
        # A value that already names the sender is kept as configured.
        self.assertEqual(sender_header("Team <t@example.test>"), "Team <t@example.test>")
        message = build_password_reset_message(header, "traveler@example.test", "482910")
        self.assertEqual(parseaddr(message["From"])[1], "tga@example.test")

    def test_password_reset_email_template_has_themed_html_and_plain_fallback(self):
        message = build_password_reset_message(
            "no-reply@tourguide.test", "traveler@example.test", "482910"
        )
        self.assertEqual(message["From"], "no-reply@tourguide.test")
        self.assertEqual(message["To"], "traveler@example.test")
        self.assertIn("Tour Guide", message["Subject"])
        self.assertTrue(message.is_multipart())

        plain_part = message.get_body(preferencelist=("plain",))
        html_part = message.get_body(preferencelist=("html",))
        self.assertIsNotNone(plain_part)
        self.assertIsNotNone(html_part)
        assert plain_part is not None and html_part is not None

        plain_text = plain_part.get_content()
        html_text = html_part.get_content()
        self.assertIn("482910", plain_text)
        self.assertIn("10 phút", plain_text)
        self.assertIn("482910", html_text)
        self.assertIn("#F4F2EC", html_text)
        self.assertIn("#16201B", html_text)
        self.assertIn("#C8DC3C", html_text)
        self.assertIn("Khôi phục tài khoản", html_text)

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
        with self.assertRaises(HTTPException) as limit:
            await AuthService(db).login(
                LoginRequest(email="user@example.test", password="example-password-123")
            )
        self.assertEqual(limit.exception.status_code, 429)
        self.assertEqual(db.execute.await_count, 2)
        db.commit.assert_awaited_once()
        self.assertEqual(db.add.call_args.args[0].outcome, "denied")
        self.assertEqual(db.add.call_args.args[0].metadata_json, {"reason": "rate_limited"})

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
        self.assertEqual(
            jwt.decode(result.access_token, SYNTHETIC_ACCESS_MATERIAL, algorithms=["HS256"])[
                "role"
            ],
            "user",
        )
        events = [call.args[0] for call in db.add.call_args_list]
        audit = next(item for item in events if isinstance(item, AuditAccessLogModel))
        self.assertEqual(audit.outcome, "allowed")
        self.assertEqual(audit.subject_user_id, user.user_id)
        self.assertNotIn(user.email, str(audit.metadata_json) + str(audit.resource_id))
        db.commit.assert_awaited_once()

    async def test_register_issues_access_and_refresh_jwt_with_separate_secrets(self):
        db = _MemoryDb()
        response = await AuthService(db).register(
            RegisterRequest(email="USER@example.test", password="example-password-123")
        )
        user = next(item for item in db.added if isinstance(item, UserModel))
        self.assertEqual(user.email, "user@example.test")
        self.assertTrue(_verify_password("example-password-123", user.password_hash))
        self.assertFalse(_verify_password("wrong-password", user.password_hash))
        self.assertFalse(any(isinstance(item, UserSessionModel) for item in db.added))
        self.assertEqual(db.commits, 1)

        access = jwt.decode(response.access_token, SYNTHETIC_ACCESS_MATERIAL, algorithms=["HS256"])
        refresh = jwt.decode(
            response.refresh_token, SYNTHETIC_REFRESH_MATERIAL, algorithms=["HS256"]
        )
        self.assertEqual(access["sub"], user.user_id)
        self.assertEqual(access["type"], "access")
        self.assertEqual(access["role"], "user")
        self.assertEqual(refresh["sub"], user.user_id)
        self.assertEqual(refresh["type"], "refresh")
        self.assertNotIn("role", refresh)
        self.assertNotIn("sid", access)
        self.assertTrue(access["jti"] and refresh["jti"])
        self.assertNotEqual(access["jti"], refresh["jti"])
        self.assertGreater(refresh["exp"], access["exp"])
        self.assertGreater(response.expires_at, datetime.now(UTC))
        # Each token only verifies with its own secret.
        with self.assertRaises(jwt.InvalidSignatureError):
            jwt.decode(response.access_token, SYNTHETIC_REFRESH_MATERIAL, algorithms=["HS256"])
        with self.assertRaises(jwt.InvalidSignatureError):
            jwt.decode(response.refresh_token, SYNTHETIC_ACCESS_MATERIAL, algorithms=["HS256"])

    async def test_refresh_issues_only_a_new_access_token_with_current_role(self):
        user = _user(role="operator")
        db = Mock()
        db.execute = AsyncMock(side_effect=[_ScalarResult(user)])
        refresh_token = make_token(user.user_id, token_type="refresh")

        rotated = await AuthService(db).refresh(refresh_token)

        claims = decode_access_token(rotated.access_token)
        self.assertEqual(claims.user_id, user.user_id)
        self.assertEqual(claims.role, "operator")
        self.assertNotIn("refresh_token", rotated.model_dump())
        self.assertGreater(rotated.expires_at, datetime.now(UTC))
        db.add.assert_not_called()

    async def test_refresh_rejects_invalid_tokens_without_database_access(self):
        db = Mock()
        db.execute = AsyncMock()
        bad_tokens = (
            "not-a-jwt",
            make_token("synthetic-user", "user"),  # access token, wrong type and secret
            make_token("synthetic-user", token_type="refresh", secret=SYNTHETIC_ACCESS_MATERIAL),
            make_token("synthetic-user", token_type="refresh", jti=None),
            make_token("synthetic-user", token_type="refresh", lifetime=-ONE_MINUTE),
        )
        for token in bad_tokens:
            with self.subTest(token=token[:12]):
                with self.assertRaises(HTTPException) as error:
                    await AuthService(db).refresh(token)
                self.assertEqual(error.exception.status_code, 401)
        db.execute.assert_not_awaited()

    async def test_refresh_rejects_inactive_or_missing_user(self):
        for user in (None, _user(status="banned")):
            db = Mock()
            db.execute = AsyncMock(side_effect=[_ScalarResult(user)])
            with self.assertRaises(HTTPException) as error:
                await AuthService(db).refresh(make_token("synthetic-user", token_type="refresh"))
            self.assertEqual(error.exception.status_code, 401)

    def test_logout_requires_the_callers_refresh_token(self):
        AuthService.logout("synthetic-user", make_token("synthetic-user", token_type="refresh"))
        with self.assertRaises(HTTPException) as error:
            AuthService.logout("other-user", make_token("synthetic-user", token_type="refresh"))
        self.assertEqual(error.exception.status_code, 401)


class AuthMiddlewareTests(unittest.TestCase):
    def setUp(self):
        use_synthetic_auth(self)
        self.client = TestClient(app)

    def _session(self, token: str):
        return self.client.get("/api/auth/session", headers={"Authorization": f"Bearer {token}"})

    def test_login_openapi_documents_rate_limit_envelope(self):
        responses = self.client.get("/openapi.json").json()["paths"]["/api/auth/login"]["post"][
            "responses"
        ]
        self.assertEqual(
            responses["429"]["content"]["application/json"]["schema"]["$ref"],
            "#/components/schemas/ErrorEnvelope",
        )

    def test_private_api_requires_bearer_and_public_routes_remain_public(self):
        denied = self.client.get("/api/profile")
        self.assertEqual(denied.status_code, 401)
        self.assertEqual(set(denied.json()), {"path", "timestamp", "detail"})
        self.assertEqual(self.client.get("/api/health/liveness").status_code, 200)
        self.assertNotEqual(self.client.post("/api/auth/register", json={}).status_code, 401)

    def test_valid_access_token_is_accepted_without_database(self):
        response = self._session(make_token("synthetic-user", "admin"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"user_id": "synthetic-user"})

    def test_rejects_refresh_expired_unsigned_and_incomplete_tokens(self):
        bad_tokens = {
            "refresh": make_token("synthetic-user", token_type="refresh"),
            "expired": make_token("synthetic-user", lifetime=-ONE_MINUTE),
            "wrong-secret": make_token("synthetic-user", secret=SYNTHETIC_REFRESH_MATERIAL),
            "no-jti": make_token("synthetic-user", jti=None),
            "no-role": make_token("synthetic-user", role=None),
            "unknown-role": make_token("synthetic-user", "superuser"),
            "garbage": "invalid.jwt",
        }
        for name, token in bad_tokens.items():
            with self.subTest(name):
                response = self._session(token)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.json()["detail"], "Authentication required")

    def test_invalid_jwt_cannot_reach_role_protected_route(self):
        response = self.client.get(
            "/api/admin/configs", headers={"Authorization": "Bearer invalid.jwt"}
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["path"], "/api/admin/configs")

    def test_role_protected_route_returns_403_for_disallowed_role(self):
        for role in ("user", "operator"):
            with self.subTest(role=role):
                response = self.client.get(
                    "/api/admin/configs",
                    headers={"Authorization": f"Bearer {make_token('u', role)}"},
                )
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json()["detail"], "Insufficient permissions")


class RoleMiddlewareTests(unittest.IsolatedAsyncioTestCase):
    async def test_allows_any_of_several_roles(self):
        guard = role_middleware(UserRole.ADMIN, UserRole.OPERATOR)
        for role in ("admin", "operator"):
            user = AuthenticatedUser(user_id="u", role=role, jti="j")
            self.assertIs(await guard(user), user)
        with self.assertRaises(HTTPException) as denied:
            await guard(AuthenticatedUser(user_id="u", role="user", jti="j"))
        self.assertEqual(denied.exception.status_code, 403)

    def test_rejects_empty_or_unknown_roles_at_definition(self):
        with self.assertRaises(ValueError):
            role_middleware()
        with self.assertRaises(ValueError):
            role_middleware("superuser")
        self.assertIsNotNone(role_middleware("admin", "operator"))
