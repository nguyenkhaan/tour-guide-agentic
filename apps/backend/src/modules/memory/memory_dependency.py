from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.modules.memory.memory_service import MemoryService


def get_memory_service(db: Annotated[AsyncSession, Depends(get_db)]) -> MemoryService:
    return MemoryService(db)
