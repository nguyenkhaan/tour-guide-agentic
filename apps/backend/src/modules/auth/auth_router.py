from typing import Annotated, Any

from fastapi import APIRouter, Depends, status

from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.auth.auth_dependency import get_auth_service
from src.modules.auth.auth_dto import (
    AccessTokenResponse,
    AuthTokenResponse,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
    SessionResponse,
)
from src.modules.auth.auth_service import AuthService

router = APIRouter(prefix="/api/auth", tags=["auth"])
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorEnvelope} for code in (401, 409, 422, 429, 503)
}
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


@router.post(
    "/register", response_model=AuthTokenResponse, status_code=201, responses=ERROR_RESPONSES
)
async def register(body: RegisterRequest, service: AuthServiceDep) -> AuthTokenResponse:
    return await service.register(body)


@router.post("/login", response_model=AuthTokenResponse, responses=ERROR_RESPONSES)
async def login(body: LoginRequest, service: AuthServiceDep) -> AuthTokenResponse:
    return await service.login(body)


@router.post("/refresh", response_model=AccessTokenResponse, responses=ERROR_RESPONSES)
async def refresh(body: RefreshTokenRequest, service: AuthServiceDep) -> AccessTokenResponse:
    return await service.refresh(body.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, responses=ERROR_RESPONSES)
async def logout(
    body: LogoutRequest,
    current_user: CurrentUser,
) -> None:
    AuthService.logout(current_user.user_id, body.refresh_token)


@router.get(
    "/session",
    response_model=SessionResponse,
    responses={
        401: {"model": ErrorEnvelope, "description": "Bearer token is missing or invalid"},
        503: {"model": ErrorEnvelope, "description": "JWT verification is not configured"},
    },
)
async def get_session(current_user: CurrentUser) -> SessionResponse:
    return SessionResponse(user_id=current_user.user_id)
