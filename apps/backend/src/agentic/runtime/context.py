# Giữ danh tính đã xác thực và khóa cô lập của một agent run.
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from src.agentic.trace.features import TraceFeature

Actor = Literal[
    "planner",
    "local_reviewer",
    "budget_reviewer",
    "safety_reviewer",
    "trip_companion",
    "assistant_chat",
    "chatbot",
]
UserId = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=128),
]
DestinationId = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=64,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    ),
]


class AuthenticatedRunContext(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    user_id: UserId
    agent_session_id: UUID | None = None
    trip_id: UUID | None
    run_id: UUID = Field(default_factory=uuid4)
    feature: TraceFeature = "unknown"
    destination_id: DestinationId | None = None
    actor: Actor = "planner"
