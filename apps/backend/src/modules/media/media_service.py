"""Deterministic media metadata stub service."""

from uuid import UUID

from fastapi import HTTPException, status

from src.modules.media.media_dto import MediaFileResponse, UploadMediaRequest


class MediaService:
    async def upload_media(self, body: UploadMediaRequest, subject: str) -> MediaFileResponse:
        del body, subject
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Media object storage capability is not enabled",
        )

    async def get_media(self, media_file_id: UUID, subject: str) -> MediaFileResponse:
        del media_file_id, subject
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Media object storage capability is not enabled",
        )
