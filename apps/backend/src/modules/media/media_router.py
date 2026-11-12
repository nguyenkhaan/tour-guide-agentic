"""Authenticated media upload, retrieval, and deletion HTTP endpoints."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status

from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.media.media_dependency import get_media_service
from src.modules.media.media_dto import MediaFileResponse
from src.modules.media.media_service import MediaService

router = APIRouter(prefix="/api/media", tags=["media"])

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorEnvelope},
    404: {"model": ErrorEnvelope},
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
    current_user: CurrentUser,
    service: Annotated[MediaService, Depends(get_media_service)],
    file: Annotated[UploadFile, File(...)],
    purpose: Annotated[str, Form()] = "chat_attachment",
) -> MediaFileResponse:
    return await service.upload_media(file=file, subject=current_user.user_id, purpose=purpose)


@router.get("/{media_file_id}", response_model=MediaFileResponse, responses=ERROR_RESPONSES)
async def get_media(
    media_file_id: UUID,
    current_user: CurrentUser,
    service: Annotated[MediaService, Depends(get_media_service)],
) -> MediaFileResponse:
    return await service.get_media(media_file_id, current_user.user_id)


@router.delete(
    "/{media_file_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        401: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        503: {"model": ErrorEnvelope},
    },
)
async def delete_media(
    media_file_id: UUID,
    current_user: CurrentUser,
    service: Annotated[MediaService, Depends(get_media_service)],
) -> Response:
    await service.delete_media(media_file_id, current_user.user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
