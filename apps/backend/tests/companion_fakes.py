"""Test doubles shared by the trip companion tests (D-27)."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from langchain_core.messages import BaseMessage

from src.agentic.model.token_counter import TokenCount
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.context_budget import ContextBudget


class _ScriptedStructured:
    def __init__(self, model: "ScriptedModel") -> None:
        self._model = model

    async def ainvoke(self, messages: list[BaseMessage]) -> Any:
        self._model.calls.append(messages)
        if not self._model.outputs:
            raise AssertionError("ScriptedModel ran out of outputs")
        item = self._model.outputs.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@dataclass
class ScriptedModel:
    """Returns queued outputs (BaseModel, dict or Exception) one call at a time."""

    outputs: list[Any] = field(default_factory=list)
    calls: list[list[BaseMessage]] = field(default_factory=list)

    def structured(self, schema: type) -> _ScriptedStructured:
        return _ScriptedStructured(self)


class _NullTrace:
    async def record(self, **_: Any) -> None:
        return None


@dataclass
class FakeRuntime:
    model: ScriptedModel
    context: AuthenticatedRunContext = field(
        default_factory=lambda: AuthenticatedRunContext(
            user_id="user-a", trip_id=uuid4(), destination_id="da-lat", actor="trip_companion"
        )
    )
    trace: _NullTrace = field(default_factory=_NullTrace)
    model_provider: str = "fake"
    model_name: str = "fake-model"


class FixedCounter:
    def __init__(self, tokens: int) -> None:
        self.tokens = tokens

    async def count(self, messages: Sequence[BaseMessage]) -> TokenCount:
        return TokenCount(tokens=self.tokens, source="estimated")


def budget(threshold: int = 1000) -> ContextBudget:
    return ContextBudget(
        context_window_tokens=threshold * 4,
        effective_prompt_budget=threshold * 2,
        compaction_threshold=threshold,
        output_reserve_tokens=2000,
    )


class StageLog:
    def __init__(self) -> None:
        self.items: list[tuple[str, str | None]] = []

    async def __call__(self, stage: str, label: str | None) -> None:
        self.items.append((stage, label))

    @property
    def stages(self) -> list[str]:
        return [stage for stage, _ in self.items]
