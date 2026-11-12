# Route chưa có graph (UC-02 planner, UC-03 narration, incident, approval) trả unavailable rõ ràng.
from src.agentic.state.trip import TripWorkflowState
from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.trip.nodes.traced import NodeUpdate, TripNode


def create_unavailable_node(name: str) -> TripNode:
    async def unavailable(state: TripWorkflowState) -> NodeUpdate:
        del state
        return {"status": "failed", "error": ToolError("unavailable", name)}

    return unavailable
