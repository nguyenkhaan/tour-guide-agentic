from pydantic import ValidationError
from src.agentic.tools.shared.contract import ToolError

def map_model_error(error: Exception) -> ToolError:
    if isinstance(error, ToolError):
        return error

    if isinstance(error, TimeoutError):
        return ToolError(
            "timeout",
            "model",
            retryable=True,
        )

    if isinstance(error, ValidationError):
        return ToolError(
            "invalid_data",
            "model",
            retryable=False,
        )

    error_name = type(error).__name__.lower()

    if "timeout" in error_name:
        return ToolError(
            "timeout",
            "model",
            retryable=True,
        )

    if any(
        marker in error_name
        for marker in (
            "ratelimit",
            "rate_limit",
            "connection",
            "serviceunavailable",
        )
    ):
        return ToolError(
            "unavailable",
            "model",
            retryable=True,
        )

    if any(
        marker in error_name
        for marker in (
            "outputparser",
            "validation",
            "schema",
        )
    ):
        return ToolError(
            "invalid_data",
            "model",
            retryable=False,
        )

    return ToolError(
        "unavailable",
        "model",
        retryable=False,
    )
