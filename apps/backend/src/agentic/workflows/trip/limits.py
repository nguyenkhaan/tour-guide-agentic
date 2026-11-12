# Giới hạn vòng dùng chung cho graph điều phối; planner/reviewer tương lai phải gọi guard này.
from typing import Literal

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.intake.nodes.extract_profile import MAX_SCHEMA_REPAIRS

MAX_PLANNER_ROUNDS = 4
MAX_REVIEW_ROUNDS = 2

_ROUND_LIMITS: dict[str, int] = {
    "planner": MAX_PLANNER_ROUNDS,
    "review": MAX_REVIEW_ROUNDS,
}

__all__ = [
    "MAX_PLANNER_ROUNDS",
    "MAX_REVIEW_ROUNDS",
    "MAX_SCHEMA_REPAIRS",
    "ensure_round_available",
]


def ensure_round_available(kind: Literal["planner", "review"], completed_rounds: int) -> None:
    """Raise before starting a round that would exceed the approved limit."""
    if completed_rounds >= _ROUND_LIMITS[kind]:
        raise ToolError("invalid_data", f"{kind}_round_limit")
