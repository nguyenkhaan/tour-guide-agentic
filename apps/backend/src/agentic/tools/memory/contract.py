"""Model-visible schemas contain no identities, approval fields or private memory."""

from typing import Literal

from pydantic import Field

from src.agentic.tools.shared.contract import ToolPayload
from src.shared.trip_profile_dto import TripPace


class MemoryReadArguments(ToolPayload):
    """The backend injects owner and destination from its authenticated context."""


class MemoryWriteArguments(ToolPayload):
    """The backend binds an explicit HTTP confirmation; the model supplies nothing."""


class MemoryReadOutput(ToolPayload):
    source: Literal["memory"] = "memory"
    pace_default: TripPace | None = None
    default_budget_vnd: int | None = Field(default=None, ge=0)
    locale: Literal["vi", "en"] | None = None
    active_memory_count: int = Field(ge=0)
    has_private_constraints: bool
    requires_preference_confirmation: bool


class MemoryWriteOutput(ToolPayload):
    source: Literal["memory"] = "memory"
    status: Literal["saved"] = "saved"
