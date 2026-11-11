from collections.abc import Awaitable, Callable
from typing import Annotated, cast

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dtos.auth import UserRole as UserRoleType
from src.core.setting import get_settings
from src.db import get_db
from src.models.base_model import UserRole, UserStatus
from src.models.users import UserModel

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
