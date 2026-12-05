from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.narration.chat_plan_job_manager import CHAT_PLAN_JOBS
from src.modules.narration.narration_dto import (
    ChatPlanJobDTO,
    ChatPlanJobListResponse,
    NarrationRequest,
    NarrationResponse,
    NarrationRunResponse,
)
from src.modules.narration.narration_service import NarrationService
from src.shared.destination_dto import DestinationId

router = APIRouter(prefix="/api/narration", tags=["narration"])


@router.post(
    "",
    response_model=NarrationResponse,
    responses={code: {"model": ErrorEnvelope} for code in (401, 404, 409, 422, 503)},
)
async def narrate(
    body: NarrationRequest,
    current_user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> NarrationResponse:
    return await NarrationService(db, user=current_user).narrate(body, current_user.user_id)


@router.post(
    "/runs",
    response_model=NarrationRunResponse,
    status_code=202,
    responses={code: {"model": ErrorEnvelope} for code in (401, 404, 409, 422, 503)},
)
async def start_narration_run(
    body: NarrationRequest, current_user: CurrentUser, db: Annotated[AsyncSession, Depends(get_db)]
) -> NarrationRunResponse:
    return await NarrationService(db, user=current_user).start_run(body, current_user.user_id)


@router.get(
    "/runs/{run_id}",
    response_model=NarrationRunResponse,
    responses={code: {"model": ErrorEnvelope} for code in (401, 404, 409, 422)},
)
async def get_narration_run(
    run_id: UUID,
    destination_id: DestinationId,
    current_user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> NarrationRunResponse:
    return await NarrationService(db, user=current_user).get_run(
        run_id, current_user.user_id, destination_id
    )


@router.get(
    "/sessions/{agent_session_id}/plan-jobs",
    responses={code: {"model": ErrorEnvelope} for code in (401, 404, 422)},
)
async def list_session_plan_jobs(
    agent_session_id: UUID, current_user: CurrentUser, db: Annotated[AsyncSession, Depends(get_db)]
) -> ChatPlanJobListResponse:
    return await NarrationService(db).list_session_plan_jobs(agent_session_id, current_user.user_id)


@router.get(
    "/plan-jobs/{job_id}", responses={code: {"model": ErrorEnvelope} for code in (401, 404, 422)}
)
async def get_chat_plan_job(job_id: UUID, current_user: CurrentUser) -> ChatPlanJobDTO:
    return CHAT_PLAN_JOBS.get(current_user.user_id, job_id)


@router.post(
    "/plan-jobs/{job_id}/cancel",
    responses={code: {"model": ErrorEnvelope} for code in (401, 404, 422)},
)
async def cancel_chat_plan_job(job_id: UUID, current_user: CurrentUser) -> ChatPlanJobDTO:
    return await CHAT_PLAN_JOBS.cancel(current_user.user_id, job_id)
