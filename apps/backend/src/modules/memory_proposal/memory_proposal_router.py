from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from src.agentic.tools.memory.tools import MemoryToolSet
from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.memory_proposal.memory_proposal_dependency import get_memory_proposal_service
from src.modules.memory_proposal.memory_proposal_dto import (
    ApplyMemoryProposalToTripRequest,
    ConfirmMemoryProposalRequest,
    CreateMemoryProposalRequest,
    MemoryItemResponse,
    MemoryProposalResponse,
    MemoryProposalResultResponse,
    TripOnlyMemoryResponse,
)
from src.modules.memory_proposal.memory_proposal_service import MemoryProposalService

router = APIRouter(prefix="/api/memory/proposals", tags=["memory-proposals"])
Service = Annotated[MemoryProposalService, Depends(get_memory_proposal_service)]
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorEnvelope} for code in (401, 404, 409, 422, 503)
}


@router.post("", response_model=MemoryProposalResultResponse, responses=ERROR_RESPONSES)
async def propose_memory(
    body: CreateMemoryProposalRequest, current_user: CurrentUser, service: Service
) -> MemoryProposalResultResponse:
    return await service.propose(
        current_user.user_id, current_user.jti, body, session_expires_at=current_user.expires_at
    )


@router.get("/{proposal_id}", response_model=MemoryProposalResponse, responses=ERROR_RESPONSES)
async def get_memory_proposal(
    proposal_id: UUID, current_user: CurrentUser, service: Service
) -> MemoryProposalResponse:
    return await service.get(current_user.user_id, current_user.jti, proposal_id)


@router.delete("/{proposal_id}", status_code=204, responses=ERROR_RESPONSES)
async def decline_memory_proposal(
    proposal_id: UUID, current_user: CurrentUser, service: Service
) -> Response:
    service.decline(current_user.user_id, current_user.jti, proposal_id)
    return Response(status_code=204)


@router.post(
    "/{proposal_id}/confirm",
    response_model=MemoryItemResponse,
    status_code=201,
    responses=ERROR_RESPONSES,
)
async def confirm_memory_proposal(
    proposal_id: UUID,
    body: ConfirmMemoryProposalRequest,
    current_user: CurrentUser,
    service: Service,
) -> MemoryItemResponse:
    bound = await MemoryToolSet.for_user_confirmation(service, current_user, proposal_id, body)
    return await bound.save_for_user(bound.confirmation_context)


@router.post(
    "/{proposal_id}/apply-to-trip", response_model=TripOnlyMemoryResponse, responses=ERROR_RESPONSES
)
async def apply_memory_to_trip(
    proposal_id: UUID,
    body: ApplyMemoryProposalToTripRequest,
    current_user: CurrentUser,
    service: Service,
) -> TripOnlyMemoryResponse:
    return await service.apply_to_trip(
        current_user.user_id,
        current_user.jti,
        proposal_id,
        body,
        session_expires_at=current_user.expires_at,
    )
