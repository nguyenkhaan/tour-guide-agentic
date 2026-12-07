"""Loopback-only UC-03 HTTP test host. Never imported by production.

Production routers, JWT verification, services, graph, retrieval validation and DTOs run
unchanged with isolated PostgreSQL. Default: controlled provider transports. --live uses
configured Gemini/Qdrant/model read-only. TEST_DATABASE_URL must target the test role.
No production database fallback, corpus upload, credential output or browser API stubs.
"""

import argparse
import asyncio
import json
import logging
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from qdrant_client import models
from qdrant_client.http.exceptions import ResponseHandlingException
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.runtime.model_call import invoke_structured_model
from src.agentic.tools.retrieve_knowledge.tool import RetrieveKnowledgeTool
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.narration.graph import (
    CitationVerdict,
    NarrationClaim,
    NarrationDraft,
    NarrationGraph,
)
from src.agentic.workflows.plan_chat.contract import PlanChatDecision
from src.app import (
    auth_router,
    conversation_router,
    destinations_router,
    guide_router,
    health_router,
    narration_router,
    register_exception_handlers,
)
from src.core.setting import get_settings
from src.db import build_connect_args, get_db, normalize_database_url
from src.models.trace_events import TraceEventModel
from src.models.users import UserModel
from src.modules.auth.auth_dependency import get_auth_service
from src.modules.auth.auth_dto import AuthTokenResponse
from src.modules.narration.chat_plan_job_manager import CHAT_PLAN_JOBS
from src.modules.narration.narration_service import NARRATION_RUNS
from src.services.destination_registry import DestinationRegistry
from src.services.rag_corpus import load_corpus, split_document
from src.services.rag_embedding import GeminiEmbedder
from tests.auth_helpers import (
    SYNTHETIC_ACCESS_MATERIAL,
    SYNTHETIC_REFRESH_MATERIAL,
    make_token,
)

CASES = {
    "valid",
    "no_answer",
    "qdrant_timeout",
    "embedding_429",
    "model_429",
    "checker_failure",
    "foreign_hit",
    "foreign_citation",
}


