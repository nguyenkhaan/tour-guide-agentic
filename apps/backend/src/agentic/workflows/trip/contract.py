# Khai báo lệnh, dependency và kết quả của graph điều phối trip; graph không biết SQLAlchemy.
from dataclasses import dataclass
from datetime import date
from typing import Literal, Protocol

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.intake.contract import IntakeResult
from src.agentic.workflows.intake.graph import IntakeAgent
from src.agentic.workflows.planning.contract import PlanningResult
from src.agentic.workflows.planning.graph import PlannerAgent
from src.shared.trip_profile_dto import TripProfile, TripProfileInput
from src.shared.trip_state_dto import CheckpointReason, PendingDecision, TripState

TripCommand = Literal["intake", "plan", "narrate", "incident", "approval", "resume"]
TripRunStatus = Literal["completed", "awaiting_user", "failed"]


class CheckpointStore(Protocol):
    async def save(
        self,
        trip_state: TripState,
        *,
        expected_version: int,
        node: str,
        reason: CheckpointReason,
    ) -> int:
        """Persist ``trip_state`` with compare-and-swap; return the new version.

        Raises ``ToolError("conflict")`` on a stale version and
        ``ToolError("not_found")`` when the trip is not owned/active.
        """
        ...


@dataclass(frozen=True, slots=True)
class IntakeInput:
    user_message: str
    selected_destination_id: str | None = None
    requested_destination: str | None = None
    preferred_language: str | None = None
    previous_profile: TripProfile | None = None
    selected_start_date: date | None = None
    selected_end_date: date | None = None
    structured_input: TripProfileInput | None = None


@dataclass(frozen=True, slots=True)
class TripWorkflowDeps:
    context: AuthenticatedRunContext
    trace: TraceRecorder
    intake_agent: IntakeAgent | None = None
    checkpoint: CheckpointStore | None = None
    planner_agent: PlannerAgent | None = None
    user_preferences: UserPreferenceSnapshot | None = None


@dataclass(frozen=True, slots=True)
class TripWorkflowResult:
    command: TripCommand
    status: TripRunStatus
    state_version: int | None
    intake: IntakeResult | None = None
    pending_decision: PendingDecision | None = None
    error: ToolError | None = None
    planning: PlanningResult | None = None


## Kết quả: workflow service và node dùng chung một contract; owner/destination nằm trong context đã xác thực.
