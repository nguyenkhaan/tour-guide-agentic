"""Request-scoped operations service provider."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.modules.guide.destination_router import get_destination_registry
from src.modules.operations.operations_service import OperationsService
from src.services.destination_registry import DestinationRegistry


def get_operations_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    registry: Annotated[DestinationRegistry, Depends(get_destination_registry)],
) -> OperationsService:
    return OperationsService(db=db, registry=registry)
