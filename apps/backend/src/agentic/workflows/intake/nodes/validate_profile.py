# Kiểm tra deterministic extraction thành TripProfile: địa điểm đang bật, ngày 1–5, số khách và ngân sách.
import unicodedata
from datetime import date

from src.agentic.workflows.intake.contract import ExtractedTravelers, TripProfileExtraction
from src.api.dtos.trip_profile import (
    BudgetVnd,
    Travelers,
    TripLanguage,
    TripProfile,
    TripProfileInput,
    get_enabled_destination_ids,
)

MAX_TRIP_DAYS = 5
MAX_CLARIFICATION_QUESTIONS = 3

CLARIFICATION_QUESTIONS = {
    "destination": ("Bạn muốn đi Đà Lạt hay Nha Trang?", "Would you like Da Lat or Nha Trang?"),
    "dates": ("Bạn dự định đi từ ngày nào đến ngày nào?", "What are your start and end dates?"),
    "travelers": (
        "Có bao nhiêu người lớn và trẻ em đi cùng?",
        "How many adults and children are travelling?",
    ),
    "budget": ("Tổng ngân sách dự kiến là bao nhiêu VND?", "What is your total budget in VND?"),
}


def build_trip_profile(extraction: TripProfileExtraction) -> tuple[TripProfile, tuple[str, ...]]:
    if is_unsupported_destination(extraction):
        return (
            TripProfile(
                destination_id=None,
                requested_destination=extraction.requested_destination,
                start_date=None,
                end_date=None,
                travelers=None,
                budget_vnd=BudgetVnd(),
                language=extraction.language or "vi",
                missing_info=[],
                route="unsupported",
            ),
            (),
        )

    missing_info = missing_profile_fields(extraction)
    start_date, end_date = valid_dates(extraction, missing_info)
    profile = TripProfile(
        destination_id=enabled_destination_id(extraction),
        requested_destination=extraction.requested_destination,
        start_date=start_date,
        end_date=end_date,
        travelers=valid_travelers(extraction),
        budget_vnd=extraction.budget_vnd,
        interests=extraction.interests,
        pace=extraction.pace,
        transport=extraction.transport,
        language=extraction.language or "vi",
        hard_constraints=extraction.hard_constraints,
        missing_info=missing_info,
        route="ask_user" if missing_info else "plan",
    )
    return profile, clarification_questions(missing_info, profile.language)


def profile_from_structured(
    structured: TripProfileInput,
    *,
    selected_destination_id: str | None,
    language: TripLanguage | None,
) -> tuple[TripProfile, tuple[str, ...]]:
    travelers = structured.travelers
    return build_trip_profile(
        TripProfileExtraction(
            destination_id=selected_destination_id,
            start_date=structured.start_date,
            end_date=structured.end_date,
            travelers=(
                ExtractedTravelers(
                    adults=travelers.adults,
                    children=travelers.children,
                    mobility_notes=travelers.mobility_notes,
                )
                if travelers is not None
                else None
            ),
            interests=structured.interests,
            pace=structured.pace,
            transport=structured.transport,
            language=language,
        )
    )


def profile_from_client(profile: TripProfile) -> tuple[TripProfile, tuple[str, ...]]:
    """Recompute route and missing_info from the data fields a client sent."""
    travelers = profile.travelers
    return build_trip_profile(
        TripProfileExtraction(
            destination_id=profile.destination_id,
            requested_destination=profile.requested_destination,
            start_date=profile.start_date,
            end_date=profile.end_date,
            travelers=(
                ExtractedTravelers(
                    adults=travelers.adults,
                    children=travelers.children,
                    mobility_notes=travelers.mobility_notes,
                )
                if travelers is not None
                else None
            ),
            budget_vnd=profile.budget_vnd,
            interests=profile.interests,
            pace=profile.pace,
            transport=profile.transport,
            language=profile.language,
            hard_constraints=profile.hard_constraints,
        )
    )


def is_unsupported_destination(extraction: TripProfileExtraction) -> bool:
    return (
        extraction.requested_destination is not None and enabled_destination_id(extraction) is None
    )


def _destination_key(name: str) -> str:
    folded = unicodedata.normalize("NFD", name.casefold().replace("đ", "d"))
    return "".join(char for char in folded if char.isalnum() and not unicodedata.combining(char))


def destination_id_for_name(name: str | None) -> str | None:
    """Map a place name to an enabled destination via its registry id/name_vi/name_en."""
    if not name:
        return None
    key = _destination_key(name)
    if not key:
        return None
    from src.services.destination_registry import DestinationRegistry

    for item in DestinationRegistry().catalog():
        names = (item.destination_id, item.name_vi, item.name_en)
        if key in {_destination_key(value) for value in names}:
            return item.destination_id
    return None


def enabled_destination_id(extraction: TripProfileExtraction) -> str | None:
    if extraction.destination_id in get_enabled_destination_ids():
        return extraction.destination_id
    return None


def missing_profile_fields(extraction: TripProfileExtraction) -> list[str]:
    missing: list[str] = []
    if enabled_destination_id(extraction) is None:
        missing.append("destination")
    if dates_are_invalid(extraction):
        missing.append("dates")
    if valid_travelers(extraction) is None:
        missing.append("travelers")
    if extraction.budget_vnd.total is None:
        missing.append("budget")
    return missing


def dates_are_invalid(extraction: TripProfileExtraction) -> bool:
    if extraction.start_date is None or extraction.end_date is None:
        return True
    duration_days = (extraction.end_date - extraction.start_date).days + 1
    return (
        extraction.end_date < extraction.start_date
        or duration_days > MAX_TRIP_DAYS
        or extraction.stated_duration_days is not None
        and extraction.stated_duration_days != duration_days
    )


def valid_dates(
    extraction: TripProfileExtraction, missing_info: list[str]
) -> tuple[date | None, date | None]:
    if "dates" in missing_info:
        return None, None
    return extraction.start_date, extraction.end_date


def valid_travelers(extraction: TripProfileExtraction) -> Travelers | None:
    if extraction.travelers is None or extraction.travelers.adults is None:
        return None
    try:
        return Travelers(
            adults=extraction.travelers.adults,
            children=extraction.travelers.children,
            mobility_notes=extraction.travelers.mobility_notes,
        )
    except ValueError:
        return None


def clarification_questions(missing_info: list[str], language: str) -> tuple[str, ...]:
    language_index = 1 if language == "en" else 0
    return tuple(
        CLARIFICATION_QUESTIONS[item][language_index]
        for item in missing_info[:MAX_CLARIFICATION_QUESTIONS]
    )


## Kết quả: trả TripProfile plan/ask_user/unsupported và tối đa ba câu hỏi bổ sung, không suy đoán dữ kiện thiếu.
