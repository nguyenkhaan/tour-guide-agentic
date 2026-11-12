# Bọc node để ghi progress event workflow_step với status và mã lỗi đã chuẩn hóa.
from collections.abc import Awaitable, Callable
from time import perf_counter
from typing import Any

from src.agentic.state.trip import TripWorkflowState
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.events import TraceStatus
from src.agentic.workflows.trip.contract import TripWorkflowDeps

NodeUpdate = dict[str, Any]
TripNode = Callable[[TripWorkflowState], Awaitable[NodeUpdate]]


def traced_node(name: str, deps: TripWorkflowDeps, node: TripNode) -> Any:
    # Any: LangGraph's add_node overloads reject a precise Callable alias (same as harness).
    async def run(state: TripWorkflowState) -> NodeUpdate:
        started = perf_counter()
        update = await node(state)
        error = update.get("error")
        status: TraceStatus = "success"
        metadata: dict[str, object] = {"operation": name}
        if isinstance(error, ToolError):
            status = "unavailable" if error.code == "unavailable" else "error"
            metadata |= {"code": error.code, "retryable": error.retryable}
        await deps.trace.record(
            node=name,
            event_type="workflow_step",
            started=started,
            status=status,
            metadata=metadata,
        )
        return update

    return run
