# Chặn run khi destination_id của context đã xác thực khác destination của trip.
from src.agentic.state.trip import TripWorkflowState
from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.trip.contract import TripWorkflowDeps
from src.agentic.workflows.trip.nodes.traced import NodeUpdate, TripNode


def create_guard_context_node(deps: TripWorkflowDeps) -> TripNode:
    async def guard_context(state: TripWorkflowState) -> NodeUpdate:
        context_destination = deps.context.destination_id
        trip_destination = state["destination_id"]
        if (
            context_destination is not None
            and trip_destination is not None
            and context_destination != trip_destination
        ):
            return {"status": "failed", "error": ToolError("conflict", "destination_guard")}
        return {}

    return guard_context
