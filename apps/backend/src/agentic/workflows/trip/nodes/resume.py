# Resume chỉ đọc checkpoint đã lưu: trả đúng pending_decision, không gọi model hay ghi state.
from src.agentic.state.trip import TripWorkflowState
from src.agentic.workflows.trip.nodes.traced import NodeUpdate, TripNode


def create_resume_node() -> TripNode:
    async def resume(state: TripWorkflowState) -> NodeUpdate:
        trip_state = state.get("trip_state")
        pending = trip_state.pending_decision if trip_state is not None else None
        if pending is None:
            return {"status": "completed", "pending_decision": None}
        return {"status": "awaiting_user", "pending_decision": pending}

    return resume
