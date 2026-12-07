# Khai báo state của graph điều phối trip; không chứa session, API key hoặc message gốc.
from typing import NotRequired, TypedDict

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.intake.contract import IntakeResult
from src.agentic.workflows.planning.contract import PlanningResult
from src.agentic.workflows.trip.contract import (
    IntakeInput,
    TripCommand,
    TripRunStatus,
)
from src.shared.trip_state_dto import PendingDecision, TripState


class TripWorkflowState(TypedDict):
    command: TripCommand
    destination_id: str | None
    state_version: int | None
    planner_rounds: int
    review_rounds: int
    trip_state: NotRequired[TripState | None]
    intake_input: NotRequired[IntakeInput | None]
    status: NotRequired[TripRunStatus]
    intake: NotRequired[IntakeResult]
    pending_decision: NotRequired[PendingDecision | None]
    error: NotRequired[ToolError]
    planning: NotRequired[PlanningResult]


## Kết quả: state graph dùng lại TripState/IntakeResult có sẵn, không tạo schema song song.
