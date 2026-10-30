from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.error_models import ErrorEnvelope
from src.modules.auth.auth_service import get_authenticated_subject


class SessionResponse(BaseModel):
    user_id: str


router = APIRouter(prefix="/api/auth", tags=["auth"])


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
