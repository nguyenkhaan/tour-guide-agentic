"""Loopback-only release UI host: real routes/PostgreSQL, controlled provider boundaries."""

import argparse
import asyncio
import hashlib
import json
import os
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import uvicorn
from fastapi import HTTPException
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import StructuredTool
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.retrieve_knowledge.contract import (
    KnowledgeFilters,
    KnowledgeHit,
    RetrieveKnowledgeArguments,
    RetrieveKnowledgeOutput,
)
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.narration.graph import (
    CitationVerdict,
    NarrationClaim,
    NarrationDraft,
    NarrationGraph,
)
from src.agentic.workflows.plan_chat.contract import PlanChatDecision
from src.agentic.workflows.planning.contract import PlannerDraft
from src.agentic.workflows.planning.graph import get_planner_resources
from src.app import (
    booking_router,
    memory_proposal_router,
    memory_router,
    profile_router,
    trip_assistant_router,
    trip_companion_router,
    trip_profile_router,
    trip_router,
)
from src.db import get_db
from src.models.memory_items import MemoryItemModel
from src.models.trip_states import TripStateModel
from src.modules.booking.booking_service import BookingService
from src.modules.mocks.mock_booking import mock_booking_gateway
from src.modules.trip.trip_planning_service import _DEFAULT_RUN_STORE
from src.modules.trip_companion import companion_runs
from src.services.destination_registry import DestinationRegistry
from src.services.itinerary_validator import is_within_opening_hours
from src.services.rag_corpus import load_corpus, split_document
from src.shared.trip_profile_dto import LodgingPreference
from tests.integration.test_rc_linked_api import ControlledPlanningModel
from tests.integration.test_release_application_api import (
    ControlledCompanionModel,
    controlled_companion_graph,
)
from tests.integration.test_trip_profile_api import DemoWeatherHttp, extraction_for, fake_runtime
from tests.narration_http_server import create_test_app
from tests.test_incident_service import planner
from tests.test_planner_graph import _draft, _stop


