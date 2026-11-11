# Khai báo state serializable của intake LangGraph, chỉ giữ message đã che PII và kết quả kiểm tra.
from typing import NotRequired, TypedDict

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.intake.contract import IntakeResult, TripProfileExtraction


class IntakeState(TypedDict):
    redacted_message: str
    repair_attempts: int
    extraction: NotRequired[TripProfileExtraction]
    error: NotRequired[ToolError]
    result: NotRequired[IntakeResult]


## Kết quả: graph state không chứa message gốc, session, API key hoặc raw model output.
