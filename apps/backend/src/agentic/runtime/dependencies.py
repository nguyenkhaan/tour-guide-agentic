from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.model.config import get_agent_model_config
from src.agentic.model.contract import AgentModelProvider
from src.agentic.model.factory import LangChainModelFactory
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder


@dataclass(frozen=True, slots=True)
class AgentRuntime:
    context: AuthenticatedRunContext
    model: AgentModelProvider
    trace: TraceRecorder


def create_agent_runtime(
    *,
    context: AuthenticatedRunContext,
    session: AsyncSession,
) -> AgentRuntime:
    model = LangChainModelFactory(get_agent_model_config())

    trace_sink = DatabaseTraceSink(
        session=session,
        authenticated_subject=context.user_id,
    )

    return AgentRuntime(
        context=context,
        model=model,
        trace=TraceRecorder(
            context=context,
            sink=trace_sink,
        ),
    )
