"""Media upload and owner-scoped retrieval service."""

import asyncio
import re
from datetime import UTC, datetime
from pathlib import PurePosixPath
from uuid import UUID, uuid4

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.storage import StorageService, StorageServiceError
from src.models.media_files import MediaFileModel
from src.modules.media.media_dto import MediaFileResponse

MAX_MEDIA_FILE_BYTES = 20 * 1024 * 1024  # 20 MB
_READ_CHUNK_BYTES = 64 * 1024
_PRESIGNED_URL_TTL_SECONDS = 3600

ALLOWED_MEDIA_MIME_TYPES: frozenset[str] = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/gif",
        "image/heic",
        "image/heif",
        "application/pdf",
    }
)

_STORAGE_UNAVAILABLE_ERRORS: tuple[type[Exception], ...] = (
    StorageServiceError,
    BotoCoreError,
    ClientError,
    ConnectionError,
    TimeoutError,
    OSError,
)


def _normalize_mime_type(raw_content_type: str | None) -> str:
    if raw_content_type is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Unsupported or missing media content type",
        )
    mime_type = raw_content_type.split(";", 1)[0].strip().lower()
    if mime_type not in ALLOWED_MEDIA_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported media content type: {mime_type or 'empty'}",
        )
    return mime_type


def _normalize_purpose(purpose: str) -> str:
    cleaned = purpose.strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="purpose must not be blank",
        )
    if len(cleaned) > 32:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="purpose must be at most 32 characters",
        )
    return cleaned


def _sanitize_filename(raw_filename: str | None) -> tuple[str | None, str]:
    if raw_filename is None:
        return None, "upload.bin"
    cleaned = raw_filename.replace("\x00", "").strip()
    leaf = PurePosixPath(cleaned.replace("\\", "/")).name
    leaf = re.sub(r"[\x00-\x1f\x7f]", "", leaf).strip()
    if not leaf or leaf in {".", ".."}:
        return None, "upload.bin"
    original_filename = leaf[:255]
    safe_key_name = re.sub(r"[^A-Za-z0-9._-]", "_", leaf).strip("._") or "upload.bin"
    return original_filename, safe_key_name[:255]


def _build_object_key(subject: str, media_file_id: UUID, safe_filename: str) -> str:
    safe_subject = subject.strip().replace("/", "_").replace("\\", "_")
    prefix = f"{safe_subject}/{media_file_id}/"
    max_filename_len = max(1, 500 - len(prefix))
    return f"{prefix}{safe_filename[:max_filename_len]}"


class MediaService:
    def __init__(self, db: AsyncSession, storage: StorageService) -> None:
        self.db = db
        self.storage = storage

    async def upload_media(
        self,
        file: UploadFile,
        subject: str,
        *,
        purpose: str = "chat_attachment",
    ) -> MediaFileResponse:
        try:
            cleaned_purpose = _normalize_purpose(purpose)
            mime_type = _normalize_mime_type(file.content_type)
            data = await self._read_validated_bytes(file)
        finally:
            await file.close()

        original_filename, safe_filename = _sanitize_filename(file.filename)
        media_file_id = uuid4()
        created_at = datetime.now(UTC)
        object_key = _build_object_key(subject, media_file_id, safe_filename)

        row = MediaFileModel(
            media_file_id=media_file_id,
            user_id=subject,
            message_id=None,
            object_key=object_key,
            original_filename=original_filename,
            mime_type=mime_type,
            byte_size=len(data),
            purpose=cleaned_purpose,
            created_at=created_at,
            deleted_at=None,
        )

        uploaded_to_storage = False
        try:
            self.db.add(row)
            await self.db.flush()

            try:
                await asyncio.to_thread(self.storage.ensure_bucket_exists)
                await asyncio.to_thread(self.storage.upload_file, object_key, data, mime_type)
                uploaded_to_storage = True
                presigned_url = await asyncio.to_thread(
                    self.storage.get_presigned_url,
                    object_key,
                    _PRESIGNED_URL_TTL_SECONDS,
                )
            except _STORAGE_UNAVAILABLE_ERRORS as exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Media object storage is unavailable",
                ) from exc

            await self.db.commit()
        except Exception:
            await self.db.rollback()
            if uploaded_to_storage:
                try:
                    await asyncio.to_thread(self.storage.delete_file, object_key)
                except Exception:
                    pass
            raise

        return self._to_response(row, url=presigned_url)

    async def get_media(self, media_file_id: UUID, subject: str) -> MediaFileResponse:
        result = await self.db.execute(
            select(MediaFileModel).where(
                MediaFileModel.media_file_id == media_file_id,
                MediaFileModel.user_id == subject,
                MediaFileModel.deleted_at.is_(None),
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Media file not found",
            )

        try:
            presigned_url = await asyncio.to_thread(
                self.storage.get_presigned_url,
                row.object_key,
                _PRESIGNED_URL_TTL_SECONDS,
            )
        except _STORAGE_UNAVAILABLE_ERRORS as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Media object storage is unavailable",
            ) from exc

        return self._to_response(row, url=presigned_url)

    async def delete_media(self, media_file_id: UUID, subject: str) -> None:
        result = await self.db.execute(
            select(MediaFileModel).where(
                MediaFileModel.media_file_id == media_file_id,
                MediaFileModel.user_id == subject,
                MediaFileModel.deleted_at.is_(None),
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Media file not found",
            )

        row.deleted_at = datetime.now(UTC)
        try:
            await asyncio.to_thread(self.storage.delete_file, row.object_key)
        except Exception:
            pass

        await self.db.commit()

    async def delete_user_media(self, user_id: str) -> int:
        """Clean up all storage objects and soft-delete media metadata for a user."""
        result = await self.db.execute(
            select(MediaFileModel).where(
                MediaFileModel.user_id == user_id,
                MediaFileModel.deleted_at.is_(None),
            )
        )
        rows = list(result.scalars().all())
        now = datetime.now(UTC)
        for row in rows:
            row.deleted_at = now
            try:
                await asyncio.to_thread(self.storage.delete_file, row.object_key)
            except Exception:
                pass
        await self.db.commit()
        return len(rows)

    @staticmethod
    async def _read_validated_bytes(file: UploadFile) -> bytes:
        chunks: list[bytes] = []
        total_bytes = 0
        while True:
            chunk = await file.read(_READ_CHUNK_BYTES)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > MAX_MEDIA_FILE_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Uploaded file exceeds 20 MB limit",
                )
            chunks.append(chunk)

        data = b"".join(chunks)
        if not data:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Uploaded file must not be empty",
            )
        return data

    @staticmethod
    def _to_response(row: MediaFileModel, *, url: str | None) -> MediaFileResponse:
        return MediaFileResponse(
            media_file_id=row.media_file_id,
            original_filename=row.original_filename,
            mime_type=row.mime_type,
            byte_size=row.byte_size,
            purpose=row.purpose,
            created_at=row.created_at,
            url=url,
        )
