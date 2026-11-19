# Ghi checkpoint qua CheckpointStore (compare-and-swap version) và trace sự kiện checkpoint.
from datetime import UTC, datetime
from time import perf_counter

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.trip.contract import TripWorkflowDeps
from src.shared.trip_state_dto import CheckpointReason, CheckpointRecord, TripState


async def save_checkpoint(
    deps: TripWorkflowDeps,
    trip_state: TripState,
    *,
    expected_version: int,
    node: str,
    reason: CheckpointReason,
) -> int:
    """Persist ``trip_state`` before/after a pausing or side-effecting node."""
    store = deps.checkpoint
    if store is None:
        raise ToolError("unavailable", "checkpoint")
    started = perf_counter()
    saved_at = datetime.now(UTC)
    target_version = expected_version + 1  # CAS succeeds only as exactly the next version.
    stamped = trip_state.model_copy(
        update={
            "checkpoint_at": saved_at,
            "last_checkpoint": CheckpointRecord(
                checkpoint_id=f"{deps.context.trip_id}:{target_version}",
                node=node,
                state_version=target_version,
                saved_at=saved_at,
            ),
        }
    )
    try:
        new_version = await store.save(
            stamped, expected_version=expected_version, node=node, reason=reason
        )
    except ToolError as error:
        await deps.trace.record(
            node=node,
            event_type="checkpoint",
            started=started,
            status="error",
            metadata={"operation": node, "code": error.code, "retryable": error.retryable},
        )
        raise
    await deps.trace.record(
        node=node,
        event_type="checkpoint",
        started=started,
        status="success",
        metadata={
            "operation": node,
            "state_version": new_version,
            "checkpoint_ref": f"{deps.context.trip_id}:{new_version}",
        },
    )
    return new_version


async def save_checkpoint_update(
    deps: TripWorkflowDeps,
    trip_state: TripState,
    *,
    expected_version: int,
    node: str,
    reason: CheckpointReason,
) -> dict[str, int]:
    """Checkpoint and return the graph update, so TripWorkflowResult.state_version stays current.

    Nodes that checkpoint should return (or merge) this update instead of calling
    ``save_checkpoint`` directly; otherwise the run reports the pre-checkpoint version.
    """
    new_version = await save_checkpoint(
        deps, trip_state, expected_version=expected_version, node=node, reason=reason
    )
    return {"state_version": new_version}
