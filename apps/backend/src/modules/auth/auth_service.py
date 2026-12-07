import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast

import jwt
from fastapi import HTTPException, status
from jwt import InvalidTokenError
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.setting import get_settings
from src.models.audit_access_logs import AuditAccessLogModel
from src.models.base_model import UserRole, UserStatus
from src.models.user_profiles import UserProfileModel
from src.models.users import UserModel
from src.modules.auth.auth_dto import (
    AccessTokenResponse,
    AuthTokenResponse,
    LoginRequest,
    RegisterRequest,
)
from src.modules.auth.auth_dto import (
    UserRole as UserRoleType,
)
from src.modules.auth.auth_dto import (
    UserStatus as UserStatusType,
)

ACCESS_LIFETIME = timedelta(minutes=15)
REFRESH_LIFETIME = timedelta(days=7)
LOGIN_FAILURE_WINDOW = timedelta(minutes=15)
LOGIN_MAX_FAILURES = 5
MIN_SECRET_BYTES = 32
SUPPORTED_JWT_ALGORITHM = "HS256"
VALID_USER_ROLES: frozenset[str] = frozenset(role.value for role in UserRole)
REQUIRED_TOKEN_CLAIMS = ["sub", "jti", "type", "iat", "exp"]

TokenType = Literal["access", "refresh"]


@dataclass(frozen=True)
class JwtSecrets:
    access_secret: str
    refresh_secret: str
    algorithm: str


@dataclass(frozen=True)
class TokenClaims:
    """Validated claims shared by access and refresh tokens."""

    user_id: str
    jti: str
    role: str | None
    expires_at: datetime | None = None
    password_version: str | None = None


def get_jwt_secrets() -> JwtSecrets:
    """Return the signing configuration or answer 503 when it is missing or unsafe."""
    settings = get_settings()
    access_secret = settings.access_secret
    refresh_secret = settings.refresh_secret
    if (
        not access_secret
        or not refresh_secret
        or len(access_secret.encode()) < MIN_SECRET_BYTES
        or len(refresh_secret.encode()) < MIN_SECRET_BYTES
        or access_secret == refresh_secret
        or settings.jwt_algorithm != SUPPORTED_JWT_ALGORITHM
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured",
        )
    return JwtSecrets(access_secret, refresh_secret, settings.jwt_algorithm)


def _unauthorized(detail: str = "Authentication required") -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


def _encode_token(
    *,
    user_id: str,
    token_type: TokenType,
    issued_at: datetime,
    expires_at: datetime,
    secret: str,
    algorithm: str,
    role: str | None = None,
    password_version: str | None = None,
) -> str:
    payload: dict[str, Any] = {
        "sub": user_id,
        "jti": uuid.uuid4().hex,
        "type": token_type,
        "iat": issued_at,
        "exp": expires_at,
    }
    if role is not None:
        payload["role"] = role
    if password_version is not None:
        payload["pwd"] = password_version
    return jwt.encode(payload, secret, algorithm=algorithm)


def _decode_token(token: str, *, token_type: TokenType) -> TokenClaims:
    jwt_secrets = get_jwt_secrets()
    secret = jwt_secrets.access_secret if token_type == "access" else jwt_secrets.refresh_secret
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[jwt_secrets.algorithm],
            options={"require": REQUIRED_TOKEN_CLAIMS},
        )
    except InvalidTokenError:
        raise _unauthorized() from None

    subject = payload.get("sub")
    jti = payload.get("jti")
    role = payload.get("role")
    if (
        payload.get("type") != token_type
        or not isinstance(subject, str)
        or not subject.strip()
        or subject != subject.strip()
        or len(subject) > 128
        or not isinstance(jti, str)
        or not jti.strip()
        or len(jti) > 64
    ):
        raise _unauthorized()
    if token_type == "access" and role not in VALID_USER_ROLES:
        raise _unauthorized()
    try:
        expires_at = datetime.fromtimestamp(float(payload["exp"]), tz=UTC)
    except (TypeError, ValueError, OverflowError):
        raise _unauthorized() from None
    return TokenClaims(
        user_id=subject,
        jti=jti,
        role=role if token_type == "access" else None,
        expires_at=expires_at,
        password_version=payload.get("pwd") if isinstance(payload.get("pwd"), str) else None,
    )


