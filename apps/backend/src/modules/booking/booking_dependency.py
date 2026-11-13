from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.modules.booking.booking_service import BookingService
from src.modules.trip.trip_service import TripService


def get_booking_service(session: Annotated[AsyncSession, Depends(get_db)]) -> BookingService:
    return BookingService(session, trips=TripService(session))


BookingServiceDep = Annotated[BookingService, Depends(get_booking_service)]
