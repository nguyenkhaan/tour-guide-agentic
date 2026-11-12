"""Request-scoped media service provider."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.storage import StorageService, get_storage_service
from src.db import get_db
from src.modules.media.media_service import MediaService


def get_media_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageService, Depends(get_storage_service)],
) -> MediaService:
    return MediaService(db=db, storage=storage)
