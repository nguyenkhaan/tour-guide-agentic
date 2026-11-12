from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dtos.auth import (
    AuthTokenResponse,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
)
from src.db import get_db
from src.error_models import ErrorEnvelope
from src.modules.auth.auth_service import AuthService, get_authenticated_subject


class SessionResponse(BaseModel):
    user_id: str


router = APIRouter(prefix="/api/auth", tags=["auth"])
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorEnvelope} for code in (401, 409, 422, 429, 503)
}


@router.post(
    "/register", response_model=AuthTokenResponse, status_code=201, responses=ERROR_RESPONSES
)
async def register(
    body: RegisterRequest, db: Annotated[AsyncSession, Depends(get_db)]
) -> AuthTokenResponse:
    return await AuthService(db).register(body)


@router.post("/login", response_model=AuthTokenResponse, responses=ERROR_RESPONSES)
async def login(
    body: LoginRequest, db: Annotated[AsyncSession, Depends(get_db)]
) -> AuthTokenResponse:
    return await AuthService(db).login(body)


@router.post("/refresh", response_model=AuthTokenResponse, responses=ERROR_RESPONSES)
async def refresh(
    body: RefreshTokenRequest, db: Annotated[AsyncSession, Depends(get_db)]
) -> AuthTokenResponse:
    return await AuthService(db).refresh(body.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, responses=ERROR_RESPONSES)
async def logout(
    body: LogoutRequest,
    subject: Annotated[str, Depends(get_authenticated_subject)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await AuthService(db).logout(subject, body.refresh_token)


@router.get(
    "/session",
    response_model=SessionResponse,
    responses={
        401: {"model": ErrorEnvelope, "description": "Bearer token is missing or invalid"},
        503: {"model": ErrorEnvelope, "description": "JWT verification is not configured"},
    },
)
async def get_session(
    subject: Annotated[str, Depends(get_authenticated_subject)],
) -> SessionResponse:
    return SessionResponse(user_id=subject)
