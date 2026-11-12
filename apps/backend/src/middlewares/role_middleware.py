"""Authorization guard: allows a request when the JWT role is one of the allowed roles."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status

from src.middlewares.auth_middleware import AuthenticatedUser, auth_middleware
from src.models.base_model import UserRole

VALID_USER_ROLES: frozenset[str] = frozenset(role.value for role in UserRole)


def role_middleware(
    *allowed_roles: UserRole | str,
) -> Callable[[AuthenticatedUser], Awaitable[AuthenticatedUser]]:
    """Build a dependency, e.g. `Depends(role_middleware(UserRole.ADMIN, UserRole.OPERATOR))`.

    The caller passes when its JWT role matches at least one allowed role; otherwise 403.
    """
    if not allowed_roles:
        raise ValueError("At least one allowed role is required")
    allowed = frozenset(str(role) for role in allowed_roles)
    if not allowed.issubset(VALID_USER_ROLES):
        raise ValueError("Unsupported role specified")

    async def _require_allowed_role(
        current_user: Annotated[AuthenticatedUser, Depends(auth_middleware)],
    ) -> AuthenticatedUser:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions"
            )
        return current_user

    return _require_allowed_role
