"""Authentication guard: validates the stateless Bearer access JWT."""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.modules.auth.auth_service import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


@dataclass(frozen=True)
class AuthenticatedUser:
    """Identity derived only from a validated access JWT (`sub`, `role`, `jti`)."""

    user_id: str
    role: str
    jti: str
    expires_at: datetime | None = None


def auth_middleware(request: Request, credentials: BearerCredentials) -> AuthenticatedUser:
    """Require a valid access JWT signed with ACCESS_SECRET.

    Answers 401 for a missing, malformed, expired or wrong-type token (a refresh token is
    rejected) and 503 when ACCESS_SECRET/REFRESH_SECRET are not configured. No database access:
    the token itself is the session.
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    claims = decode_access_token(credentials.credentials)
    if claims.role is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    user = AuthenticatedUser(
        user_id=claims.user_id, role=claims.role, jti=claims.jti, expires_at=claims.expires_at
    )
    request.state.user_id = user.user_id
    return user


CurrentUser = Annotated[AuthenticatedUser, Depends(auth_middleware)]
