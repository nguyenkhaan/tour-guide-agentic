# Gọi tool đã cấp quyền theo context và ghi trace tool_call/guardrail chỉ với metadata an toàn.
from time import perf_counter
from typing import Any
from uuid import UUID

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.shared.contract import ToolError


async def invoke_tool(
    runtime: AgentRuntime,
    tools: AgentToolRegistry,
    name: str,
    arguments: dict[str, Any],
    *,
    node: str,
    parent_event_id: UUID | None = None,
) -> Any:
    started = perf_counter()
    try:
        tool = tools.require(name, runtime.context)
    except ToolError as error:
        await runtime.trace.record(
            node=node,
            event_type="guardrail",
            started=started,
            status="error",
            parent_event_id=parent_event_id,
            metadata={"code": error.code, "decision": "denied", "rule": "tool_allowlist"},
        )
        raise
    try:
        result = await tool.ainvoke(arguments)
    except ToolError as error:
        await runtime.trace.record(
            node=node,
            event_type="tool_call",
            started=started,
            status="error",
            parent_event_id=parent_event_id,
            metadata={"tool_name": name, "code": error.code, "retryable": error.retryable},
        )
        raise
    await runtime.trace.record(
        node=node,
        event_type="tool_call",
        started=started,
        status="success",
        parent_event_id=parent_event_id,
        metadata={"tool_name": name},
    )
    return result


## Kết quả: tool bị chặn ghi guardrail, lỗi tool ghi tool_call error; không ghi argument hay output.
