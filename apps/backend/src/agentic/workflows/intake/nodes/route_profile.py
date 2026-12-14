# Chọn bước tiếp theo sau extraction và định tuyến kết quả intake bằng validator deterministic.
from langgraph.graph import END

from src.agentic.state.intake import IntakeState
from src.agentic.workflows.intake.contract import IntakeResult, TripProfileExtraction
from src.agentic.workflows.intake.nodes.extract_profile import MAX_SCHEMA_REPAIRS
from src.agentic.workflows.intake.nodes.validate_profile import (
    build_trip_profile,
    destination_id_for_name,
)


def merge_extraction(state: IntakeState) -> TripProfileExtraction:
    extraction = state["extraction"]
    assert extraction is not None
    previous = state.get("previous_profile")
    selected = state.get("selected_destination_id")
    requested = state.get("requested_destination")
    language = state.get("preferred_language")
    values = extraction.model_dump()
    # Models often copy an enabled destination's own name ("Đà Lạt") into
    # requested_destination with destination_id=null; that is not a different place.
    if values["destination_id"] is None:
        values["destination_id"] = destination_id_for_name(values["requested_destination"])
    if previous is not None:
        old = previous.model_dump()
        if previous.lodging is not None:
            values["lodging"] = old["lodging"]
        for key in (
            "requested_destination",
            "start_date",
            "end_date",
            "travelers",
            "pace",
            "transport",
            "language",
            "preferred_poi_ids",
        ):
            if values[key] is None:
                values[key] = old[key]
        if values["destination_id"] is None and extraction.requested_destination is None:
            values["destination_id"] = old["destination_id"]
        if values["budget_vnd"]["total"] is None:
            values["budget_vnd"]["total"] = old["budget_vnd"]["total"]
        for key in ("interests", "hard_constraints"):
            if not values[key]:
                values[key] = old[key]
        if values.get("travelers") and not values["travelers"].get("child_heights_cm"):
            values["travelers"]["child_heights_cm"] = (old.get("travelers") or {}).get(
                "child_heights_cm", []
            )
    if (
        selected is not None
        and requested is None
        and values["destination_id"] is None
        and values["requested_destination"] is None
    ):
        values["destination_id"] = selected
    if requested is not None and values["requested_destination"] is None:
        values["requested_destination"] = requested
    if language is not None:
        values["language"] = language
    # Calendar values are explicit user input validated by the HTTP DTO.
    # Do not ask the model to reconstruct or guess these dates from prose.
    if state.get("selected_start_date") is not None and state.get("selected_end_date") is not None:
        values["start_date"] = state["selected_start_date"]
        values["end_date"] = state["selected_end_date"]
    structured = state.get("structured_input")
    if structured is not None:
        for key in ("start_date", "end_date", "pace", "transport", "lodging"):
            value = getattr(structured, key)
            if value is not None:
                values[key] = value
        if structured.travelers is not None:
            extracted_notes = (values.get("travelers") or {}).get("mobility_notes")
            travelers = structured.travelers.model_dump()
            if travelers["mobility_notes"] is None:
                travelers["mobility_notes"] = extracted_notes
            values["travelers"] = travelers
        values["interests"] = list(dict.fromkeys([*structured.interests, *values["interests"]]))
        if structured.selected_poi_ids:
            values["preferred_poi_ids"] = list(structured.selected_poi_ids)
    return TripProfileExtraction.model_validate(values)


def next_after_extract(state: IntakeState) -> str:
    if state.get("result") is not None:
        return END
    if state.get("extraction") is not None:
        return "route_profile"
    if state["repair_attempts"] <= MAX_SCHEMA_REPAIRS:
        return "extract_profile"
    return "route_profile"


async def route_profile(state: IntakeState) -> dict[str, IntakeResult]:
    if state.get("extraction") is None:
        return {"result": IntakeResult(profile=None, error=state["error"])}
    profile, questions = build_trip_profile(merge_extraction(state))
    return {"result": IntakeResult(profile=profile, questions=questions)}


## Kết quả: lỗi schema hết lượt sửa không bao giờ thành route plan; extraction hợp lệ đi qua validator.
