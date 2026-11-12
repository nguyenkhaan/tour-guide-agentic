"""Request-scoped community service provider."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.routes.destinations import get_destination_registry
from src.db import get_db
from src.modules.community.community_service import CommunityService
from src.services.destination_registry import DestinationRegistry


def get_community_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    registry: Annotated[DestinationRegistry, Depends(get_destination_registry)],
) -> CommunityService:
    return CommunityService(db=db, registry=registry)
