import json
from typing import Any

from src.agentic.tools.get_trip_context.contract import TripContextOutput
from src.agentic.tools.retrieve_knowledge.contract import KnowledgeHit


def trip_context_payload(context: TripContextOutput) -> dict[str, Any]:
    """Serialize only server-owned, user-safe trip facts for the model prompt."""

    return {
        "destination_id": context.destination_id,
        "profile": context.profile.model_dump(mode="json"),
        "itinerary": context.itinerary.model_dump(mode="json") if context.itinerary else None,
        "validation": context.validation.model_dump(mode="json") if context.validation else None,
        "itinerary_confirmation": context.itinerary_confirmation,
        "completed_slot_ids": list(context.completed_slot_ids),
    }


def evidence_payload(
    context: TripContextOutput,
    hits: tuple[KnowledgeHit, ...],
    alerts: tuple[dict[str, Any], ...] = (),
) -> list[dict[str, Any]]:
    context_payload = trip_context_payload(context)
    context_payload["alerts"] = list(alerts)
    evidence: list[dict[str, Any]] = [
        {
            "evidence_id": "trip_context",
            "source_type": "trip_context",
            "section": "saved_trip_context",
            "text": json.dumps(context_payload, ensure_ascii=False),
        }
    ]
    evidence.extend(
        {
            "evidence_id": hit.chunk_id,
            "source_type": "knowledge",
            "section": hit.section,
            "title": hit.title,
            "text": hit.text,
            "source_url": str(hit.source_url),
        }
        for hit in hits
    )
    return evidence
