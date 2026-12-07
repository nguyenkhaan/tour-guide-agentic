# Xác minh planning skill theo allowlist và ghi version vào graph state.
from src.agentic.skills.runner import SkillRunner
from src.agentic.state.harness import HarnessState

NODE_NAME = "load_skill"


def create_load_skill_node(runner: SkillRunner):
    async def load_skill(state: HarnessState) -> dict[str, str]:
        contract = await runner.require(state["skill_name"], node=NODE_NAME)
        return {"skill_version": contract.version}

    return load_skill


## Kết quả: node trả skill_version hoặc dừng graph bằng ToolError và một guardrail trace.
