"""Request-scoped conversation service provider."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.middlewares.auth_middleware import CurrentUser
from src.modules.conversation.conversation_service import ConversationService


def get_conversation_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: CurrentUser,
) -> ConversationService:
    return ConversationService(db, user=current_user)
