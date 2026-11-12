"""Media service provider."""

from src.modules.media.media_service import MediaService


def get_media_service() -> MediaService:
    return MediaService()
