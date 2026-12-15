# Biên dịch intake graph extract → route với generator provider-neutral được inject từ FastAPI.
from datetime import date

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.state.intake import IntakeState
from src.agentic.workflows.intake.contract import IntakeResult, TripProfileGenerator
from src.agentic.workflows.intake.generator import LangChainTripProfileGenerator
from src.agentic.workflows.intake.nodes.ask_user import create_ask_user_node
from src.agentic.workflows.intake.nodes.extract_profile import (
    create_extract_profile_node,
    redact_intake_message,
)
from src.agentic.workflows.intake.nodes.route_profile import next_after_extract, route_profile
from src.shared.trip_profile_dto import TripProfile, TripProfileInput


class IntakeAgent:
    def __init__(
        self,
        generator: TripProfileGenerator,
        checkpointer: BaseCheckpointSaver | None = None,
    ) -> None:
        self._interruptible = checkpointer is not None
        graph = StateGraph(IntakeState)
        graph.add_node("extract_profile", create_extract_profile_node(generator))
        graph.add_node("route_profile", route_profile)
        graph.add_edge(START, "extract_profile")
        graph.add_conditional_edges("extract_profile", next_after_extract)
        graph.add_node("ask_user", create_ask_user_node(enabled=checkpointer is not None))
        graph.add_edge("route_profile", "ask_user")
        graph.add_conditional_edges(
            "ask_user", lambda state: "extract_profile" if state.get("resumed") else END
        )
        self._graph = graph.compile(checkpointer=checkpointer)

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
        thread_id: str | None = None,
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
            },
            self._config(thread_id),
        )
        return state["result"]

    async def resume(self, thread_id: str, answer: str) -> IntakeResult:
        """Tiếp tục graph đang dừng ở ask_user bằng câu trả lời của người dùng."""
        state = await self._graph.ainvoke(Command(resume=answer), self._config(thread_id))
        return state["result"]

    def _config(self, thread_id: str | None) -> RunnableConfig | None:
        if not self._interruptible:
            return None
        if thread_id is None:
            raise ValueError("thread_id is required when a checkpointer is configured")
        return {"configurable": {"thread_id": thread_id}}


def create_intake_agent(runtime: AgentRuntime) -> IntakeAgent:
    """Ghép intake graph với model và trace request-scoped tạo bởi create_agent_runtime()."""
    return IntakeAgent(LangChainTripProfileGenerator(runtime))


## Kết quả: trả IntakeResult đã định tuyến plan/ask_user/unsupported, không phụ thuộc SDK provider cụ thể.
