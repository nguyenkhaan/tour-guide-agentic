# Khai báo giao diện model có structured output để workflow không phụ thuộc provider.
from typing import Any, Protocol, TypeVar

from langchain_core.runnables import Runnable
from pydantic import BaseModel

Output = TypeVar("Output", bound=BaseModel)
StructuredRunnable = Runnable[Any, dict[str, Any] | BaseModel]


class AgentModelProvider(Protocol):
    def structured(self, schema: type[Output]) -> StructuredRunnable: ...
