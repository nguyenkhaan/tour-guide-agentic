# Chọn bước tiếp theo sau extraction và định tuyến kết quả intake bằng validator deterministic.
from langgraph.graph import END

from src.agentic.state.intake import IntakeState
from src.agentic.workflows.intake.contract import IntakeResult
from src.agentic.workflows.intake.nodes.extract_profile import MAX_SCHEMA_REPAIRS
from src.agentic.workflows.intake.nodes.validate_profile import build_trip_profile


def next_after_extract(state: IntakeState) -> str:
    if "result" in state:
        return END
    if "extraction" in state:
        return "route_profile"
    if state["repair_attempts"] <= MAX_SCHEMA_REPAIRS:
        return "extract_profile"
    return "route_profile"


async def route_profile(state: IntakeState) -> dict[str, IntakeResult]:
    if "extraction" not in state:
        return {"result": IntakeResult(profile=None, error=state["error"])}
    profile, questions = build_trip_profile(state["extraction"])
    return {"result": IntakeResult(profile=profile, questions=questions)}


## Kết quả: lỗi schema hết lượt sửa không bao giờ thành route plan; extraction hợp lệ đi qua validator.
