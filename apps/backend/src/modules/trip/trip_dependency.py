from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.modules.auth.auth_service import get_authenticated_subject
from src.modules.trip.trip_service import TripService


def get_trip_service(session: Annotated[AsyncSession, Depends(get_db)]) -> TripService:
    return TripService(session)


CurrentUserId = Annotated[str, Depends(get_authenticated_subject)]
TripServiceDep = Annotated[TripService, Depends(get_trip_service)]
