"""Structured scope decision contract for Cẩm nang / Place Q&A (D-29)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.modules.narration.narration_dto import Language

# Place Q&A is strictly a place knowledge tool — never add greeting or thanks routes here.
PlaceQaRoute = Literal["knowledge", "clarification", "out_of_scope"]
PlaceQaOutOfScopeReason = Literal["general_out_of_scope", "trip_or_booking"]

# Fixed scope notice mandated by Task 5 / D-29 Acceptance Criteria.
PLACE_QA_OUT_OF_SCOPE_NOTICE = (
    "Tôi chỉ hỗ trợ hỏi đáp về địa điểm. Vui lòng đặt câu hỏi liên quan đến địa điểm."
)
PLACE_QA_TRIP_GUIDANCE_VI = (
    "Cẩm nang chỉ hỗ trợ hỏi đáp về địa điểm. Để xem, chỉnh sửa lịch trình hoặc đặt chỗ, "
    "vui lòng mở Trợ lý chuyến đi."
)
PLACE_QA_TRIP_GUIDANCE_EN = (
    "Place Guide only answers questions about places. Please open Trip Assistant "
    "for itineraries, schedules, or bookings."
)
PLACE_QA_CLARIFICATION_DEFAULT_VI = (
    "Bạn muốn hỏi thông tin gì và về địa điểm nào? Vui lòng nêu rõ hơn."
)
PLACE_QA_CLARIFICATION_DEFAULT_EN = (
    "Which place and what information are you asking about? Please clarify."
)


class PlaceQaDecision(BaseModel):
    """Structured output of the Place Q&A scope gate (runs before resolver and RAG)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    route: PlaceQaRoute
    out_of_scope_reason: PlaceQaOutOfScopeReason | None = None
    extracted_question: str | None = Field(default=None, max_length=500)
    clarification_message: str | None = Field(default=None, max_length=500)

    @field_validator("extracted_question", "clarification_message")
    @classmethod
    def _strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


def place_qa_notice_for(decision: PlaceQaDecision, *, language: Language = "vi") -> str:
    """Return the exact deterministic scope notice for an out_of_scope decision."""
    if decision.out_of_scope_reason == "trip_or_booking":
        return PLACE_QA_TRIP_GUIDANCE_EN if language == "en" else PLACE_QA_TRIP_GUIDANCE_VI
    return PLACE_QA_OUT_OF_SCOPE_NOTICE
