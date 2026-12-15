"""FastAPI dependency wiring for ItineraryProposalService."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.modules.itinerary_proposal.itinerary_proposal_service import ItineraryProposalService
from src.modules.memory_proposal.memory_proposal_dependency import get_memory_proposal_service
from src.modules.memory_proposal.memory_proposal_service import MemoryProposalService
from src.modules.trip.trip_dependency import get_trip_service
from src.modules.trip.trip_service import TripService


def get_itinerary_proposal_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    trip_service: Annotated[TripService, Depends(get_trip_service)],
    memory_proposals: Annotated[MemoryProposalService, Depends(get_memory_proposal_service)],
) -> ItineraryProposalService:
    return ItineraryProposalService(
        db,
        trip_service=trip_service,
        memory_proposals=memory_proposals,
    )


ItineraryProposalServiceDep = Annotated[
    ItineraryProposalService, Depends(get_itinerary_proposal_service)
]
