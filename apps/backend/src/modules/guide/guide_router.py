from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query

from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.guide.guide_dependency import get_guide_service
from src.modules.guide.guide_dto import (
    GuideEntryDetail,
    GuideKind,
    GuideLanguage,
    GuideListResponse,
)
from src.modules.guide.guide_service import GuideService

router = APIRouter(prefix="/api/destinations", tags=["guide"])

_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorEnvelope} for code in (401, 404, 422, 503)
}


@router.get(
    "/{destination_id}/guide",
    response_model=GuideListResponse,
    responses=_ERROR_RESPONSES,
)
async def list_guide_entries(
    destination_id: str,
    current_user: CurrentUser,
    service: Annotated[GuideService, Depends(get_guide_service)],
    language: GuideLanguage = Query("vi"),
    query: Annotated[str | None, Query(max_length=120)] = None,
    category: Annotated[str | None, Query(max_length=64)] = None,
    kind: GuideKind | None = Query(None),
    limit: Annotated[int, Query(ge=1, le=50)] = 30,
    cursor: Annotated[str | None, Query(max_length=64)] = None,
) -> GuideListResponse:
    del current_user
    return await service.list_entries(
        destination_id,
        language=language,
        query=query,
        category=category,
        kind=kind,
        limit=limit,
        cursor=cursor,
    )


@router.get(
    "/{destination_id}/guide/{doc_id}",
    response_model=GuideEntryDetail,
    responses=_ERROR_RESPONSES,
)
async def get_guide_entry(
    destination_id: str,
    doc_id: Annotated[str, Path(min_length=1, max_length=255)],
    current_user: CurrentUser,
    service: Annotated[GuideService, Depends(get_guide_service)],
    language: GuideLanguage = Query("vi"),
) -> GuideEntryDetail:
    del current_user
    return await service.get_entry(destination_id, doc_id, language=language)
