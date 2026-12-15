# Kiểm quyền dùng skill đã duyệt, chạy callback deterministic và ghi trace skill_call/guardrail.
from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from time import perf_counter
from typing import TypeVar
from uuid import UUID, uuid4

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.skills.contract import SkillContract
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder

Result = TypeVar("Result")
SKILL_ACTORS = frozenset({"planner", "chatbot"})


class SkillRunner:
    def __init__(
        self,
        context: AuthenticatedRunContext,
        registry: SkillRegistry,
        trace: TraceRecorder,
    ) -> None:
        self._context = context
        self._registry = registry
        self._trace = trace

    @property
    def context(self) -> AuthenticatedRunContext:
        return self._context

    def with_context(self, context: AuthenticatedRunContext) -> SkillRunner:
        """Return a per-call runner whose skill traces carry the resolved destination."""
        if context.actor != self._context.actor or context.user_id != self._context.user_id:
            raise ToolError("permission_denied", "skill_registry")
        return SkillRunner(context, self._registry, self._trace.with_context(context))

    async def require(self, name: str, *, node: str) -> SkillContract:
        """Load an allowlisted skill for this actor; every denial is recorded as a guardrail."""
        started = perf_counter()
        try:
            if self._context.actor not in SKILL_ACTORS:
                raise ToolError("permission_denied", "skill_registry")
            return self._registry.load(name)
        except ToolError as error:
            if self._context.actor not in SKILL_ACTORS:
                rule = "skill_actor_permission"
            elif error.code == "permission_denied":
                rule = "skill_allowlist"
            else:
                rule = "skill_contract"
            await self._trace.record(
                node=node,
                event_type="guardrail",
                started=started,
                status="error",
                metadata={
                    "code": error.code,
                    "retryable": error.retryable,
                    "decision": "denied",
                    "rule": rule,
                },
            )
            raise

    async def run(
        self,
        contract: SkillContract,
        operation: Callable[[UUID], Awaitable[Result]],
        *,
        node: str,
    ) -> Result:
        """Run a bounded step; the skill event keeps its start time and parents the tool events."""
        event_id = uuid4()
        started_at = datetime.now(UTC)
        started = perf_counter()
        metadata: dict[str, object] = {
            "skill_name": contract.name,
            "skill_version": contract.version,
        }
        try:
            result = await operation(event_id)
        except ToolError as error:
            await self._trace.record(
                node=node,
                event_type="skill_call",
                started=started,
                status="error",
                event_id=event_id,
                started_at=started_at,
                metadata={**metadata, "code": error.code, "retryable": error.retryable},
            )
            raise
        await self._trace.record(
            node=node,
            event_type="skill_call",
            started=started,
            status="success",
            event_id=event_id,
            started_at=started_at,
            metadata=metadata,
        )
        return result


## Kết quả: reviewer hoặc skill ngoài allowlist để lại guardrail trace; skill_call đứng trước tool con theo thời gian.
