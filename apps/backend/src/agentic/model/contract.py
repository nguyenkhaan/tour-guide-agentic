from typing import Any, Protocol, TypeVar

from langchain_core.runnables import Runnable
from pydantic import BaseModel

Output = TypeVar("Output", bound=BaseModel)
StructuredRunnable = Runnable[Any, dict[str, Any] | BaseModel]


class AgentModelProvider(Protocol):
    def structured(self, schema: type[Output]) -> StructuredRunnable: ...
