# Gọi hai context-bound tools trong phạm vi skill, giữ POI facts và biến lỗi weather hợp lệ thành unavailable.
from datetime import date
from typing import Any
from uuid import UUID

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.runner import SkillRunner
from src.agentic.state.harness import HarnessState
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.contract import SearchPoiOutput
from src.agentic.tools.shared.contract import ToolError

NODE_NAME = "prepare_facts"
WEATHER_UNAVAILABLE_CODES = frozenset({"timeout", "unavailable", "invalid_data"})


async def _invoke_tool(
    runtime: AgentRuntime,
    tools: AgentToolRegistry,
    name: str,
    arguments: dict[str, Any],
    parent_event_id: UUID,
) -> Any:
    return await tools.invoke(
        name,
        arguments,
        context=runtime.context,
        trace=runtime.trace,
        node=NODE_NAME,
        parent_event_id=parent_event_id,
    )


def create_prepare_facts_node(
    runtime: AgentRuntime,
    tools: AgentToolRegistry,
    skills: SkillRunner,
):
    async def prepare_facts(state: HarnessState) -> dict[str, object]:
        contract = await skills.require(state["skill_name"], node=NODE_NAME)

        async def operation(skill_event_id: UUID) -> tuple[tuple[str, ...], str]:
            poi = SearchPoiOutput.model_validate(
                await _invoke_tool(runtime, tools, "search_poi", {}, skill_event_id)
            )
            weather_status = "available"
            try:
                await _invoke_tool(
                    runtime,
                    tools,
                    "get_weather_forecast",
                    {"date": date.fromisoformat(state["forecast_date"])},
                    skill_event_id,
                )
            except ToolError as error:
                if error.code not in WEATHER_UNAVAILABLE_CODES:
                    raise
                weather_status = "unavailable"
            return tuple(item.poi_id for item in poi.items), weather_status

        poi_ids, weather_status = await skills.run(contract, operation, node=NODE_NAME)
        return {"poi_ids": poi_ids, "weather_status": weather_status}

    return prepare_facts


## Kết quả: node trả public poi_ids và weather_status; tool event là con của skill_call, tool bị chặn ghi guardrail.
