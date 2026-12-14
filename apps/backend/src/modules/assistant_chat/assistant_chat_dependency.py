"""FastAPI dependency providers for the general travel assistant module."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.modules.assistant_chat.assistant_chat_service import AssistantChatService


def get_assistant_chat_service(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AssistantChatService:
    return AssistantChatService(db)
