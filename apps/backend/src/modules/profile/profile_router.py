"""Authenticated user profile HTTP endpoints."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from src.error_models import ErrorEnvelope
from src.modules.auth.auth_service import get_authenticated_subject
from src.modules.profile.profile_dependency import get_profile_service
from src.modules.profile.profile_dto import UpdateUserProfileRequest, UserProfileResponse
from src.modules.profile.profile_service import ProfileService

router = APIRouter(prefix="/api/profile", tags=["profile"])

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorEnvelope},
    422: {"model": ErrorEnvelope},
    503: {"model": ErrorEnvelope},
}


@router.get("", response_model=UserProfileResponse, responses=ERROR_RESPONSES)
async def get_profile(
    subject: Annotated[str, Depends(get_authenticated_subject)],
    service: Annotated[ProfileService, Depends(get_profile_service)],
) -> UserProfileResponse:
    return await service.get_profile(subject)


@router.patch("", response_model=UserProfileResponse, responses=ERROR_RESPONSES)
async def update_profile(
    body: UpdateUserProfileRequest,
    subject: Annotated[str, Depends(get_authenticated_subject)],
    service: Annotated[ProfileService, Depends(get_profile_service)],
) -> UserProfileResponse:
    return await service.update_profile(body, subject)
