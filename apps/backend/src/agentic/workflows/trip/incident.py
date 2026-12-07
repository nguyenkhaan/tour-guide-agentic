from collections.abc import Awaitable, Callable
from typing import Any, NamedTuple, TypedDict

from langgraph.graph import END, START, StateGraph

from src.agentic.workflows.trip.contract import TripWorkflowDeps
from src.agentic.workflows.trip.nodes.checkpoint import save_checkpoint
from src.shared.trip_state_dto import PendingDecision, TripState


class IncidentProposal(NamedTuple):
    pending: PendingDecision
    # D-13 summary sent to the planner in place of the old plan; None when not compacted.
    compaction_summary: dict[str, Any] | None = None


class IncidentState(TypedDict):
    trip_state: TripState
    version: int


async def run_incident_workflow(
    deps: TripWorkflowDeps,
    trip_state: TripState,
    version: int,
    generate: Callable[[int], Awaitable[IncidentProposal]],
) -> IncidentState:
    async def checkpoint(state: IncidentState) -> dict[str, int]:
        new_version = await save_checkpoint(
            deps,
            state["trip_state"],
            expected_version=state["version"],
            node="incident_before_replan",
            reason="before_side_effect",
        )
        return {"version": new_version}

    async def propose(state: IncidentState) -> IncidentState:
        proposal = await generate(state["version"] + 1)
        changes: dict[str, Any] = {"pending_decision": proposal.pending}
        if proposal.compaction_summary is not None:
            changes["compaction_summary"] = proposal.compaction_summary
        updated = state["trip_state"].model_copy(update=changes)
        new_version = await save_checkpoint(
            deps,
            updated,
            expected_version=state["version"],
            node="incident_awaiting_user",
            reason="awaiting_user",
        )
        return {"trip_state": updated, "version": new_version}

    graph = StateGraph(IncidentState)
    graph.add_node("checkpoint", checkpoint)
    graph.add_node("propose", propose)
    graph.add_edge(START, "checkpoint")
    graph.add_edge("checkpoint", "propose")
    graph.add_edge("propose", END)
    result = await graph.compile().ainvoke({"trip_state": trip_state, "version": version})
    return {"trip_state": result["trip_state"], "version": result["version"]}
