from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response

from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import CurrentUser
from src.modules.memory.memory_dependency import get_memory_service
from src.modules.memory.memory_dto import (
    CreateMemoryRequest,
    MemoryItemResponse,
    MemoryPageResponse,
    UpdateMemoryRequest,
)
from src.modules.memory.memory_service import MemoryService
from src.shared.memory_dto import ListMemoriesQuery

router = APIRouter(prefix="/api/memory", tags=["memory"])
Service = Annotated[MemoryService, Depends(get_memory_service)]
WriteKey = Annotated[
    str,
    Header(alias="Idempotency-Key", min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$"),
]
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorEnvelope} for code in (401, 404, 409, 422, 503)
}


@router.get("", response_model=MemoryPageResponse, responses=ERROR_RESPONSES)
async def list_memories(
    current_user: CurrentUser,
    service: Service,
    filters: Annotated[ListMemoriesQuery, Query()],
) -> MemoryPageResponse:
    return await service.list_memories(current_user.user_id, **filters.model_dump())


@router.get("/{memory_id}", response_model=MemoryItemResponse, responses=ERROR_RESPONSES)
async def get_memory(
    memory_id: UUID, current_user: CurrentUser, service: Service
) -> MemoryItemResponse:
    return await service.get(current_user.user_id, memory_id)


@router.post("", response_model=MemoryItemResponse, status_code=201, responses=ERROR_RESPONSES)
async def create_memory(
    body: CreateMemoryRequest,
    current_user: CurrentUser,
    service: Service,
    idempotency_key: WriteKey,
) -> MemoryItemResponse:
    return await service.create(current_user.user_id, body, idempotency_key)


@router.put("/{memory_id}", response_model=MemoryItemResponse, responses=ERROR_RESPONSES)
async def update_memory(
    memory_id: UUID,
    body: UpdateMemoryRequest,
    current_user: CurrentUser,
    service: Service,
    idempotency_key: WriteKey,
) -> MemoryItemResponse:
    return await service.update(current_user.user_id, memory_id, body, idempotency_key)


@router.delete("/{memory_id}", status_code=204, responses=ERROR_RESPONSES)
async def delete_memory(memory_id: UUID, current_user: CurrentUser, service: Service) -> Response:
    await service.delete(current_user.user_id, memory_id)
    return Response(status_code=204)
