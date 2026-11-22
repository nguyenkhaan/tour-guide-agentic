"""Resolve conversational references from reviewed catalog and owner-scoped turn metadata.

No previous assistant answer is treated as evidence and no model chooses ownership or filters.
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from src.modules.narration.narration_dto import Language, NarrationPoiOption, NarrationRequest


def normalized(text: str) -> str:
    text = unicodedata.normalize("NFD", text.casefold()).replace("đ", "d")
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return " ".join(re.findall(r"[a-z0-9]+", text))


def names(poi: dict[str, Any]) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            normalized(str(poi.get(key, ""))) for key in ("name_vi", "name_en") if poi.get(key)
        )
    )


def mentions(text: str, aliases: tuple[str, ...]) -> bool:
    return any(f" {alias} " in f" {text} " for alias in aliases if alias)


@dataclass(frozen=True)
class NarrationTurn:
    question: str
    metadata: dict[str, Any]


@dataclass(frozen=True)
class NarrationResolution:
    question: str
    language: Language
    poi_ids: tuple[str, ...]
    clarification: str | None = None
    options: tuple[NarrationPoiOption, ...] = ()
    suggested_destination: str | None = None
    edit_trip: bool = False
    use_trip: bool = False


def resolve_narration(
    request: NarrationRequest,
    question: str,
    pois: list[dict[str, Any]],
    destinations: list[dict[str, str]],
    turns: tuple[NarrationTurn, ...] = (),
) -> NarrationResolution:
    text = normalized(question)
    catalog = {str(poi["poi_id"]): poi for poi in pois}
    explicit = tuple(key for key, poi in catalog.items() if mentions(text, names(poi)))
    without_names = f" {text} "
    for poi in pois:
        for alias in names(poi):
            without_names = without_names.replace(f" {alias} ", " ")
    english = len(
        re.findall(
            r"\b(when|what|why|how|where|which|tell|about|built|completed|construction|architecture|compare|please|english)\b",
            without_names,
        )
    )
    vietnamese = len(
        re.findall(
            r"\b(khi nao|nam nao|vi sao|tai sao|the nao|gioi thieu|lich su|kien truc|so sanh|tieng viet|hoan thanh|xay dung|ngay mai)\b",
            without_names,
        )
    )
    previous = turns[0] if turns else None
    preferred = (
        previous.metadata.get("language", request.preferred_language)
        if previous
        else request.preferred_language
    )
    language: Language = (
        request.language
        if request.language != "auto"
        else "en"
        if english > vietnamese
        else "vi"
        if vietnamese > english
        else "en"
        if preferred == "en"
        else "vi"
    )
    if request.language == "auto" and re.search(
        r"\b(?:in english|english please|tieng anh)\b", text
    ):
        language = "en"
    elif request.language == "auto" and re.search(r"\b(?:in vietnamese|tieng viet)\b", text):
        language = "vi"
    selected = tuple(
        dict.fromkeys(request.poi_ids or ((request.poi_id,) if request.poi_id else ()))
    )
    stored_ids = previous.metadata.get("poi_ids", ()) if previous else ()
    previous_ids = tuple(
        key
        for key in (stored_ids if isinstance(stored_ids, (list, tuple)) else ())
        if isinstance(key, str) and key in catalog
    )
    if previous and not previous_ids:
        previous_ids = tuple(
            key
            for key, poi in catalog.items()
            if mentions(normalized(previous.question), names(poi))
        )
    ids = explicit or selected
    for destination in destinations:
        if destination["destination_id"] != request.destination_id and mentions(
            text, tuple(normalized(destination[key]) for key in ("name_vi", "name_en"))
        ):
            return NarrationResolution(
                question,
                language,
                (),
                "Câu hỏi thuộc điểm đến khác. Hãy mở hội thoại cho điểm đến đó."
                if language == "vi"
                else "Please open a conversation for that destination.",
                suggested_destination=destination["destination_id"],
            )
    if len(ids) > 3:
        return NarrationResolution(
            question,
            language,
            (),
            "Hãy chọn tối đa ba địa điểm để so sánh."
            if language == "vi"
            else "Please compare at most three places.",
        )
    if any(key not in catalog for key in selected):
        raise ValueError("POI does not belong to the destination")
    follow_up = bool(
        re.search(
            r"\b(no|o do|noi nay|dia diem nay|ngay do|hai noi|ca hai|them|hon|it|its|there|that day|this place|both|more)\b",
            text,
        )
    )
    repeat_topic = bool(
        re.fullmatch(
            r"(?:chi tiet hon|noi ro hon|more details|tell me more|in english|english please|(?:noi |tra loi |dich )?(?:bang )?tieng anh|tieng viet|in vietnamese)",
            text,
        )
    )
    if not ids and previous_ids and follow_up:
        ids = previous_ids
    ambiguous = (
        len(ids) > 1
        and bool(re.search(r"\b(no|it|its|dia diem nay|this place)\b", text))
        and not explicit
    )
    trip_followup = request.intent == "trip" or bool(
        previous
        and previous.metadata.get("intent") == "trip"
        and (follow_up or repeat_topic)
        and request.intent == "auto"
    )
    if ambiguous or (
        follow_up and not ids and not trip_followup and not (repeat_topic and previous)
    ):
        candidates = ids or previous_ids or tuple(catalog)[:6]
        return NarrationResolution(
            question,
            language,
            (),
            "Bạn muốn hỏi địa điểm nào?" if language == "vi" else "Which place do you mean?",
            tuple(
                NarrationPoiOption(
                    poi_id=key,
                    title=str(catalog[key]["name_vi" if language == "vi" else "name_en"]),
                )
                for key in candidates
            ),
        )
    if previous and (repeat_topic or (explicit and re.match(r"^(?:con |what about |and )", text))):
        previous_question = str(previous.metadata.get("resolved_question") or previous.question)
        for poi in pois:
            for key in ("name_vi", "name_en"):
                previous_question = (
                    re.sub(
                        re.escape(str(poi.get(key, ""))), "", previous_question, flags=re.IGNORECASE
                    )
                    if poi.get(key)
                    else previous_question
                )
        prior_budget = max(0, 465 - len(question))
        question = f"{question}. Context: {previous_question.strip()[:prior_budget]}"
        ids = ids or previous_ids
    edit_trip = bool(
        re.search(
            r"\b(doi lich|sua lich|huy lich|dat phong|book|change my itinerary|cancel my trip|replan)\b",
            text,
        )
    )
    use_trip = trip_followup or (
        request.intent == "auto"
        and bool(
            re.search(
                r"\b(lich trinh|chuyen di cua|ngay mai|ngay thu|my trip|my itinerary|tomorrow|day [1-9])\b",
                text,
            )
        )
    )
    if ids:
        titles = ", ".join(str(catalog[key]["name_vi"]) for key in ids)
        contextual_question = f"{titles}: {question}"
        if len(contextual_question) <= 500:
            question = contextual_question
    return NarrationResolution(
        question[:500], language, ids, edit_trip=edit_trip, use_trip=use_trip
    )
