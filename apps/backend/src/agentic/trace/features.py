"""Primary feature that owns an agent run; assigned only by backend code."""

from typing import Literal, cast

TraceFeature = Literal[
    "chatbot",
    "trip_assistant",
    "trip_companion",
    "trip_profile",
    "trip_suggestions",
    "itinerary",
    "narration",
    "incident",
    "booking",
    "memory",
    "unknown",
]

TRACE_FEATURES: frozenset[str] = frozenset(
    {
        "chatbot",
        "trip_assistant",
        "trip_companion",
        "trip_profile",
        "trip_suggestions",
        "itinerary",
        "narration",
        "incident",
        "booking",
        "memory",
        "unknown",
    }
)


def safe_trace_feature(value: object) -> TraceFeature:
    return (
        cast(TraceFeature, value)
        if isinstance(value, str) and value in TRACE_FEATURES
        else "unknown"
    )