def decode_access_token(token: str) -> TokenClaims:
    """Verify an access JWT (ACCESS_SECRET) and return its claims; 401 when invalid."""
    return _decode_token(token, token_type="access")


def decode_refresh_token(token: str) -> TokenClaims:
    """Verify a refresh JWT (REFRESH_SECRET) and return its claims; 401 when invalid."""
    return _decode_token(token, token_type="refresh")


def _hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    return "scrypt$16384$8$1$" + salt.hex() + "$" + digest.hex()


def _verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt" or (int(n), int(r), int(p)) != (16384, 8, 1):
            return False
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
        return hmac.compare_digest(actual, bytes.fromhex(digest))
    except (ValueError, TypeError):
        return False


def _password_version(user: UserModel) -> str:
    return hmac.new(
        get_jwt_secrets().refresh_secret.encode(),
        f"refresh-password:{user.user_id}:{user.password_hash}".encode(),
        hashlib.sha256,
    ).hexdigest()


class AuthService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    @staticmethod
    def _login_fingerprint(email: str) -> str:
        secret = get_jwt_secrets().access_secret
        return hmac.new(secret.encode(), email.encode(), hashlib.sha256).hexdigest()

    def _audit_login(
        self,
        *,
        fingerprint: str,
        user_id: str | None,
        allowed: bool,
        now: datetime,
        rate_limited: bool = False,
    ) -> None:
        self.db.add(
            AuditAccessLogModel(
                audit_access_log_id=uuid.uuid4(),
                actor_user_id=user_id if allowed else None,
                subject_user_id=user_id,
                action="login",
                resource_type="auth_login",
                resource_id=fingerprint,
                outcome="allowed" if allowed else "denied",
                metadata_json={"reason": "rate_limited"} if rate_limited else {},
                created_at=now,
            )
        )

    @staticmethod
    def _issue_access(user: UserModel, now: datetime) -> tuple[str, datetime]:
        jwt_secrets = get_jwt_secrets()
        access_expiry = now + ACCESS_LIFETIME
        access_token = _encode_token(
            user_id=user.user_id,
            token_type="access",
            issued_at=now,
            expires_at=access_expiry,
            secret=jwt_secrets.access_secret,
            algorithm=jwt_secrets.algorithm,
            role=user.role,
        )
        return access_token, access_expiry

    def _issue(self, user: UserModel, *, display_name: str | None = None) -> AuthTokenResponse:
        """Sign a stateless access/refresh JWT pair; nothing is stored server-side."""
        jwt_secrets = get_jwt_secrets()
        now = datetime.now(UTC)
        access_token, access_expiry = self._issue_access(user, now)
        refresh_token = _encode_token(
            user_id=user.user_id,
            token_type="refresh",
            issued_at=now,
            expires_at=now + REFRESH_LIFETIME,
            secret=jwt_secrets.refresh_secret,
            algorithm=jwt_secrets.algorithm,
            password_version=_password_version(user),
        )
        return AuthTokenResponse(
            email=user.email,
            display_name=display_name,
            role=cast(UserRoleType, user.role),
            status=cast(UserStatusType, user.status),
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=access_expiry,
        )

    async def _display_name(self, user_id: str) -> str | None:
        profile = (
            await self.db.execute(
                select(UserProfileModel).where(UserProfileModel.user_id == user_id)
            )
        ).scalar_one_or_none()
        return profile.display_name if profile else None

    async def register(self, body: RegisterRequest) -> AuthTokenResponse:
        email = body.email.strip().lower()
        if (
            await self.db.execute(select(UserModel.user_id).where(UserModel.email == email))
        ).first():
            raise HTTPException(status_code=409, detail="Email already registered")
        now = datetime.now(UTC)
        user = UserModel(
            user_id=str(uuid.uuid4()),
            email=email,
            password_hash=_hash_password(body.password),
            role="user",
            status="active",
            created_at=now,
            updated_at=now,
        )
        self.db.add(user)
        # Flush the parent before profile/session inserts, which have FK owner checks.
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise HTTPException(status_code=409, detail="Email already registered") from None
            raise
        self.db.add(
            UserProfileModel(
                user_id=user.user_id,
                display_name=body.display_name,
                locale=body.locale,
                preferences_json={},
                default_budget_vnd=None,
                created_at=now,
                updated_at=now,
            )
        )
        result = self._issue(user, display_name=body.display_name)
        try:
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise HTTPException(status_code=409, detail="Email already registered") from None
            raise
        return result

    async def login(self, body: LoginRequest) -> AuthTokenResponse:
        email = body.email.strip().lower()
        now = datetime.now(UTC)
        fingerprint = self._login_fingerprint(email)
        # Serialize attempts for one account so parallel requests share the same limit.
        lock_key = int.from_bytes(bytes.fromhex(fingerprint[:16]), "big", signed=True)
        await self.db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_key})
        failures = (
            await self.db.execute(
                select(func.count())
                .select_from(AuditAccessLogModel)
                .where(
                    AuditAccessLogModel.action == "login",
                    AuditAccessLogModel.resource_type == "auth_login",
                    AuditAccessLogModel.resource_id == fingerprint,
                    AuditAccessLogModel.outcome == "denied",
                    AuditAccessLogModel.metadata_json["reason"]
                    .as_string()
                    .is_distinct_from("rate_limited"),
                    AuditAccessLogModel.created_at >= now - LOGIN_FAILURE_WINDOW,
                )
            )
        ).scalar_one()
        if failures >= LOGIN_MAX_FAILURES:
            self._audit_login(
                fingerprint=fingerprint, user_id=None, allowed=False, now=now, rate_limited=True
            )
            await self.db.commit()
            raise HTTPException(status_code=429, detail="Too many login attempts")
        user = (
            await self.db.execute(select(UserModel).where(UserModel.email == email))
        ).scalar_one_or_none()
        if user is None or not _verify_password(body.password, user.password_hash):
            self._audit_login(
                fingerprint=fingerprint,
                user_id=user.user_id if user else None,
                allowed=False,
                now=now,
            )
            await self.db.commit()
            raise HTTPException(status_code=401, detail="Invalid credentials")
        if user.status != UserStatus.ACTIVE.value:
            self._audit_login(fingerprint=fingerprint, user_id=user.user_id, allowed=False, now=now)
            await self.db.commit()
            raise HTTPException(status_code=401, detail="User account is inactive")
        result = self._issue(user, display_name=await self._display_name(user.user_id))
        self._audit_login(fingerprint=fingerprint, user_id=user.user_id, allowed=True, now=now)
        await self.db.commit()
        return result

    async def refresh(self, refresh_token: str) -> AccessTokenResponse:
        """Exchange a valid refresh JWT for a new access JWT carrying the user's current role.

        The refresh token is not rotated: the client keeps it until it expires.
        """
        claims = decode_refresh_token(refresh_token)
        user = (
            await self.db.execute(select(UserModel).where(UserModel.user_id == claims.user_id))
        ).scalar_one_or_none()
        if user is None or user.status != UserStatus.ACTIVE.value:
            raise _unauthorized()
        if claims.password_version is None:
            if user.password_reset_at is not None:
                raise _unauthorized()
        elif not hmac.compare_digest(claims.password_version, _password_version(user)):
            raise _unauthorized()
        access_token, access_expiry = self._issue_access(user, datetime.now(UTC))
        return AccessTokenResponse(access_token=access_token, expires_at=access_expiry)

    @staticmethod
    def logout(user_id: str, refresh_token: str) -> None:
        """Stateless logout: the client discards its tokens; the refresh JWT must be the caller's.

        Server-side revocation would need a `jti` denylist, which is not part of the schema.
        """
        if decode_refresh_token(refresh_token).user_id != user_id:
            raise _unauthorized()
