# Bọc PlannerAgent UC-02; chỉ chạy khi profile đã route=plan, lỗi planner trả trong state.
from src.agentic.state.trip import TripWorkflowState
from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.planning.graph import PlannerAgent
from src.agentic.workflows.trip.contract import TripWorkflowDeps
from src.agentic.workflows.trip.nodes.traced import NodeUpdate, TripNode


def create_plan_node(deps: TripWorkflowDeps) -> TripNode:
    async def plan(state: TripWorkflowState) -> NodeUpdate:
        planner = deps.planner_agent
        if planner is None:
            return {"status": "failed", "error": ToolError("unavailable", "plan")}
        trip_state = state.get("trip_state")
        profile = trip_state.profile if trip_state is not None else None
        if profile is None or profile.route != "plan":
            return {"status": "failed", "error": ToolError("conflict", "plan")}
        trip_id = deps.context.trip_id
        if trip_id is None:
            return {"status": "failed", "error": ToolError("invalid_data", "plan")}
        try:
            if isinstance(planner, PlannerAgent) and deps.user_preferences is not None:
                result = await planner.plan(
                    profile,
                    trip_id=trip_id,
                    user_preferences=deps.user_preferences,
                )
            else:
                result = await planner.plan(profile, trip_id=trip_id)
        except ToolError as error:
            return {"status": "failed", "error": error}
        return {"status": "completed", "planning": result}

    return plan


## Kết quả: node không ghi database; service lưu itinerary sau khi graph trả PlanningResult.
