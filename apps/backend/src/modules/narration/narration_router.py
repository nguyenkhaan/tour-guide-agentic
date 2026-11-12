from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.error_models import ErrorEnvelope
from src.modules.auth.auth_service import get_authenticated_subject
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
    subject: Annotated[str, Depends(get_authenticated_subject)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> NarrationResponse:
    return await NarrationService(db).narrate(body, subject)
