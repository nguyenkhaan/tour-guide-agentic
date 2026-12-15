from datetime import datetime
from zoneinfo import ZoneInfo

from src.agentic.tools.get_current_datetime.contract import CurrentDateTimeOutput

CHAT_TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")


class GetCurrentDateTimeTool:
    async def __call__(self) -> CurrentDateTimeOutput:
        return CurrentDateTimeOutput(
            current_datetime=datetime.now(CHAT_TIMEZONE),
            timezone=str(CHAT_TIMEZONE),
        )
