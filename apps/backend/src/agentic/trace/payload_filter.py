# Chỉ cho metadata trong allowlist đi vào trace, loại bỏ payload nhạy cảm.
from collections.abc import Mapping

from src.agentic.trace.events import TracePayload, TraceStatus

_RESERVED_FIELDS = frozenset({"status", "duration_ms"})
_ALLOWED_METADATA_FIELDS = frozenset(TracePayload.model_fields) - _RESERVED_FIELDS


def build_trace_payload(
    *,
    status: TraceStatus,
    duration_ms: float,
    metadata: Mapping[str, object],
) -> TracePayload:
    safe_metadata = {
        key: value for key, value in metadata.items() if key in _ALLOWED_METADATA_FIELDS
    }

    return TracePayload.model_validate(
        {
            "status": status,
            "duration_ms": max(duration_ms, 0.0),
            **safe_metadata,
        }
    )
