# Kiểm tra deterministic extraction thành TripProfile: địa điểm đang bật, ngày 1–5, số khách và ngân sách.
import unicodedata
from datetime import date
from typing import cast

from src.agentic.workflows.intake.contract import ExtractedTravelers, TripProfileExtraction
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_profile_dto import (
    BudgetVnd,
    ClarificationAnswer,
    ClarificationField,
    ClarificationQuestion,
    LodgingPreference,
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
    "child_height_cm": (
        "Vui lòng cho biết chiều cao của từng trẻ được hỏi (cm).",
        "What is the height of each child listed below (cm)?",
    ),
    "accommodation": (
        "Bạn ưu tiên khu vực hoặc loại hình lưu trú nào?",
        "Which accommodation area or style do you prefer?",
    ),
    "preferences": (
        "Bạn có ưu tiên đặc biệt nào cho lịch trình không?",
        "Do you have any specific preferences for this itinerary?",
    ),
}

CLARIFICATION_SUGGESTED_OPTIONS: dict[str, tuple[list[str], list[str]]] = {
    "destination": (["Đà Lạt", "Nha Trang"], ["Da Lat", "Nha Trang"]),
    "dates": (
        ["2 ngày 1 đêm", "3 ngày 2 đêm", "4 ngày 3 đêm"],
        ["2 days 1 night", "3 days 2 nights", "4 days 3 nights"],
    ),
    "travelers": (
        ["1 người lớn", "2 người lớn", "2 người lớn, 1 trẻ em"],
        ["1 adult", "2 adults", "2 adults, 1 child"],
    ),
    "budget": (
        ["3.000.000 VNĐ", "5.000.000 VNĐ", "8.000.000 VNĐ"],
        ["3,000,000 VND", "5,000,000 VND", "8,000,000 VND"],
    ),
    "child_height_cm": (["95", "115", "135"], ["95", "115", "135"]),
    "accommodation": (
        ["Gần trung tâm", "Yên tĩnh ngoại ô", "Gần biển / hồ"],
        ["Near city center", "Quiet outskirts", "Near beach or lake"],
    ),
    "preferences": (
        ["Thoải mái, ít di chuyển", "Nhiều trải nghiệm ẩm thực", "Ưu tiên trong nhà"],
        ["Relaxed pace", "Food focused", "Indoor friendly"],
    ),
}


def build_trip_profile(
    extraction: TripProfileExtraction,
) -> tuple[TripProfile, tuple[ClarificationQuestion, ...]]:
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
        preferred_poi_ids=extraction.preferred_poi_ids,
        lodging=extraction.lodging,
        missing_info=missing_info,
        route="ask_user" if missing_info else "plan",
    )
    registry = DestinationRegistry()
    validate_selected_poi_ids(profile, registry)
    if profile.destination_id is not None and profile.lodging is None and profile.preferred_poi_ids:
        catalog = {item["poi_id"]: item for item in registry.list_pois(profile.destination_id)}
        selected_hotels = [
            poi_id
            for poi_id in profile.preferred_poi_ids
            if catalog[poi_id].get("category") == "accommodation"
        ]
        if len(selected_hotels) == 1:
            profile = profile.model_copy(
                update={
                    "lodging": LodgingPreference(
                        mode="selected", accommodation_poi_id=selected_hotels[0]
                    )
                }
            )
    profile = apply_height_policy(profile)
    return profile, build_clarification_questions(profile, registry)


def profile_from_structured(
    structured: TripProfileInput,
    *,
    selected_destination_id: str | None,
    language: TripLanguage | None,
) -> tuple[TripProfile, tuple[str, ...]]:
    travelers = structured.travelers
    profile, questions = build_trip_profile(
        TripProfileExtraction(
            destination_id=selected_destination_id,
            start_date=structured.start_date,
            end_date=structured.end_date,
            travelers=(
                ExtractedTravelers(
                    adults=travelers.adults,
                    children=travelers.children,
                    child_heights_cm=travelers.child_heights_cm,
                    mobility_notes=travelers.mobility_notes,
                )
                if travelers is not None
                else None
            ),
            interests=structured.interests,
            pace=structured.pace,
            transport=structured.transport,
            language=language,
            preferred_poi_ids=structured.selected_poi_ids,
            lodging=structured.lodging,
        )
    )
    return profile, tuple(question.prompt for question in questions)


def profile_from_client(
    profile: TripProfile,
) -> tuple[TripProfile, tuple[ClarificationQuestion, ...]]:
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
                    child_heights_cm=travelers.child_heights_cm,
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
            preferred_poi_ids=profile.preferred_poi_ids,
            lodging=profile.lodging,
        )
    )


