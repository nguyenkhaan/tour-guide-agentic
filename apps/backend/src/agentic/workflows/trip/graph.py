# Biên dịch graph điều phối trip: guard destination → định tuyến theo lệnh → respond.
from langgraph.graph import END, START, StateGraph

from src.agentic.state.trip import TripWorkflowState
from src.agentic.workflows.trip.contract import (
    IntakeInput,
    TripCommand,
    TripWorkflowDeps,
    TripWorkflowResult,
)
from src.agentic.workflows.trip.nodes.guard_context import create_guard_context_node
from src.agentic.workflows.trip.nodes.intake import create_intake_node
from src.agentic.workflows.trip.nodes.plan import create_plan_node
from src.agentic.workflows.trip.nodes.resume import create_resume_node
from src.agentic.workflows.trip.nodes.traced import NodeUpdate, traced_node
from src.agentic.workflows.trip.nodes.unavailable import create_unavailable_node
from src.shared.trip_state_dto import TripState

_UNAVAILABLE_COMMANDS: tuple[TripCommand, ...] = ("narrate", "incident", "approval")


async def _respond(state: TripWorkflowState) -> NodeUpdate:
    if "status" in state:
        return {}
    return {"status": "failed" if "error" in state else "completed"}


def _after_guard(state: TripWorkflowState) -> str:
    return "respond" if "error" in state else state["command"]


class TripWorkflow:
    def __init__(self, deps: TripWorkflowDeps) -> None:
        graph = StateGraph(TripWorkflowState)
        graph.add_node(
            "guard_context", traced_node("guard_context", deps, create_guard_context_node(deps))
        )
        graph.add_node("intake", traced_node("intake", deps, create_intake_node(deps)))
        graph.add_node("resume", traced_node("resume", deps, create_resume_node()))
        graph.add_node("plan", traced_node("plan", deps, create_plan_node(deps)))
        for command in _UNAVAILABLE_COMMANDS:
            graph.add_node(command, traced_node(command, deps, create_unavailable_node(command)))
        graph.add_node("respond", _respond)
        graph.add_edge(START, "guard_context")
        graph.add_conditional_edges("guard_context", _after_guard)
        for command in ("intake", "resume", "plan", *_UNAVAILABLE_COMMANDS):
            graph.add_edge(command, "respond")
        graph.add_edge("respond", END)
        self._graph = graph.compile()

    async def run(
        self,
        command: TripCommand,
        *,
        state_version: int | None = None,
        trip_state: TripState | None = None,
        destination_id: str | None = None,
        intake_input: IntakeInput | None = None,
    ) -> TripWorkflowResult:
        final = await self._graph.ainvoke(
            {
                "command": command,
                "destination_id": destination_id,
                "state_version": state_version,
                "planner_rounds": 0,
                "review_rounds": 0,
                "trip_state": trip_state,
                "intake_input": intake_input,
            }
        )
        return TripWorkflowResult(
            command=command,
            status=final.get("status", "completed"),
            state_version=final["state_version"],
            intake=final.get("intake"),
            pending_decision=final.get("pending_decision"),
            error=final.get("error"),
            planning=final.get("planning"),
        )


def create_trip_workflow(deps: TripWorkflowDeps) -> TripWorkflow:
    """Ghép graph điều phối với context, trace và dependency request-scoped từ FastAPI."""
    return TripWorkflow(deps)


## Kết quả: một điểm vào graph cho mọi lệnh trip; route chưa có graph trả unavailable rõ ràng.
