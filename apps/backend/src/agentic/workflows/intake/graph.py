# Biên dịch intake graph extract → route với generator provider-neutral được inject từ FastAPI.
from datetime import date

from langgraph.graph import END, START, StateGraph

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.state.intake import IntakeState
from src.agentic.workflows.intake.contract import IntakeResult, TripProfileGenerator
from src.agentic.workflows.intake.generator import LangChainTripProfileGenerator
from src.agentic.workflows.intake.nodes.extract_profile import (
    create_extract_profile_node,
    redact_intake_message,
)
from src.agentic.workflows.intake.nodes.route_profile import next_after_extract, route_profile
from src.shared.trip_profile_dto import TripProfile, TripProfileInput


class IntakeAgent:
    def __init__(self, generator: TripProfileGenerator) -> None:
        graph = StateGraph(IntakeState)
        graph.add_node("extract_profile", create_extract_profile_node(generator))
        graph.add_node("route_profile", route_profile)
        graph.add_edge(START, "extract_profile")
        graph.add_conditional_edges("extract_profile", next_after_extract)
        graph.add_edge("route_profile", END)
        self._graph = graph.compile()

    async def collect(
        self,
        user_message: str,
        *,
        selected_destination_id: str | None = None,
        selected_start_date: date | None = None,
        selected_end_date: date | None = None,
        requested_destination: str | None = None,
        preferred_language: str | None = None,
        previous_profile: TripProfile | None = None,
        structured_input: TripProfileInput | None = None,
    ) -> IntakeResult:
        state = await self._graph.ainvoke(
            {
                "redacted_message": redact_intake_message(user_message),
                "repair_attempts": 0,
                "selected_destination_id": selected_destination_id,
                "selected_start_date": selected_start_date,
                "selected_end_date": selected_end_date,
                "requested_destination": requested_destination,
                "preferred_language": preferred_language,
                "previous_profile": previous_profile,
                "structured_input": structured_input,
            }
        )
        return state["result"]


def create_intake_agent(runtime: AgentRuntime) -> IntakeAgent:
    """Ghép intake graph với model và trace request-scoped tạo bởi create_agent_runtime()."""
    return IntakeAgent(LangChainTripProfileGenerator(runtime))


## Kết quả: trả IntakeResult đã định tuyến plan/ask_user/unsupported, không phụ thuộc SDK provider cụ thể.
