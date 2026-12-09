"""Bounded, server-directed reads for each reviewer; no model-selected permissions."""

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from typing import Any

import httpx

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.retrieve_knowledge.tool import RetrieveKnowledgeTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.review.validation import within_verified_hours
from src.core.qdrant import get_qdrant_client
from src.core.setting import get_settings
from src.services.rag_embedding import GeminiEmbedder
from src.shared.review_dto import ReviewerName

ACTORS = {
    "local_expert": "local_reviewer",
    "budget_checker": "budget_reviewer",
    "safety_reviewer": "safety_reviewer",
}

MAX_KNOWLEDGE_CHARS = 6000
MAX_EXCERPT_CHARS = 600


def compact_knowledge(value: dict[str, Any], remaining: int) -> tuple[dict[str, Any], int]:
    """Keep bounded public excerpts and source refs; mark every omission explicitly."""
    if value.get("status") == "unavailable":
        # Keep provider/permission diagnostics in the tool trace. They are not POI evidence.
        return {"status": "unavailable", "excerpts": []}, 0
    excerpts = []
    used = 0
    for hit in value.get("hits", [])[:2]:
        text = hit["text"][: min(MAX_EXCERPT_CHARS, max(0, remaining - used))]
        if not text:
            break
        used += len(text)
        excerpts.append(
            {key: hit[key] for key in ("chunk_id", "doc_id", "section", "source_url")}
            | {"text": text, "excerpt_truncated": len(text) < len(hit["text"])}
        )
    return {
        "status": value.get("status"),
        "excerpts": excerpts,
        "evidence_omitted": len(excerpts) < len(value.get("hits", [])),
    }, used


def compact_facts(facts: dict[str, Any]) -> dict[str, Any]:
    remaining = MAX_KNOWLEDGE_CHARS
    slots = []
    for original in facts["slots"]:
        slot = dict(original)
        if "knowledge" in slot:
            knowledge = slot.pop("knowledge")
            # The model consumes supplemental public excerpts. Operational availability stays
            # in the tool trace; primary POI facts carry their own verification status.
            if knowledge.get("hits"):
                slot["knowledge"], used = compact_knowledge(knowledge, remaining)
                remaining -= used
        slots.append(slot)
    return {**facts, "slots": slots}


@asynccontextmanager
async def review_tools(*, knowledge_enabled: bool) -> AsyncIterator[AgentToolRegistry]:
    # Reuse public POI/weather/routing resources; never attach a DB session.
    from src.agentic.workflows.planning.graph import get_planner_resources

    resources = get_planner_resources()
    settings = get_settings()
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not knowledge_enabled or not key or not settings.qdrant_url or not settings.qdrant_api_key:
        yield resources.tools
        return
    try:
        client = await asyncio.to_thread(get_qdrant_client, settings)
    except (ValueError, httpx.HTTPError):
        yield resources.tools
        return
    try:
        with httpx.Client(timeout=10) as http:
            knowledge = RetrieveKnowledgeTool(
                resources.destinations,
                GeminiEmbedder(http, key).embed_query,
                client,
                collection_name=settings.qdrant_collection_name,
                collection_version=settings.qdrant_collection_version,
            )
            yield resources.tools.with_knowledge(knowledge)
    finally:
        client.close()


