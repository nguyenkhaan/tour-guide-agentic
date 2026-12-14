# Khai báo giao diện model có structured output để workflow không phụ thuộc provider.
from typing import Any, Protocol, TypeVar

from langchain_core.language_models import LanguageModelInput
from langchain_core.messages import BaseMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel

Output = TypeVar("Output", bound=BaseModel)
StructuredRunnable = Runnable[Any, dict[str, Any] | BaseModel]
ChatRunnable = Runnable[LanguageModelInput, BaseMessage]


class AgentModelProvider(Protocol):
    def structured(self, schema: type[Output]) -> StructuredRunnable: ...

    def chat(self) -> ChatRunnable: ...
