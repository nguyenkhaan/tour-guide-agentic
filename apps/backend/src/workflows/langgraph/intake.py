import re
from dataclasses import dataclass
from datetime import date
from typing import NotRequired, Protocol, TypedDict

from langgraph.graph import END, START, StateGraph

from src.api.dtos.trip_profile import BudgetVnd, Travelers, TripProfile, get_enabled_destination_ids
from src.tools.contracts import ToolError
from src.tools.gemini_client import ModelResult, TripProfilePromptInput
from src.workflows.langgraph.intake_state import TripProfileExtraction

MAX_SCHEMA_REPAIRS = 2
MAX_CLARIFICATION_QUESTIONS = 3
REPAIR_INSTRUCTION = "Your previous response was invalid. Return only JSON that conforms to the schema."

PII_PATTERNS = (
    re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE),
    re.compile(r"(?<!\d)(?:\+?84|0)(?:[ .-]?\d){9}(?!\d)"),
    re.compile(r"(?<!\d)\d{9}(?:\d{3})?(?!\d)"),
    re.compile(r"(?<!\d)[+-]?\d{1,2}\.\d{4,}\s*,\s*[+-]?\d{1,3}\.\d{4,}(?!\d)"),
)


class TripProfileGenerator(Protocol):
    async def generate_trip_profile(
        self, prompt_input: TripProfilePromptInput
    ) -> ModelResult[TripProfileExtraction]: ...


@dataclass(frozen=True)
class IntakeResult:
    profile: TripProfile | None
    questions: tuple[str, ...] = ()
    error: ToolError | None = None


class IntakeState(TypedDict):
    redacted_message: str
    repair_attempts: int
    extraction: NotRequired[TripProfileExtraction]
    error: NotRequired[ToolError]
    result: NotRequired[IntakeResult]


class IntakeAgent:
    def __init__(self, generator: TripProfileGenerator) -> None:
        self._generator = generator
        self._graph = self._build_graph()

    async def collect(self, user_message: str) -> IntakeResult:
        state = await self._graph.ainvoke(
            {"redacted_message": redact_intake_message(user_message), "repair_attempts": 0}
        )
        return state["result"]

    def _build_graph(self):
        graph = StateGraph(IntakeState)
        graph.add_node("extract", self._extract)
        graph.add_node("route", self._route)
        graph.add_edge(START, "extract")
        graph.add_conditional_edges("extract", self._next_after_extract)
        graph.add_edge("route", END)
        return graph.compile()

    async def _extract(self, state: IntakeState) -> dict:
        repair_instruction = REPAIR_INSTRUCTION if state["repair_attempts"] else None
        try:
            result = await self._generator.generate_trip_profile(
                TripProfilePromptInput(
                    redacted_user_message=state["redacted_message"],
                    repair_instruction=repair_instruction,
                )
            )
            return {"extraction": result.output}
        except ToolError as error:
            if error.code == "invalid_data":
                return {"error": error, "repair_attempts": state["repair_attempts"] + 1}
            return {"result": IntakeResult(profile=None, error=error)}

    def _next_after_extract(self, state: IntakeState) -> str:
        if "result" in state:
            return END
        if "extraction" in state:
            return "route"
        if state["repair_attempts"] <= MAX_SCHEMA_REPAIRS:
            return "extract"
        return "route"

    def _route(self, state: IntakeState) -> dict:
        if "extraction" not in state:
            error = state["error"]
            return {"result": IntakeResult(profile=None, error=error)}
        profile, questions = build_trip_profile(state["extraction"])
        return {"result": IntakeResult(profile=profile, questions=questions)}


def redact_intake_message(message: str) -> str:
    redacted_message = message
    for pattern in PII_PATTERNS:
        redacted_message = pattern.sub("[REDACTED]", redacted_message)
    return redacted_message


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
                missing_info=[],
                route="unsupported",
            ),
            (),
        )

    missing_info = missing_profile_fields(extraction)
    start_date, end_date = valid_dates(extraction, missing_info)
    travelers = valid_travelers(extraction)
    profile = TripProfile(
        destination_id=enabled_destination_id(extraction),
        requested_destination=extraction.requested_destination,
        start_date=start_date,
        end_date=end_date,
        travelers=travelers,
        budget_vnd=extraction.budget_vnd,
        interests=extraction.interests,
        pace=extraction.pace,
        language=extraction.language or "vi",
        hard_constraints=extraction.hard_constraints,
        missing_info=missing_info,
        route="ask_user" if missing_info else "plan",
    )
    return profile, clarification_questions(missing_info, profile.language)


def is_unsupported_destination(extraction: TripProfileExtraction) -> bool:
    return extraction.requested_destination is not None and enabled_destination_id(extraction) is None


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
        or duration_days > 5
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
    questions = {
        "destination": ("Bạn muốn đi Đà Lạt hay Nha Trang?", "Would you like Da Lat or Nha Trang?"),
        "dates": ("Bạn dự định đi từ ngày nào đến ngày nào?", "What are your start and end dates?"),
        "travelers": ("Có bao nhiêu người lớn và trẻ em đi cùng?", "How many adults and children are travelling?"),
        "budget": ("Tổng ngân sách dự kiến là bao nhiêu VND?", "What is your total budget in VND?"),
    }
    language_index = 1 if language == "en" else 0
    return tuple(questions[item][language_index] for item in missing_info[:MAX_CLARIFICATION_QUESTIONS])
