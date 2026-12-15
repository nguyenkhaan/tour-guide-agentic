"""Public endpoints for reading, confirming, and cancelling itinerary proposals.

Proposal issuance (`ItineraryProposalService.issue`) is strictly server-internal and has no HTTP route.
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter

from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.itinerary_proposal.itinerary_proposal_dependency import (
    ItineraryProposalServiceDep,
)
from src.modules.itinerary_proposal.itinerary_proposal_dto import (
    ConfirmItineraryProposalRequest,
    ItineraryProposalResponse,
    ItineraryProposalResult,
)

router = APIRouter(
    prefix="/api/agent-sessions/{session_id}/itinerary-proposals",
    tags=["itinerary-proposals"],
)


def _errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    descriptions = {
        401: "Bearer token is missing or invalid",
        404: "Session or itinerary proposal not found for this user",
        409: "Proposal expired, stale, already applied, or dependency/trip state conflicted",
        422: "Request validation failed",
        503: "Database or authentication service is unavailable",
    }
    return {code: {"model": ErrorEnvelope, "description": descriptions[code]} for code in codes}


@router.get(
    "/{proposal_id}",
    response_model=ItineraryProposalResponse,
    responses=_errors(401, 404, 422, 503),
)
async def get_itinerary_proposal(
    session_id: UUID,
    proposal_id: UUID,
    current_user: CurrentUser,
    service: ItineraryProposalServiceDep,
) -> ItineraryProposalResponse:
    return await service.get(current_user, session_id, proposal_id)


@router.post(
    "/{proposal_id}/confirm",
    response_model=ItineraryProposalResult,
    responses=_errors(401, 404, 409, 422, 503),
)
async def confirm_itinerary_proposal(
    session_id: UUID,
    proposal_id: UUID,
    body: ConfirmItineraryProposalRequest,
    current_user: CurrentUser,
    service: ItineraryProposalServiceDep,
) -> ItineraryProposalResult:
    return await service.confirm(current_user, session_id, proposal_id, body)


@router.post(
    "/{proposal_id}/cancel",
    response_model=ItineraryProposalResponse,
    responses=_errors(401, 404, 422, 503),
)
async def cancel_itinerary_proposal(
    session_id: UUID,
    proposal_id: UUID,
    current_user: CurrentUser,
    service: ItineraryProposalServiceDep,
) -> ItineraryProposalResponse:
    return await service.cancel(current_user, session_id, proposal_id)
