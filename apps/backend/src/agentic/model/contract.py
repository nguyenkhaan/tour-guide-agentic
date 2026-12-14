# Khai báo giao diện model có structured output để workflow không phụ thuộc provider.
from collections.abc import Sequence
from typing import Any, Protocol, TypeVar, runtime_checkable

from langchain_core.messages import AIMessage
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from pydantic import BaseModel

Output = TypeVar("Output", bound=BaseModel)
StructuredRunnable = Runnable[Any, dict[str, Any] | BaseModel]


class AgentModelProvider(Protocol):
    def structured(self, schema: type[Output]) -> StructuredRunnable: ...


@runtime_checkable
class ToolCallingModelProvider(Protocol):
    def bind_tools(
        self, tools: Sequence[BaseTool | dict[str, Any]], *, tool_choice: str | None = None
    ) -> Runnable[Any, AIMessage]: ...
