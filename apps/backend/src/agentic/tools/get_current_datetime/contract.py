from pydantic import AwareDatetime

from src.agentic.tools.shared.contract import ToolPayload


class GetCurrentDateTimeArguments(ToolPayload):
    """No user-provided values are needed to read the application clock."""


class CurrentDateTimeOutput(ToolPayload):
    current_datetime: AwareDatetime
    timezone: str