def validate_selected_poi_ids(profile: TripProfile, registry: DestinationRegistry) -> None:
    lodging_id = profile.lodging.accommodation_poi_id if profile.lodging else None
    if not profile.preferred_poi_ids and not lodging_id:
        return
    if profile.destination_id is None:
        raise ValueError("Selected POIs require a destination")
    items = {item["poi_id"]: item for item in registry.list_pois(profile.destination_id)}
    if lodging_id and items.get(lodging_id, {}).get("category") != "accommodation":
        raise ValueError("Accommodation must belong to the destination catalog")
    if len(profile.preferred_poi_ids) != len(set(profile.preferred_poi_ids)):
        raise ValueError("Selected POI identifiers must be unique")
    if any(poi_id not in items for poi_id in profile.preferred_poi_ids):
        raise ValueError("Selected POI does not belong to the selected destination")


def _height_question_indexes(
    profile: TripProfile, registry: DestinationRegistry
) -> tuple[int, ...]:
    if profile.destination_id is None or profile.travelers is None:
        return ()
    validate_selected_poi_ids(profile, registry)
    selected = set(profile.preferred_poi_ids)
    needs_height = False
    for raw in registry.list_pois(profile.destination_id):
        if raw["poi_id"] not in selected:
            continue
        for rule in raw.get("ticket_prices") or ():
            if rule.get("price_status") == "verified" and (
                rule.get("min_height_cm") is not None
                or rule.get("max_height_cm_exclusive") is not None
            ):
                needs_height = True
                break
        if needs_height:
            break
    heights = profile.travelers.child_heights_cm
    if not heights:
        heights = [None] * len(profile.travelers.children)
    has_explicit_unknown_height = any(
        height is None for height in profile.travelers.child_heights_cm
    )
    if not needs_height and not has_explicit_unknown_height:
        return ()
    return tuple(
        index for index in range(len(profile.travelers.children)) if heights[index] is None
    )


def apply_height_policy(profile: TripProfile) -> TripProfile:
    registry = DestinationRegistry()
    missing_indexes = _height_question_indexes(profile, registry)
    if not missing_indexes:
        return profile
    missing = list(profile.missing_info)
    if "child_heights_cm" not in missing:
        missing.append("child_heights_cm")
    return profile.model_copy(update={"missing_info": missing, "route": "ask_user"})


def build_clarification_questions(
    profile: TripProfile,
    registry: DestinationRegistry,
    question_namespace: str | None = None,
) -> tuple[ClarificationQuestion, ...]:
    """Build server-owned questions; the optional namespace binds them to one trip."""
    prefix = f"{question_namespace}:" if question_namespace else ""
    language_index = 1 if profile.language == "en" else 0
    result: list[ClarificationQuestion] = []
    canonical_fields = {
        "start_date": "dates",
        "end_date": "dates",
        "budget_vnd": "budget",
        "child_heights_cm": "child_height_cm",
    }
    seen: set[str] = set()
    for item in profile.missing_info:
        field = cast(ClarificationField, canonical_fields.get(item, item))
        if field == "child_height_cm":
            continue
        if field not in CLARIFICATION_QUESTIONS or field in seen:
            continue
        seen.add(field)
        result.append(
            ClarificationQuestion(
                question_id=f"{prefix}profile:{field}",
                field=field,
                prompt=CLARIFICATION_QUESTIONS[field][language_index],
                answer_type="text" if field != "dates" else "date",
                required=True,
                suggested_options=list(
                    CLARIFICATION_SUGGESTED_OPTIONS.get(field, ([], []))[language_index]
                ),
                allow_custom_input=True,
            )
        )
        if len(result) == MAX_CLARIFICATION_QUESTIONS:
            return tuple(result)
    for index in _height_question_indexes(profile, registry):
        result.append(
            ClarificationQuestion(
                question_id=f"{prefix}child-height:{index}",
                field="child_height_cm",
                prompt=(
                    f"Chiều cao của trẻ số {index + 1} (cm)?"
                    if language_index == 0
                    else f"What is child {index + 1}'s height (cm)?"
                ),
                answer_type="integer",
                required=True,
                traveler_index=index,
                min_value=30,
                max_value=250,
                suggested_options=list(
                    CLARIFICATION_SUGGESTED_OPTIONS["child_height_cm"][language_index]
                ),
                allow_custom_input=True,
            )
        )
        if len(result) == MAX_CLARIFICATION_QUESTIONS:
            break
    return tuple(result)


