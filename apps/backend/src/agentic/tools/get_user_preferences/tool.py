from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.runtime.context import AuthenticatedRunContext
from src.modules.memory.memory_service import MemoryService


class GetUserPreferencesTool:
    """Read authenticated user profile preferences and consented active memories."""

    def __init__(self, session: AsyncSession, *, memory: MemoryService | None = None) -> None:
        self._memory = memory or MemoryService(session)

    async def __call__(self, context: AuthenticatedRunContext) -> UserPreferenceSnapshot:
        return await self._memory.read_user_preferences(context)
