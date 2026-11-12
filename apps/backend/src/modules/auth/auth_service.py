import hashlib
import hmac
import secrets
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated, cast

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dtos.auth import (
    AuthTokenResponse,
    LoginRequest,
    RegisterRequest,
)
from src.api.dtos.auth import (
    UserRole as UserRoleType,
)
from src.api.dtos.auth import (
    UserStatus as UserStatusType,
)
from src.core.setting import get_settings
from src.db import get_db
from src.models.audit_access_logs import AuditAccessLogModel
from src.models.base_model import UserRole, UserStatus
from src.models.user_profiles import UserProfileModel
from src.models.user_sessions import UserSessionModel
from src.models.users import UserModel

ACCESS_LIFETIME = timedelta(minutes=15)
REFRESH_LIFETIME = timedelta(days=7)
LOGIN_FAILURE_WINDOW = timedelta(minutes=15)
LOGIN_MAX_FAILURES = 5


def _auth_settings() -> tuple[str, str]:
    settings = get_settings()
    if (
        not settings.jwt_secret
        or len(settings.jwt_secret.encode()) < 32
        or settings.jwt_algorithm != "HS256"
    ):
        raise HTTPException(status_code=503, detail="Authentication service is not configured")
    return settings.jwt_secret, settings.jwt_algorithm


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


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AuthService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    @staticmethod
    def _login_fingerprint(email: str) -> str:
        secret, _ = _auth_settings()
        return hmac.new(secret.encode(), email.encode(), hashlib.sha256).hexdigest()

    def _audit_login(
        self, *, fingerprint: str, user_id: str | None, allowed: bool, now: datetime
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
                metadata_json={},
                created_at=now,
            )
        )

    async def _issue(
        self,
        user: UserModel,
        *,
        device_label: str | None = None,
        display_name: str | None = None,
    ) -> AuthTokenResponse:
        secret, algorithm = _auth_settings()
        now = datetime.now(UTC)
        session_id = uuid.uuid4()
        refresh_token = secrets.token_urlsafe(48)
        self.db.add(
            UserSessionModel(
                session_id=session_id,
                user_id=user.user_id,
                refresh_token_hash=_token_hash(refresh_token),
                device_label=device_label,
                created_at=now,
                expires_at=now + REFRESH_LIFETIME,
            )
        )
        access_expiry = now + ACCESS_LIFETIME
        access_token = jwt.encode(
            {
                "sub": user.user_id,
                "sid": str(session_id),
                "type": "access",
                "iat": now,
                "exp": access_expiry,
            },
            secret,
            algorithm=algorithm,
        )
        return AuthTokenResponse(
            session_id=session_id,
            email=user.email,
            display_name=display_name,
            role=cast(UserRoleType, user.role),
            status=cast(UserStatusType, user.status),
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=access_expiry,
        )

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
        result = await self._issue(user, display_name=body.display_name)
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
                    AuditAccessLogModel.created_at >= now - LOGIN_FAILURE_WINDOW,
                )
            )
        ).scalar_one()
        if failures >= LOGIN_MAX_FAILURES:
            self._audit_login(fingerprint=fingerprint, user_id=None, allowed=False, now=now)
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
        profile = (
            await self.db.execute(
                select(UserProfileModel).where(UserProfileModel.user_id == user.user_id)
            )
        ).scalar_one_or_none()
        result = await self._issue(
            user,
            device_label=body.device_label,
            display_name=profile.display_name if profile else None,
        )
        self._audit_login(fingerprint=fingerprint, user_id=user.user_id, allowed=True, now=now)
        await self.db.commit()
        return result

    async def refresh(self, refresh_token: str) -> AuthTokenResponse:
        now = datetime.now(UTC)
        session = (
            await self.db.execute(
                select(UserSessionModel)
                .where(UserSessionModel.refresh_token_hash == _token_hash(refresh_token))
                .with_for_update()
            )
        ).scalar_one_or_none()
        if session is None:
            raise HTTPException(status_code=401, detail="Invalid refresh token")
        if session.revoked_at is not None:
            await self.db.execute(
                update(UserSessionModel)
                .where(
                    UserSessionModel.user_id == session.user_id,
                    UserSessionModel.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            await self.db.commit()
            raise HTTPException(status_code=401, detail="Invalid refresh token")
        if session.expires_at <= now:
            raise HTTPException(status_code=401, detail="Invalid refresh token")
        user = (
            await self.db.execute(select(UserModel).where(UserModel.user_id == session.user_id))
        ).scalar_one_or_none()
        if user is None or user.status != UserStatus.ACTIVE.value:
            raise HTTPException(status_code=401, detail="Authentication required")
        session.revoked_at = now
        session.last_used_at = now
        profile = (
            await self.db.execute(
                select(UserProfileModel).where(UserProfileModel.user_id == user.user_id)
            )
        ).scalar_one_or_none()
        result = await self._issue(
            user,
            device_label=session.device_label,
            display_name=profile.display_name if profile else None,
        )
        await self.db.commit()
        return result

    async def logout(self, user_id: str, refresh_token: str) -> None:
        now = datetime.now(UTC)
        await self.db.execute(
            update(UserSessionModel)
            .where(
                UserSessionModel.user_id == user_id,
                UserSessionModel.refresh_token_hash == _token_hash(refresh_token),
                UserSessionModel.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await self.db.commit()


bearer_scheme = HTTPBearer(auto_error=False)
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]
VALID_USER_ROLES: frozenset[str] = frozenset(role.value for role in UserRole)


def get_authenticated_subject(credentials: BearerCredentials) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )

    settings = get_settings()
    if (
        not settings.jwt_secret
        or len(settings.jwt_secret.encode("utf-8")) < 32
        or settings.jwt_algorithm != "HS256"
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured",
        )

    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub"]},
        )
    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        ) from None

    subject = payload.get("sub")
    if payload.get("type") not in (None, "access"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    if (
        not isinstance(subject, str)
        or not subject.strip()
        or subject != subject.strip()
        or len(subject) > 128
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    return subject


async def get_current_user(
    subject: Annotated[str, Depends(get_authenticated_subject)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserModel:
    result = await db.execute(select(UserModel).where(UserModel.user_id == subject))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    if user.status != UserStatus.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive",
        )
    return user


async def get_current_user_role(
    current_user: Annotated[UserModel, Depends(get_current_user)],
) -> UserRoleType:
    if current_user.role not in VALID_USER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )
    return cast(UserRoleType, current_user.role)


def require_role(
    *allowed_roles: UserRoleType,
) -> Callable[[UserModel], Awaitable[UserModel]]:
    if not allowed_roles:
        raise ValueError("At least one allowed role is required")
    allowed = frozenset(allowed_roles)
    if not allowed.issubset(VALID_USER_ROLES):
        raise ValueError("Unsupported role specified")

    async def _require_allowed_role(
        current_user: Annotated[UserModel, Depends(get_current_user)],
    ) -> UserModel:
        if current_user.status != UserStatus.ACTIVE.value:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is inactive",
            )
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return _require_allowed_role
