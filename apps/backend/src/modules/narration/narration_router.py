from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.narration.narration_dto import NarrationRequest, NarrationResponse
from src.modules.narration.narration_service import NarrationService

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
    return await NarrationService(db).narrate(body, current_user.user_id)
