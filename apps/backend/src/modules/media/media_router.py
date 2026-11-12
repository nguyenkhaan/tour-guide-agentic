"""Authenticated media metadata HTTP stub endpoints."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, status

from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.media.media_dependency import get_media_service
from src.modules.media.media_dto import MediaFileResponse, UploadMediaRequest
from src.modules.media.media_service import MediaService

router = APIRouter(prefix="/api/media", tags=["media"])

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorEnvelope},
    422: {"model": ErrorEnvelope},
    503: {"model": ErrorEnvelope},
}


@router.post(
    "",
    response_model=MediaFileResponse,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
)
async def upload_media(
    body: UploadMediaRequest,
    current_user: CurrentUser,
    service: Annotated[MediaService, Depends(get_media_service)],
) -> MediaFileResponse:
    return await service.upload_media(body, current_user.user_id)


@router.get("/{media_file_id}", response_model=MediaFileResponse, responses=ERROR_RESPONSES)
async def get_media(
    media_file_id: UUID,
    current_user: CurrentUser,
    service: Annotated[MediaService, Depends(get_media_service)],
) -> MediaFileResponse:
    return await service.get_media(media_file_id, current_user.user_id)
