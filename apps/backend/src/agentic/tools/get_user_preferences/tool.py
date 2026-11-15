from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.memory.reader import MemoryReader
from src.agentic.runtime.context import AuthenticatedRunContext


class GetUserPreferencesTool:
    """Read authenticated user profile preferences and consented active memories."""

    def __init__(self, session: AsyncSession) -> None:
        self._reader = MemoryReader(session)

    async def __call__(self, context: AuthenticatedRunContext) -> UserPreferenceSnapshot:
        return await self._reader.read_user_preferences(context)
