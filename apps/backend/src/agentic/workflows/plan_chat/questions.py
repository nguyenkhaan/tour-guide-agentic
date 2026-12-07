"""Fixed field order and template questions for single-draft chat planning."""

from collections.abc import Sequence

from src.agentic.workflows.plan_chat.contract import PlanDraft, PlanField
from src.modules.narration.narration_dto import Language
from src.shared.trip_profile_dto import (
    MAX_TRAVELERS,
    MAX_TRIP_DAYS,
    ClarificationQuestion,
    TripProfile,
)

FIELD_ORDER: tuple[PlanField, ...] = (
    "destination",
    "dates",
    "travelers",
    "child_height_cm",
    "budget",
    "lodging",
    "preferences",
)

_MISSING_TO_FIELD: dict[str, PlanField] = {
    "destination": "destination",
    "dates": "dates",
    "start_date": "dates",
    "end_date": "dates",
    "travelers": "travelers",
    "child_heights_cm": "child_height_cm",
    "child_height_cm": "child_height_cm",
    "budget": "budget",
    "budget_vnd": "budget",
}

# (vi, en); each entry is exactly one question.
_QUESTIONS: dict[PlanField, tuple[str, str]] = {
    "destination": ("Bạn muốn đi đâu?", "Where would you like to go?"),
    "dates": (
        "Bạn định đi từ ngày nào đến ngày nào?",
        "What are your start and end dates?",
    ),
    "travelers": (
        "Chuyến đi có bao nhiêu người lớn và trẻ em (kèm tuổi các bé)?",
        "How many adults and children (with ages) are travelling?",
    ),
    "child_height_cm": (
        "Các bé cao khoảng bao nhiêu cm, để mình kiểm tra giá vé theo chiều cao?",
        "How tall is each child in cm, so I can check height-based tickets?",
    ),
    "budget": (
        "Tổng ngân sách dự kiến cho chuyến đi là bao nhiêu?",
        "What is your total budget for the trip in VND?",
    ),
    "lodging": (
        "Bạn muốn mình tự chọn chỗ ở, đã có chỗ ở rồi, hay muốn ở một khách sạn cụ thể?",
        "Should I pick lodging for you, have you already booked, or do you want a specific hotel?",
    ),
    "preferences": (
        "Bạn thích kiểu trải nghiệm hay nhịp độ nào, hay để mình tự chọn?",
        "Any experiences or pace you prefer, or shall I choose for you?",
    ),
}


def next_field(
    draft: PlanDraft, profile: TripProfile, questions: Sequence[ClarificationQuestion]
) -> PlanField | None:
    missing = {
        _MISSING_TO_FIELD[item] for item in profile.missing_info if item in _MISSING_TO_FIELD
    }
    missing.update(
        _MISSING_TO_FIELD[question.field]
        for question in questions
        if question.field in _MISSING_TO_FIELD
    )
    for field in FIELD_ORDER:
        if field in missing:
            return field
        if field == "lodging" and _overnight(profile) and profile.lodging is None:
            return field
        if (
            field == "preferences"
            and not draft.preferences_asked
            and not draft.interests
            and draft.pace is None
        ):
            return field
    return None


def invalid_reason(field: PlanField, draft: PlanDraft, language: Language) -> str | None:
    english = language == "en"
    if field == "dates" and draft.start_date and draft.end_date:
        days = (draft.end_date - draft.start_date).days + 1
        if draft.end_date < draft.start_date:
            return (
                "The end date is before the start date."
                if english
                else "Ngày về đang trước ngày đi."
            )
        if days > MAX_TRIP_DAYS:
            return (
                f"Trips can last at most {MAX_TRIP_DAYS} days."
                if english
                else f"Chuyến đi chỉ được tối đa {MAX_TRIP_DAYS} ngày."
            )
        if draft.stated_duration_days is not None and draft.stated_duration_days != days:
            return (
                f"The dates span {days} days but you mentioned {draft.stated_duration_days}."
                if english
                else f"Khoảng ngày là {days} ngày nhưng bạn nói {draft.stated_duration_days} ngày."
            )
    if field == "travelers" and draft.travelers is not None:
        adults = draft.travelers.adults
        total = (adults or 0) + len(draft.travelers.children)
        if total > MAX_TRAVELERS:
            return (
                f"A trip supports at most {MAX_TRAVELERS} travelers."
                if english
                else f"Mỗi chuyến chỉ hỗ trợ tối đa {MAX_TRAVELERS} người."
            )
        if adults == 0:
            return "At least one adult is required." if english else "Cần ít nhất một người lớn."
    return None


def render_question(
    field: PlanField,
    draft: PlanDraft,
    language: Language,
    destination_name: str | None,
    invalid_reason: str | None,
) -> str:
    english = language == "en"
    question = _QUESTIONS[field][int(english)]
    if field == "dates" and draft.stated_duration_days and draft.start_date is None:
        days = draft.stated_duration_days
        question = (
            f"For {days} days, which date do you start?"
            if english
            else f"Đi {days} ngày, bạn bắt đầu từ ngày nào?"
        )
    parts = [part for part in (_context(draft, english, destination_name), invalid_reason) if part]
    return " ".join([*parts, question])


def _overnight(profile: TripProfile) -> bool:
    return bool(profile.start_date and profile.end_date and profile.end_date > profile.start_date)


def _context(draft: PlanDraft, english: bool, destination_name: str | None) -> str | None:
    known: list[str] = []
    if destination_name and draft.destination_id:
        known.append(f"{'Trip to' if english else 'Chuyến'} {destination_name}")
    travelers = draft.travelers
    if travelers is not None and travelers.adults:
        known.append(
            f"{travelers.adults} {'adults' if english else 'người lớn'}"
            + (
                f", {len(travelers.children)} {'children' if english else 'trẻ em'}"
                if travelers.children
                else ""
            )
        )
    return " · ".join(known) + "." if known else None