def create_release_test_app():
    app = create_test_app()
    for router in (
        profile_router,
        trip_profile_router,
        trip_router,
        trip_assistant_router,
        trip_companion_router,
        memory_router,
        memory_proposal_router,
        booking_router,
    ):
        app.include_router(router)
    base_lifespan = app.router.lifespan_context
    state = app.state.integration_state
    state["release_case"] = "valid"
    trip_day = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date() + timedelta(days=2)

    @asynccontextmanager
    async def lifespan(application):
        async with base_lifespan(application), AsyncExitStack() as stack:
            database = application.dependency_overrides[get_db]

            async def isolated_database():
                if state["release_case"] == "database_unavailable":
                    raise OperationalError("synthetic database failure", {}, Exception("synthetic"))
                async for session in database():
                    yield session

            application.dependency_overrides[get_db] = isolated_database

            def intake_runtime(**kwargs):
                city = kwargs["context"].destination_id
                extraction = extraction_for("plan", city).model_copy(
                    update={
                        "start_date": trip_day,
                        "end_date": trip_day,
                        "transport": "car",
                        "lodging": LodgingPreference(mode="none"),
                        "preferred_poi_ids": [f"{city}:poi:001"],
                    }
                )
                return fake_runtime(extraction)(**kwargs)

            def planning_runtime(**kwargs):
                model = ControlledPlanningModel(kwargs["context"].destination_id)
                if state["release_case"] == "model_timeout":

                    async def timeout(_messages):
                        raise ToolError("timeout", "model", retryable=True)

                    model.structured = lambda schema: RunnableLambda(timeout)
                elif state["release_case"] == "routing_unavailable":
                    structured = model.structured

                    async def two_stops(messages):
                        facts = json.loads(messages[1].content)
                        city = kwargs["context"].destination_id
                        candidate = next(
                            item
                            for item in facts["candidates"]
                            if item["poi_id"] != f"{city}:poi:001"
                            and item["category"] != "accommodation"
                            and item.get("opening_hours")
                            and is_within_opening_hours(
                                item["opening_hours"], trip_day, time(11), time(12, 30)
                            )
                        )
                        return _draft(
                            [
                                _stop(f"{city}:poi:001", (9, 0), (10, 30)),
                                _stop(candidate["poi_id"], (11, 0), (12, 30)),
                            ]
                        )

                    model.structured = lambda schema: (
                        RunnableLambda(two_stops) if schema is PlannerDraft else structured(schema)
                    )
                return model.runtime(**kwargs)

            def companion_runtime(**kwargs):
                model = ControlledCompanionModel()
                model.case = state["release_case"]
                return model.runtime(**kwargs)

            weather = DemoWeatherHttp()

            async def provider_request(_self, method, url, *, source, **kwargs):
                if source == "open-meteo" and state["release_case"] != "weather_unavailable":
                    return await weather.request(method, url, source=source, **kwargs)
                raise ToolError("unavailable", source, retryable=True)

            def incident_runtime(**kwargs):
                city = kwargs["context"].destination_id
                agent = planner(
                    kwargs["context"],
                    _draft([_stop(f"{city}:poi:002", (9, 0), (10, 30))]),
                    kwargs["trace_sink"],
                )

                async def replacement(messages):
                    facts = json.loads(messages[1].content)
                    for hour in (9, 11, 14):
                        for candidate in facts["candidates"]:
                            if candidate["category"] == "accommodation":
                                continue
                            opening_hours = candidate.get("opening_hours")
                            if opening_hours and is_within_opening_hours(
                                opening_hours, trip_day, time(hour), time(hour + 1, 30)
                            ):
                                return _draft(
                                    [_stop(candidate["poi_id"], (hour, 0), (hour + 1, 30))]
                                )
                    raise AssertionError("Controlled corpus has no eligible incident replacement")

                agent._runtime.model.structured = lambda schema: RunnableLambda(replacement)
                return agent

            corpus = load_corpus(DestinationRegistry())
            samples = [chunk for document in corpus.documents for chunk in split_document(document)]

            class NarrationModel:
                def structured(self, schema):
                    async def invoke(messages):
                        data = json.loads(messages[1].content)
                        if schema is PlanChatDecision:
                            parsed = PlanChatDecision(intent="knowledge")
                        elif schema is CitationVerdict:
                            parsed = CitationVerdict(supported=[True] * len(data["claims"]))
                        else:
                            parsed = NarrationDraft(
                                language=data["language"],
                                answer=[
                                    NarrationClaim(
                                        text=data["evidence"][0]["text"][:180],
                                        chunk_ids=[data["evidence"][0]["chunk_id"]],
                                    )
                                ],
                                insufficient_evidence=False,
                            )
                        return {
                            "raw": AIMessage(content=""),
                            "parsed": parsed,
                            "parsing_error": None,
                        }

                    return RunnableLambda(invoke)

            def narration_runtime(*, context, session, trace_sink):
                return AgentRuntime(
                    context,
                    NarrationModel(),
                    TraceRecorder(context, trace_sink),
                    "test",
                    "controlled-release",
                )

            @asynccontextmanager
            async def narration_graph(runtime, destinations):
                city = runtime.context.destination_id

                async def retrieve(query, poi_id=None):
                    language = "en" if query.startswith("Tell me") else "vi"
                    sample = next(
                        chunk
                        for chunk in samples
                        if chunk.metadata["destination_id"] == city
                        and chunk.metadata["lang"] == language
                        and (poi_id is None or chunk.metadata.get("poi_id") == poi_id)
                    )
                    hit = KnowledgeHit.model_validate(
                        {
                            **{
                                key: value
                                for key, value in sample.metadata.items()
                                if key in KnowledgeHit.model_fields
                            },
                            "text": sample.page_content,
                            "collection_version": "controlled-release",
                            "score": 0.9,
                        }
                    )
                    return RetrieveKnowledgeOutput(
                        filters=KnowledgeFilters(destination_id=city, poi_id=poi_id),
                        status="ok",
                        retryable=False,
                        hits=(hit,),
                    )

                tool = StructuredTool.from_function(
                    coroutine=retrieve,
                    name="retrieve_knowledge",
                    description="Controlled licensed corpus retrieval",
                    args_schema=RetrieveKnowledgeArguments,
                )
                yield NarrationGraph(runtime, tool, destinations)

            for target, replacement in (
                (
                    "src.modules.trip_profile.trip_profile_service.create_agent_runtime",
                    intake_runtime,
                ),
                ("src.modules.trip.trip_planning_service.create_agent_runtime", planning_runtime),
                ("src.modules.trip.incident_service.create_agent_runtime", incident_runtime),
                ("src.modules.trip.incident_service.create_planner_agent", lambda runtime: runtime),
                (
                    "src.modules.trip.trip_planning_service.get_sessionmaker",
                    lambda: state["factory"],
                ),
                ("src.modules.narration.narration_service.create_agent_runtime", narration_runtime),
                ("src.modules.narration.narration_service.narration_graph", narration_graph),
                (
                    "src.modules.trip_companion.companion_service.get_sessionmaker",
                    lambda: state["factory"],
                ),
                (
                    "src.modules.trip_companion.companion_service.create_agent_runtime",
                    companion_runtime,
                ),
                (
                    "src.modules.trip_companion.companion_service.companion_graph",
                    controlled_companion_graph,
                ),
            ):
                stack.enter_context(patch(target, replacement))
            stack.enter_context(patch.object(ProviderHttpClient, "request", provider_request))
            original_matrix = TravelTimeTool._matrix_entry
            stack.enter_context(
                patch.object(
                    TravelTimeTool,
                    "_matrix_entry",
                    lambda tool, request, now: (
                        None
                        if state["release_case"] == "routing_unavailable"
                        else original_matrix(tool, request, now)
                    ),
                )
            )
            stack.enter_context(patch.dict(os.environ, {"GEMINI_API_KEY": ""}))
            original_search = mock_booking_gateway.search_availability
            original_confirm = BookingService.confirm_booking

            def booking_search(destination_id):
                if state["release_case"] == "booking_unavailable":
                    raise ToolError("unavailable", "mock_booking", retryable=True)
                return original_search(destination_id)

            async def booking_confirm(service, *args, **kwargs):
                result = await original_confirm(service, *args, **kwargs)
                if state["release_case"] == "booking_lost_response":
                    state["release_case"] = "valid"
                    raise HTTPException(503, "Synthetic response lost after commit")
                return result

            stack.enter_context(
                patch.object(mock_booking_gateway, "search_availability", booking_search)
            )
            stack.enter_context(patch.object(BookingService, "confirm_booking", booking_confirm))
            try:
                yield
            finally:
                owned = [
                    record
                    for record in _DEFAULT_RUN_STORE._runs.values()
                    if record.user_id in state["owner_ids"]
                ]
                tasks = [record.task for record in owned if record.task and not record.task.done()]
                companion_owned = [
                    record
                    for record in companion_runs.COMPANION_RUNS.values()
                    if record.owner in state["owner_ids"]
                ]
                tasks.extend(
                    record.task
                    for record in companion_owned
                    if record.task and not record.task.done()
                )
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                for record in owned:
                    _DEFAULT_RUN_STORE._runs.pop(record.run_id, None)
                for record in companion_owned:
                    companion_runs.COMPANION_RUNS.pop(record.response.run_id, None)

    app.router.lifespan_context = lifespan

    @app.post("/__test__/release-case", include_in_schema=False)
    async def set_release_case(body: dict):
        if body.get("case") not in {
            "valid",
            "model_timeout",
            "companion_wait",
            "companion_timeout",
            "database_unavailable",
            "weather_unavailable",
            "routing_unavailable",
            "booking_unavailable",
            "booking_price_increased",
            "booking_lost_response",
        }:
            raise HTTPException(400, "Unknown controlled release case")
        state["release_case"] = body["case"]
        for destination in DestinationRegistry().catalog():
            mock_booking_gateway.set_price(
                destination.destination_id,
                950_000 if state["release_case"] == "booking_price_increased" else 900_000,
            )
        if state["release_case"] in {"weather_unavailable", "routing_unavailable"}:
            get_planner_resources.cache_clear()
        return {"case": state["release_case"]}

    @app.get("/__test__/release-info", include_in_schema=False)
    async def release_info():
        return {
            "trip_date": trip_day.isoformat(),
            "database": "isolated_postgresql",
            "providers": "controlled",
        }

    @app.get("/__test__/release-state", include_in_schema=False)
    async def release_state():
        async with state["factory"]() as session:
            trips = (
                await session.scalars(
                    select(TripStateModel).where(TripStateModel.user_id.in_(state["owner_ids"]))
                )
            ).all()
            memory_count = await session.scalar(
                select(func.count())
                .select_from(MemoryItemModel)
                .where(MemoryItemModel.user_id.in_(state["owner_ids"]))
            )
        return {
            "memory_count": memory_count,
            "booking_count": sum(len(trip.state_json.get("bookings", [])) for trip in trips),
            "hold_count": sum(len(trip.state_json.get("booking_holds", [])) for trip in trips),
            "confirmed_count": sum(
                item.get("status") == "confirmed"
                for trip in trips
                for item in trip.state_json.get("bookings", [])
            ),
            "trips": [
                {
                    "trip_id": str(trip.trip_id),
                    "destination_id": trip.destination_id,
                    "version": trip.version,
                    "pending_decision": bool(trip.state_json.get("pending_decision")),
                    "has_itinerary": bool(trip.state_json.get("itinerary")),
                    "state_sha256": hashlib.sha256(
                        json.dumps(trip.state_json, sort_keys=True).encode()
                    ).hexdigest(),
                }
                for trip in trips
            ],
        }

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    application = create_release_test_app()
    server = uvicorn.Server(
        uvicorn.Config(
            application, host="127.0.0.1", port=args.port, access_log=False, log_level="critical"
        )
    )
    application.state.request_shutdown = lambda: setattr(server, "should_exit", True)
    server.run()
