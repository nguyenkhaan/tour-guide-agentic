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
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    async def record(self, **event: Any) -> None:
        self.events.append(event)

    def with_context(self, _context: AuthenticatedRunContext) -> "_NullTrace":
        return self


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


class LengthCounter:
    """One token per character of message content."""

    async def count(self, messages: Sequence[BaseMessage]) -> TokenCount:
        return TokenCount(
            tokens=sum(len(str(message.content)) for message in messages), source="estimated"
        )


class SequenceCounter:
    def __init__(self, *tokens: int) -> None:
        self.tokens = list(tokens)

    async def count(self, messages: Sequence[BaseMessage]) -> TokenCount:
        value = self.tokens.pop(0) if len(self.tokens) > 1 else self.tokens[0]
        return TokenCount(tokens=value, source="estimated")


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


# ---- in-memory database for TripCompanionService --------------------------------------
import operator as _op  # noqa: E402
from collections.abc import AsyncIterator  # noqa: E402
from contextlib import asynccontextmanager  # noqa: E402

from sqlalchemy.sql import operators as _sql_ops  # noqa: E402
from sqlalchemy.sql.elements import (  # noqa: E402
    BinaryExpression,
    BooleanClauseList,
    Grouping,
    UnaryExpression,
)

_COMPARE = {
    _op.eq: _op.eq,
    _op.ne: _op.ne,
    _op.lt: _op.lt,
    _op.gt: _op.gt,
    _sql_ops.is_: lambda a, b: a is b,
    _sql_ops.is_not: lambda a, b: a is not b,
}


def _value(node: Any) -> Any:
    return getattr(node, "value", None)


def _matches(clause: Any, row: Any) -> bool:
    if clause is None:
        return True
    if isinstance(clause, Grouping):
        return _matches(clause.element, row)
    if isinstance(clause, BooleanClauseList):
        results = [_matches(item, row) for item in clause.clauses]
        return all(results) if clause.operator is _op.and_ else any(results)
    if isinstance(clause, BinaryExpression):
        compare = _COMPARE.get(clause.operator)
        if compare is None:
            # Server-side expressions such as expires_at > now() are always true here.
            return True
        return bool(compare(getattr(row, clause.left.key), _value(clause.right)))
    raise NotImplementedError(type(clause))


class _Rows:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalars(self) -> "_Rows":
        return self

    def all(self) -> list[Any]:
        return list(self._rows)


class CompanionFakeDb:
    """Single shared store; commit/rollback are counted, rows are mutated in place."""

    def __init__(self) -> None:
        self.tables: dict[str, list[Any]] = {
            "agent_sessions": [],
            "messages": [],
            "trip_states": [],
            "trip_alerts": [],
            "trace_events": [],
        }
        self.commits = 0
        self.rollbacks = 0
        self.commit_gate: Any = None

    async def execute(self, statement: Any) -> _Rows:
        table = statement.get_final_froms()[0].name
        rows = [row for row in self.tables[table] if _matches(statement.whereclause, row)]
        for clause in reversed(getattr(statement, "_order_by_clauses", ())):
            if isinstance(clause, UnaryExpression):
                rows.sort(
                    key=lambda row, key=clause.element.key: getattr(row, key),
                    reverse=clause.modifier is _sql_ops.desc_op,
                )
        limit = getattr(statement, "_limit", None)
        return _Rows(rows[:limit] if limit is not None else rows)

    def add(self, row: Any) -> None:
        self.tables[row.__tablename__].append(row)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        if self.commit_gate is not None:
            await self.commit_gate.wait()
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1

    def rows(self, table: str) -> list[Any]:
        return self.tables[table]


def session_factory(db: CompanionFakeDb) -> Any:
    @asynccontextmanager
    async def factory() -> AsyncIterator[CompanionFakeDb]:
        yield db

    return factory
