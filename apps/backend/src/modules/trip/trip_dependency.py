from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.middlewares.auth_middleware import CurrentUser
from src.modules.trip.trip_planning_service import TripPlanningService
from src.modules.trip.trip_review_service import TripReviewService
from src.modules.trip.trip_service import TripService


def get_trip_service(session: Annotated[AsyncSession, Depends(get_db)]) -> TripService:
    return TripService(session)


TripServiceDep = Annotated[TripService, Depends(get_trip_service)]


def get_trip_planning_service(
    session: Annotated[AsyncSession, Depends(get_db)],
    current_user: CurrentUser,
) -> TripPlanningService:
    return TripPlanningService(session, session_jti=current_user.jti)


TripPlanningServiceDep = Annotated[TripPlanningService, Depends(get_trip_planning_service)]


def get_trip_review_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> TripReviewService:
    return TripReviewService(session)


TripReviewServiceDep = Annotated[TripReviewService, Depends(get_trip_review_service)]
