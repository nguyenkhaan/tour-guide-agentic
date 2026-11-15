from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.tools.shared.contract import ToolPayload


class GetUserPreferencesArguments(ToolPayload):
    """Zero-argument schema so user_id and destination_id can never be supplied by a model."""


UserPreferencesOutput = UserPreferenceSnapshot
