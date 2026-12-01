"""Check observed fixture execution against emitted events, without inventing spans."""

from typing import Any

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.trace.events import TraceEvent


class ExecutionEvidence:
    def __init__(self, context: AuthenticatedRunContext) -> None:
        self.context = context
        self.events: list[TraceEvent] = []
        self.required: list[dict[str, Any]] = []
        self.kind = "tool_only"

    async def collect(self, event: TraceEvent) -> None:
        self.events.append(event)

    def require(self, event_type: str, node: str, **payload: Any) -> None:
        # Expectations come from execution boundaries, independently of the trace sink.
        self.required.append({"event_type": event_type, "node": node, **payload})

    def validate(self, actual: dict[str, Any]) -> dict[str, Any]:
        errors: list[str] = []
        context = self.context
        unsupported = context.destination_id is None and actual.get("route") == "unsupported"
        if actual.get("destination_id") != context.destination_id:
            errors.append("result_destination_mismatch")
        if context.destination_id is None and not unsupported:
            errors.append("destination_missing")
        ids = {event.event_id for event in self.events}
        if len(ids) != len(self.events):
            errors.append("duplicate_event_id")
        for index, event in enumerate(self.events):
            payload = event.payload
            if any(
                getattr(event, field) != getattr(context, field)
                for field in ("run_id", "trip_id", "user_id", "destination_id")
            ):
                errors.append(f"event_{index}:correlation_mismatch")
            if event.parent_event_id is not None and (
                event.parent_event_id not in ids or event.parent_event_id == event.event_id
            ):
                errors.append(f"event_{index}:parent_missing")
            denied = event.event_type == "guardrail" and event.payload.decision == "denied"
            if (
                event.payload.status != "success"
                and not event.payload.code
                and not (denied and event.payload.rule)
            ):
                errors.append(f"event_{index}:error_code_missing")
            if event.event_type == "tool_call":
                for field in ("tool_name", "permission", "arguments_redacted", "result_summary"):
                    if getattr(payload, field) is None:
                        errors.append(f"event_{index}:tool_{field}_missing")
            if event.event_type == "model_call":
                for field in (
                    "provider",
                    "model",
                    "model_config_version",
                    "token_source",
                    "cost_status",
                    "attempt",
                    "retry_count",
                ):
                    if getattr(payload, field) is None:
                        errors.append(f"event_{index}:model_{field}_missing")
                if payload.token_source == "provider" and (
                    payload.input_tokens is None or payload.output_tokens is None
                ):
                    errors.append(f"event_{index}:provider_usage_missing")
                if payload.token_source == "estimated":
                    errors.append(f"event_{index}:model_usage_estimated")
                if (
                    payload.input_tokens is not None
                    and payload.cached_input_tokens is not None
                    and payload.cached_input_tokens > payload.input_tokens
                ):
                    errors.append(f"event_{index}:cached_usage_exceeds_input")
                if payload.attempt is not None and payload.retry_count != payload.attempt - 1:
                    errors.append(f"event_{index}:retry_count_mismatch")
                if (
                    payload.cost_status in ("provider", "estimated")
                    and payload.api_cost_usd is None
                ):
                    errors.append(f"event_{index}:cost_missing")
        remaining = list(self.events)
        for requirement in self.required:
            match = next(
                (
                    event
                    for event in remaining
                    if all(
                        getattr(event, key, getattr(event.payload, key, None)) == value
                        for key, value in requirement.items()
                    )
                ),
                None,
            )
            if match is None:
                errors.append(f"missing_event:{requirement['event_type']}:{requirement['node']}")
            else:
                remaining.remove(match)
        workflow = self.kind == "workflow_fixture"
        if workflow and not self.required:
            errors.append("workflow_requirements_missing")
        if actual.get("execution_error") and not any(
            event.payload.status != "success" for event in self.events
        ):
            errors.append("execution_error_evidence_missing")
        return {
            "status": "incomplete" if errors else "complete" if workflow else "not_applicable",
            "errors": errors,
            "destination_status": "not_applicable" if unsupported else "required",
            "required_event_count": len(self.required),
            "observed_event_count": len(self.events),
        }

    def export(self, case_id: str, fixture_version: str) -> list[dict[str, Any]]:
        # Export structural evidence only; even allowlisted free text can contain private data.
        return [
            {
                "case_id": case_id,
                "fixture_version": fixture_version,
                "schema_version": "1.0.0",
                "synthetic": True,
                "event_id": str(event.event_id),
                "parent_event_id": str(event.parent_event_id) if event.parent_event_id else None,
                "run_id": str(event.run_id),
                "trip_id": str(event.trip_id) if event.trip_id else None,
                "destination_id": event.destination_id,
                "event_type": event.event_type,
                "node": event.node,
                "timestamp": event.timestamp.isoformat(),
                "duration_ms": event.payload.duration_ms,
                "status": event.payload.status,
                "code": event.payload.code,
            }
            for event in self.events
        ]
