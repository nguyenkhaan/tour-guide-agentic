"""Request-scoped UC-01 service provider."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.middlewares.auth_middleware import CurrentUser
from src.modules.trip_profile.trip_profile_service import TripProfileService


def get_trip_profile_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: CurrentUser,
) -> TripProfileService:
    return TripProfileService(db, user=current_user)
