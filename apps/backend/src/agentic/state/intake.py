# Khai báo state serializable của intake LangGraph, chỉ giữ message đã che PII và kết quả kiểm tra.
from datetime import date
from typing import NotRequired, TypedDict

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.intake.contract import IntakeResult, TripProfileExtraction
from src.shared.trip_profile_dto import TripProfile, TripProfileInput


class IntakeState(TypedDict):
    redacted_message: str
    repair_attempts: int
    selected_destination_id: NotRequired[str | None]
    selected_start_date: NotRequired[date | None]
    selected_end_date: NotRequired[date | None]
    requested_destination: NotRequired[str | None]
    preferred_language: NotRequired[str | None]
    previous_profile: NotRequired[TripProfile | None]
    structured_input: NotRequired[TripProfileInput | None]
    extraction: NotRequired[TripProfileExtraction | None]
    error: NotRequired[ToolError | None]
    result: NotRequired[IntakeResult | None]
    clarify_rounds: NotRequired[int]
    resumed: NotRequired[bool]


## Kết quả: graph state không chứa message gốc, session, API key hoặc raw model output.