def build_accommodation_question(
    profile: TripProfile, registry: DestinationRegistry
) -> ClarificationQuestion:
    hotels = registry.list_pois(profile.destination_id) if profile.destination_id else []
    english = profile.language == "en"
    return ClarificationQuestion(
        question_id="accommodation",
        field="accommodation",
        prompt="Where would you like to stay?" if english else "Bạn muốn chọn chỗ nghỉ nào?",
        answer_type="text",
        allow_custom_input=False,
        suggested_options=[
            str(item.get("name_en") or item["name_vi"]) if english else str(item["name_vi"])
            for item in hotels
            if item.get("category") == "accommodation"
        ]
        + (
            ["Let AI suggest suitable accommodation", "No accommodation needed"]
            if english
            else ["Để AI gợi ý chỗ nghỉ phù hợp", "Không cần lưu trú"]
        ),
    )


def apply_clarification_answers(
    profile: TripProfile,
    issued_questions: tuple[ClarificationQuestion, ...] | list[ClarificationQuestion],
    answers: tuple[ClarificationAnswer, ...] | list[ClarificationAnswer],
) -> TripProfile:
    issued = {question.question_id: question for question in issued_questions}
    if len(issued) != len(issued_questions):
        raise ValueError("Issued clarification question identifiers must be unique")
    if len({answer.question_id for answer in answers}) != len(answers):
        raise ValueError("Clarification answers must not be duplicated")
    if any(answer.question_id not in issued for answer in answers):
        raise ValueError("Clarification question is stale or does not belong to this trip")
    heights = list(profile.travelers.child_heights_cm) if profile.travelers else []
    if profile.travelers and not heights:
        heights = [None] * len(profile.travelers.children)
    for answer in answers:
        question = issued[answer.question_id]
        if question.field == "legacy":
            raise ValueError("Legacy clarification questions cannot be answered")
        if question.field == "accommodation":
            if not isinstance(answer.value, str):
                raise ValueError("Accommodation answer must match an issued catalog option")
            registry = DestinationRegistry()
            expected = build_accommodation_question(profile, registry)
            if (
                answer.value == expected.suggested_options[-2]
                and answer.value in question.suggested_options
            ):
                lodging = LodgingPreference(mode="auto")
            elif (
                answer.value == expected.suggested_options[-1]
                and answer.value in question.suggested_options
            ):
                lodging = LodgingPreference(mode="none")
            else:
                hotels = (
                    registry.list_pois(profile.destination_id) if profile.destination_id else []
                )
                matches = [
                    item
                    for item in hotels
                    if item.get("category") == "accommodation"
                    and answer.value in {item["poi_id"], item["name_vi"], item.get("name_en")}
                    and any(
                        name in question.suggested_options
                        for name in (item["name_vi"], item.get("name_en"), item["poi_id"])
                    )
                ]
                if len(matches) != 1:
                    raise ValueError("Accommodation answer is ambiguous or unavailable")
                lodging = LodgingPreference(
                    mode="selected", accommodation_poi_id=matches[0]["poi_id"]
                )
            profile = profile.model_copy(update={"lodging": lodging})
            continue
        if question.field != "child_height_cm":
            if question.answer_type == "integer" and not isinstance(answer.value, int):
                raise ValueError("Clarification answer has the wrong type")
            if question.answer_type != "integer" and not isinstance(
                answer.value, (str, int, float)
            ):
                raise ValueError("Clarification answer has the wrong type")
            continue
        if question.traveler_index is None:
            raise ValueError("Child height clarification is missing traveler_index")
        if profile.travelers is None or question.traveler_index >= len(profile.travelers.children):
            raise ValueError("Clarification traveler index is invalid")
        value = answer.value
        if isinstance(value, bool):
            raise ValueError("Child height must be an integer")
        if isinstance(value, int):
            parsed = value
        elif isinstance(value, str) and value.strip().lstrip("+-").isdigit():
            parsed = int(value.strip())
        else:
            raise ValueError("Child height must be an integer")
        if not 30 <= parsed <= 250:
            raise ValueError("Child height must be between 30 and 250 cm")
        heights[question.traveler_index] = parsed
    if not profile.travelers:
        return profile
    travelers = profile.travelers.model_copy(update={"child_heights_cm": heights})
    remaining = [item for item in profile.missing_info if item != "child_heights_cm"]
    complete = (
        profile.destination_id is not None
        and profile.start_date is not None
        and profile.end_date is not None
        and profile.budget_vnd.total is not None
        and all(height is not None for height in heights)
    )
    return profile.model_copy(
        update={
            "travelers": travelers,
            "missing_info": remaining,
            "route": "plan" if complete and not remaining else "ask_user",
        }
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
    child_heights = extraction.travelers.child_heights_cm
    if len(child_heights) != len(extraction.travelers.children):
        child_heights = []
    try:
        return Travelers(
            adults=extraction.travelers.adults,
            children=extraction.travelers.children,
            child_heights_cm=child_heights,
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
