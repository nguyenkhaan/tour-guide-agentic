# Ghép model và trace thành runtime theo từng request mà không cache session hoặc identity.
from dataclasses import dataclass, replace
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.model.config import AgentModelConfig, get_agent_model_config
from src.agentic.model.contract import AgentModelProvider
from src.agentic.model.factory import LangChainModelFactory
from src.agentic.model.token_counter import TokenCounter
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.context_budget import ContextBudget, build_context_budget
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder, TraceSink


@dataclass(frozen=True, slots=True)
class AgentRuntime:
    context: AuthenticatedRunContext
    model: AgentModelProvider
    trace: TraceRecorder
    model_provider: str
    model_name: str


@dataclass(frozen=True, slots=True)
class PromptBudget:
    """D-13 budget and token counter for the same model config that answers the call."""

    model_config: AgentModelConfig
    budget: ContextBudget
    counter: TokenCounter


def agent_model_config(purpose: Literal["default", "planning"] = "default") -> AgentModelConfig:
    model_config = get_agent_model_config()
    if purpose == "planning":
        # A multi-day itinerary is larger than a short chat response. Leave every
        # other workflow's configured limits untouched and never reduce a larger budget.
        model_config = replace(
            model_config,
            timeout_ms=max(model_config.timeout_ms, 60_000),
            max_output_tokens=max(model_config.max_output_tokens, 4096),
        )
    return model_config


def create_planning_prompt_budget() -> PromptBudget:
    """Raises ValueError when the model or AGENT_CONTEXT_WINDOW_TOKENS is not configured."""
    model_config = agent_model_config("planning")
    return PromptBudget(
        model_config=model_config,
        budget=build_context_budget(model_config),
        counter=LangChainModelFactory(model_config).token_counter(),
    )


def create_agent_runtime(
    *,
    context: AuthenticatedRunContext,
    session: AsyncSession,
    trace_sink: TraceSink | None = None,
    purpose: Literal["default", "planning"] = "default",
) -> AgentRuntime:
    model_config = agent_model_config(purpose)
    model = LangChainModelFactory(model_config)

    if trace_sink is None:
        trace_sink = DatabaseTraceSink(
            session=session,
            authenticated_subject=context.user_id,
        )

    return AgentRuntime(
        context=context,
        model=model,
        model_provider=model_config.provider,
        model_name=model_config.model,
        trace=TraceRecorder(
            context=context,
            sink=trace_sink,
        ),
    )


## Kết quả: trả AgentRuntime request-scoped chứa metadata model an toàn và không chứa API key công khai.
