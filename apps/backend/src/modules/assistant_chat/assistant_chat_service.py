"""Server-controlled session service for general travel assistant chat (D-29)."""

from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.modules.conversation.agent_session_dto import AgentSessionResponse
from src.modules.conversation.conversation_service import (
    ConversationService,
    redact_sensitive_text,
)


class AssistantChatService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_session(
        self,
        user: AuthenticatedUser,
        title: str | None = None,
    ) -> AgentSessionResponse:
        if title is not None:
            stripped = title.strip()
            if not stripped:
                raise HTTPException(status_code=422, detail="title must not be blank")
            if len(stripped) > 255:
                raise HTTPException(status_code=422, detail="title exceeds 255 characters")
            safe_title: str | None = redact_sensitive_text(title)
        else:
            safe_title = None

        now = datetime.now(UTC)
        row = AgentSessionModel(
            agent_session_id=uuid4(),
            user_id=user.user_id,
            destination_id=None,
            trip_id=None,
            kind="assistant_chat",
            title=safe_title,
            summary=None,
            status="active",
            created_at=now,
            updated_at=now,
            archived_at=None,
        )
        self.db.add(row)
        try:
            await self.db.flush()
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return ConversationService._to_session_response(row)
