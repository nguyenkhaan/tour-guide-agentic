from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, status

from src.core.setting import get_settings
from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.auth.auth_dependency import get_auth_service
from src.modules.auth.auth_dto import (
    AccessTokenResponse,
    AuthTokenResponse,
    LoginRequest,
    LogoutRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PasswordResetVerifyRequest,
    PasswordResetVerifyResponse,
    RefreshTokenRequest,
    RegisterRequest,
    SessionResponse,
)
from src.modules.auth.auth_service import AuthService
from src.modules.auth.password_reset_service import PasswordResetMailer, PasswordResetService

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


@router.post("/password-reset/request", status_code=204, responses=ERROR_RESPONSES)
async def request_password_reset(
    body: PasswordResetRequest, service: AuthServiceDep, background: BackgroundTasks
) -> None:
    mailer = PasswordResetMailer(get_settings())
    delivery = await PasswordResetService(service.db).request(body.email)
    if delivery is not None:
        background.add_task(mailer.send, *delivery)


@router.post(
    "/password-reset/verify",
    response_model=PasswordResetVerifyResponse,
    responses=ERROR_RESPONSES,
)
async def verify_password_reset(
    body: PasswordResetVerifyRequest, service: AuthServiceDep
) -> PasswordResetVerifyResponse:
    return await PasswordResetService(service.db).verify(body)


@router.post("/password-reset/confirm", status_code=204, responses=ERROR_RESPONSES)
async def confirm_password_reset(
    body: PasswordResetConfirmRequest, service: AuthServiceDep
) -> None:
    await PasswordResetService(service.db).confirm(body)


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
