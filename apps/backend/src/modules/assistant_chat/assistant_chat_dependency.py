from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.modules.assistant_chat.approval_stage_store import (
    ASSISTANT_APPROVALS,
    ASSISTANT_TRIP_SELECTIONS,
)
from src.modules.assistant_chat.assistant_chat_service import AssistantChatService
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import MemoryProposalService


def get_assistant_chat_service(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AssistantChatService:
    return AssistantChatService(
        db,
        approval_stage_store=ASSISTANT_APPROVALS,
        trip_selection_store=ASSISTANT_TRIP_SELECTIONS,
        memory_proposals=MemoryProposalService(MemoryService(db)),
    )