async def collect_facts(
    runtime: AgentRuntime,
    tools: AgentToolRegistry,
    reviewer: ReviewerName,
    itinerary: dict[str, Any],
    upstream: dict[str, Any],
) -> dict[str, Any]:
    destination = runtime.context.destination_id
    if destination != itinerary.get("destination_id"):
        raise ToolError("invalid_data", "review_facts")
    context = runtime.context.model_copy(update={"actor": ACTORS[reviewer]})
    cache: dict[str, Any] = {}

    async def read(name: str, **arguments: Any) -> dict[str, Any]:
        key = name + repr(arguments)
        if key in cache:
            return cache[key]
        try:
            output = await tools.invoke(
                name, arguments, context=context, trace=runtime.trace, node=reviewer
            )
            value = output.model_dump(mode="json")
            # Fail closed even if an injected/fake tool bypasses its own validation.
            if name == "retrieve_knowledge":
                if value["filters"]["destination_id"] != destination or any(
                    hit["destination_id"] != destination
                    or (hit.get("poi_id") not in (None, arguments.get("poi_id")))
                    for hit in value["hits"]
                ):
                    raise ToolError("invalid_data", name)
            elif value.get("destination_id") != destination:
                raise ToolError("invalid_data", name)
            for field in ("poi_id", "from_poi_id", "to_poi_id"):
                if (
                    field in arguments
                    and name != "retrieve_knowledge"
                    and value.get(field) != arguments[field]
                ):
                    raise ToolError("invalid_data", name)
            if name == "check_restricted_area" and any(
                not area["area_id"].startswith(f"{destination}:hazard:")
                for area in value["matched_areas"]
            ):
                raise ToolError("invalid_data", name)
            value.pop("route_coordinates", None)
        except ToolError as error:
            if error.code in {"invalid_data", "not_found"}:
                raise
            value = {"status": "unavailable", "value": None, "code": error.code}
        except (KeyError, TypeError, AttributeError):
            raise ToolError("invalid_data", name) from None
        cache[key] = value
        return value

    facts: dict[str, Any] = {"slots": []}
    for day in itinerary["days"]:
        previous: str | None = None
        for slot in day["slots"]:
            poi_id = slot["poi_id"]
            if slot["destination_id"] != destination or not poi_id.startswith(
                f"{destination}:poi:"
            ):
                raise ToolError("invalid_data", "review_facts")
            poi = await read("get_poi", poi_id=poi_id)
            item: dict[str, Any] = {"slot_id": slot["slot_id"], "poi_id": poi_id}
            if reviewer == "local_expert":
                item["within_verified_opening_hours"] = within_verified_hours(day, slot, poi)
                item["poi"] = {
                    key: poi.get(key)
                    for key in (
                        "name_vi",
                        "category",
                        "opening_hours",
                        "opening_hours_status",
                        "opening_hours_scope",
                        "last_entry_time",
                        "avg_visit_minutes",
                        "source_url",
                    )
                }
                item["knowledge"] = await read(
                    "retrieve_knowledge",
                    poi_id=poi_id,
                    query="Public visitor information opening hours access travel",
                )
                if previous is not None:
                    item["travel"] = await read(
                        "get_travel_time",
                        from_poi_id=previous,
                        to_poi_id=poi_id,
                        mode="walking" if slot.get("travel_mode") == "foot-walking" else "driving",
                    )
                else:
                    item["travel"] = {"status": "not_applicable", "reason": "first_stop_of_day"}
            elif reviewer == "budget_checker":
                known = slot.get("cost_vnd") is not None and slot.get("price_status") == "verified"
                item.update(
                    cost_vnd=slot.get("cost_vnd") if known else None,
                    price_status="verified" if known else "unverified",
                    ticket_price_vnd=poi.get("ticket_price_vnd"),
                    ticket_price_status=poi.get("price_status"),
                    source_url=poi.get("source_url"),
                )
            else:
                item["poi"] = {
                    key: poi.get(key)
                    for key in (
                        "name_vi",
                        "category",
                        "access_status",
                        "operating_rule_note",
                        "tags",
                        "source_url",
                    )
                }
                item["restriction"] = await read("check_restricted_area", poi_id=poi_id)
            facts["slots"].append(item)
            previous = poi_id
    if reviewer == "budget_checker":
        costs = [item["cost_vnd"] for item in facts["slots"]]
        complete = all(cost is not None for cost in costs)
        budget = upstream.get("budget")
        budget_total = budget.get("total") if isinstance(budget, dict) else None
        known_subtotal = sum(cost for cost in costs if cost is not None)
        overage_vnd = (
            known_subtotal - budget_total
            if type(budget_total) is int and known_subtotal > budget_total
            else None
        )
        facts.update(
            budget=budget,
            total_cost_vnd=sum(costs) if complete else None,
            known_subtotal_vnd=known_subtotal,
            known_overage_vnd=max(0, known_subtotal - budget_total)
            if type(budget_total) is int
            else None,
            overage_vnd=overage_vnd,
            cost_status="verified" if complete else "unverified",
            null_cost_semantics="unverified_not_zero",
        )
    elif reviewer == "safety_reviewer":
        facts["travelers"] = upstream.get("travelers", {"status": "unavailable"})
        facts["weather"] = {
            day["date"]: await read("get_weather_forecast", date=date.fromisoformat(day["date"]))
            for day in itinerary["days"]
        }
    return facts
