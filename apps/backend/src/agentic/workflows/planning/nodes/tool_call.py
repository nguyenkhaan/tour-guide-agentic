# Gọi tool đã cấp quyền qua AgentToolRegistry.invoke để trace có nguồn, thời điểm và cache.
from typing import Any
from uuid import UUID

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.registry import AgentToolRegistry


async def invoke_tool(
    runtime: AgentRuntime,
    tools: AgentToolRegistry,
    name: str,
    arguments: dict[str, Any],
    *,
    node: str,
    parent_event_id: UUID | None = None,
) -> Any:
    return await tools.invoke(
        name,
        arguments,
        context=runtime.context,
        trace=runtime.trace,
        node=node,
        parent_event_id=parent_event_id,
    )


## Kết quả: tool bị chặn ghi guardrail, lỗi/thành công ghi tool_call kèm source/cache; không ghi argument.