def create_test_app(*, live=False):
    app = FastAPI(title="UC-03 isolated HTTP integration host")
    register_exception_handlers(app)
    app.include_router(health_router, prefix="/api")
    app.include_router(destinations_router, prefix="/api")
    for router in (auth_router, conversation_router, guide_router, narration_router):
        app.include_router(router)
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"http://(?:localhost|127\.0\.0\.1):\d+",
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )
    state = {
        "case": "valid",
        "embedding_queries": [],
        "qdrant_filters": [],
        "model_calls": 0,
        "model_input_contains_location": False,
        "access_log_entries": 0,
        "access_log_contains_location": False,
    }
    app.state.integration_state = state
    prefix = "uc03-e2e-" + uuid4().hex
    owners = {"traveler@example.test": prefix + "-a", "other@example.test": prefix + "-b"}
    state["owner_ids"] = tuple(owners.values())

    @asynccontextmanager
    async def lifespan(application):
        async with AsyncExitStack() as stack:
            url = get_settings().test_database_url
            if not url:
                raise RuntimeError("Set TEST_DATABASE_URL for isolated PostgreSQL tests")
            engine = create_async_engine(
                normalize_database_url(url),
                connect_args=build_connect_args(url, schema="integration_test"),
            )
            stack.push_async_callback(engine.dispose)
            async with engine.connect() as connection:
                schema, role = (
                    await connection.execute(text("SELECT current_schema(), current_user"))
                ).one()
                if schema != "integration_test" or role != "app_test_role":
                    raise RuntimeError("Refusing a database outside the isolated test role/schema")
            factory = async_sessionmaker(engine, expire_on_commit=False)

            async def cleanup_owned_rows():
                async with factory() as session:
                    await session.execute(
                        delete(UserModel).where(UserModel.user_id.in_(owners.values()))
                    )
                    await session.commit()

            stack.push_async_callback(cleanup_owned_rows)

            async def database():
                async with factory() as session:
                    yield session

            # A fixture login issues ephemeral signed JWTs; production JWT verification is retained.
            class LoginFixture:
                async def login(self, body):
                    owner = owners.get(body.email)
                    if owner is None or body.password != "synthetic-password-123":
                        raise HTTPException(401, "Authentication required")
                    return AuthTokenResponse(
                        email=body.email,
                        display_name="Synthetic traveler",
                        access_token=make_token(owner, lifetime=timedelta(minutes=15)),
                        refresh_token=make_token(owner, token_type="refresh"),
                        expires_at=datetime.now(UTC) + timedelta(minutes=15),
                    )

            application.dependency_overrides[get_db] = database
            application.dependency_overrides[get_auth_service] = LoginFixture

            settings = get_settings()
            stack.enter_context(
                patch(
                    "src.modules.auth.auth_service.get_settings",
                    return_value=replace(
                        settings,
                        access_secret=SYNTHETIC_ACCESS_MATERIAL,
                        refresh_secret=SYNTHETIC_REFRESH_MATERIAL,
                    ),
                )
            )
            stack.enter_context(
                patch(
                    "src.modules.narration.narration_service.get_sessionmaker", return_value=factory
                )
            )
            now = datetime.now(UTC)

            async def observed_model(runtime, schema, messages, **kwargs):
                values = (str(10 + 123456 / 1_000_000), str(100 + 654321 / 1_000_000))
                state["model_input_contains_location"] |= any(
                    value in str(message.content) for value in values for message in messages
                )
                return await invoke_structured_model(runtime, schema, messages, **kwargs)

            stack.enter_context(
                patch(
                    "src.agentic.workflows.narration.graph.invoke_structured_model", observed_model
                )
            )
            async with factory() as session:
                session.add_all(
                    [
                        UserModel(
                            user_id=owner,
                            email=email.replace("@", f"+{prefix}@"),
                            password_hash="synthetic-unused-password-hash-" + "0" * 32,
                            role="user",
                            status="active",
                            created_at=now,
                            updated_at=now,
                        )
                        for email, owner in owners.items()
                    ]
                )
                await session.commit()
            if not live:
                corpus = load_corpus(DestinationRegistry())
                chunks = [
                    chunk
                    for doc in corpus.documents
                    if doc.metadata.get("poi_id") == "da-lat:poi:002"
                    for chunk in split_document(doc)
                ]
                sample = next(chunk for chunk in chunks if "1938" in chunk.page_content)

                def runtime(*, context, session, trace_sink):
                    case = state["case"]

                    class ModelFixture:
                        def structured(self, schema):
                            async def invoke(messages):
                                state["model_calls"] += 1
                                data = json.loads(messages[1].content)
                                if schema is NarrationDraft and case == "model_429":
                                    raise httpx.HTTPStatusError(
                                        "synthetic rate limit",
                                        request=httpx.Request("POST", "https://example.test/model"),
                                        response=httpx.Response(429),
                                    )
                                if schema is PlanChatDecision:
                                    output = PlanChatDecision(intent="knowledge")
                                elif schema is CitationVerdict:
                                    if case == "checker_failure":
                                        raise httpx.ReadTimeout("synthetic checker failure")
                                    output = CitationVerdict(supported=[True] * len(data["claims"]))
                                else:
                                    ids = [data["evidence"][0]["chunk_id"]]
                                    if case == "foreign_citation":
                                        ids = ["nha-trang:chunk:" + str(uuid4())]
                                    sentence = (
                                        "Ga Đà Lạt hoàn thành năm 1938."
                                        if data["language"] == "vi"
                                        else "Da Lat Railway Station was completed in 1938."
                                    )
                                    output = NarrationDraft(
                                        language=data["language"],
                                        answer=[NarrationClaim(text=sentence, chunk_ids=ids)],
                                        insufficient_evidence=False,
                                    )
                                return {
                                    "parsed": output,
                                    "raw": AIMessage(content=""),
                                    "parsing_error": None,
                                }

                            return RunnableLambda(invoke)

                    return AgentRuntime(
                        context,
                        ModelFixture(),
                        TraceRecorder(context, trace_sink),
                        "test",
                        "controlled-boundary-fixture",
                    )

                @asynccontextmanager
                async def graph(runtime, destinations):
                    case = state["case"]

                    def embedding(request):
                        state["embedding_queries"].append(request.read().decode())
                        if case == "embedding_429":
                            return httpx.Response(429, headers={"Retry-After": "60"})
                        return httpx.Response(
                            200, json={"embeddings": [{"values": [1.0] + [0.0] * 767}]}
                        )

                    class QdrantFixture:
                        def query_points(self, **kwargs):
                            state["qdrant_filters"].append(
                                kwargs["query_filter"].model_dump(mode="json")
                            )
                            if case == "qdrant_timeout":
                                raise ResponseHandlingException(
                                    httpx.ReadTimeout("synthetic qdrant timeout")
                                )
                            payload = {
                                **sample.metadata,
                                "text": sample.page_content,
                                "collection_version": "test-v1",
                            }
                            if case == "foreign_hit":
                                payload["destination_id"] = "nha-trang"
                            points = (
                                []
                                if case == "no_answer"
                                else [
                                    models.ScoredPoint(
                                        id=sample.id, score=0.9, payload=payload, version=0
                                    )
                                ]
                            )
                            return SimpleNamespace(points=points)

                    with httpx.Client(transport=httpx.MockTransport(embedding)) as client:
                        tool = RetrieveKnowledgeTool(
                            destinations,
                            GeminiEmbedder(client, "synthetic-unused-credential").embed_query,
                            QdrantFixture(),
                            collection_name="test-only",
                            collection_version="test-v1",
                        )
                        yield NarrationGraph(
                            runtime, tool.bind(runtime.context.destination_id), destinations
                        )

                stack.enter_context(
                    patch(
                        "src.modules.narration.narration_service.create_agent_runtime",
                        side_effect=runtime,
                    )
                )
                stack.enter_context(
                    patch("src.modules.narration.narration_service.narration_graph", graph)
                )
            try:
                state["factory"] = factory
                yield
            finally:
                tasks = [
                    record.task
                    for record in NARRATION_RUNS.values()
                    if record.task and not record.task.done()
                ]
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                NARRATION_RUNS.clear()
                await CHAT_PLAN_JOBS.shutdown()
                CHAT_PLAN_JOBS.clear()
                application.dependency_overrides.clear()

    app.router.lifespan_context = lifespan

    @app.post("/__test__/case", include_in_schema=False)
    async def set_case(body: dict):
        if live or body.get("case") not in CASES:
            raise HTTPException(400, "Controlled cases only")
        state["case"] = body["case"]
        return {"case": state["case"]}

    @app.get("/__test__/audit", include_in_schema=False)
    async def audit():
        async with state["factory"]() as session:
            rows = (
                await session.scalars(
                    select(TraceEventModel).where(TraceEventModel.user_id.in_(owners.values()))
                )
            ).all()
        return {
            "mode": "live" if live else "controlled",
            "database": "isolated_postgresql",
            "embedding_queries": state["embedding_queries"],
            "qdrant_filters": state["qdrant_filters"],
            "model_calls": state["model_calls"],
            "model_input_contains_location": state["model_input_contains_location"],
            "access_log_entries": state["access_log_entries"],
            "access_log_contains_location": state["access_log_contains_location"],
            "trace": [
                {
                    "run_id": row.run_id,
                    "destination_id": row.destination_id,
                    "node": row.node,
                    "payload": row.payload,
                }
                for row in rows
            ],
        }

    @app.post("/__test__/shutdown", include_in_schema=False)
    async def shutdown():
        asyncio.get_running_loop().call_later(0.1, app.state.request_shutdown)
        return {"stopping": True}

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--live", action="store_true")

    args = parser.parse_args()
    application = create_test_app(live=args.live)
    server = uvicorn.Server(
        uvicorn.Config(
            application, host="127.0.0.1", port=args.port, access_log=True, log_level="critical"
        )
    )

    class AccessProbe(logging.Handler):
        def emit(self, record):
            state = application.state.integration_state
            state["access_log_entries"] += 1
            # Retain only a boolean/count, never raw request logs or coordinates.
            state["access_log_contains_location"] |= any(
                value in record.getMessage()
                for value in (str(10 + 123456 / 1_000_000), str(100 + 654321 / 1_000_000))
            )

    access_logger = logging.getLogger("uvicorn.access")
    access_logger.handlers = [AccessProbe()]
    access_logger.propagate = False
    access_logger.setLevel(logging.INFO)
    application.state.request_shutdown = lambda: setattr(server, "should_exit", True)
    server.run()
