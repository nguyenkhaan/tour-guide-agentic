# Bọc IntakeAgent UC-01 có sẵn; lỗi model được trả trong IntakeResult, không ném ra ngoài graph.
from src.agentic.state.trip import TripWorkflowState
from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.trip.contract import TripWorkflowDeps
from src.agentic.workflows.trip.nodes.traced import NodeUpdate, TripNode


def create_intake_node(deps: TripWorkflowDeps) -> TripNode:
    async def intake(state: TripWorkflowState) -> NodeUpdate:
        agent = deps.intake_agent
        intake_input = state.get("intake_input")
        if agent is None or intake_input is None:
            return {"status": "failed", "error": ToolError("unavailable", "intake")}
        result = await agent.collect(
            intake_input.user_message,
            selected_destination_id=intake_input.selected_destination_id,
            requested_destination=intake_input.requested_destination,
            preferred_language=intake_input.preferred_language,
            previous_profile=intake_input.previous_profile,
            selected_start_date=intake_input.selected_start_date,
            selected_end_date=intake_input.selected_end_date,
            structured_input=intake_input.structured_input,
        )
        if result.error is not None:
            return {"status": "failed", "intake": result, "error": result.error}
        return {"status": "completed", "intake": result}

    return intake
