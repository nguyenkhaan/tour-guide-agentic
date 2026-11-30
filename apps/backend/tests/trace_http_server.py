"""Loopback-only trace HTTP evidence host; never imported by production.

Requires TEST_DATABASE_URL via normal app settings. Never migrates,
truncates, or falls back to DATABASE_URL. Run separately from integration suites
which reset integration_test. Synthetic events prove persistence/projection/UI,
not live provider execution.
"""

import argparse
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from time import perf_counter
from typing import Annotated
from unittest.mock import patch
from uuid import UUID, uuid4

import uvicorn
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.app import app as production_app
from src.app import register_exception_handlers
from src.core.setting import get_settings
from src.db import build_connect_args, get_db, normalize_database_url
from src.models.trip_states import TripStateModel
from src.models.users import UserModel
from src.modules.auth.auth_dependency import get_auth_service
from src.modules.auth.auth_dto import AuthTokenResponse
from src.modules.auth.auth_service import AuthService
from src.modules.trip.trip_dependency import get_trip_service
from src.modules.trip.trip_dto import TripResponse
from src.modules.trip.trip_service import TripService
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import ItineraryDTO, ValidationResult
from src.shared.trip_state_dto import TripState
from tests.auth_helpers import SYNTHETIC_AUTH_ENV, make_token


def require_test_database(schema, role):
    if schema != "integration_test" or role != "app_test_role":
        raise RuntimeError("Refusing a database outside integration_test/app_test_role")


def itinerary_state(trip_id, destination_id):
    """Small validated saved itinerary; unknown prices/routes stay unverified."""
    today = date.today()
    itinerary = ItineraryDTO.model_validate(
        {
            "trip_id": str(trip_id),
            "destination_id": destination_id,
            "days": [{"day_number": 1, "date": today, "slots": []}],
        }
    )
    validation = ValidationResult.model_validate(
        {
            "is_valid": True,
            "status": "warning",
            "violations": [],
            "summary": {
                "total_cost_vnd": 0,
                "has_incomplete_budget": True,
                "total_activity_minutes": {},
                "total_walking_distance_m": {},
                "unverified_walking_legs": 0,
            },
        }
    )
    return TripState(
        itinerary_confirmation="confirmed",
        itinerary={
            "itinerary": itinerary.model_dump(mode="json"),
            "validation": validation.model_dump(mode="json"),
            "planner_rounds": 1,
            "weather_status": {today.isoformat(): "unavailable"},
        },
    ).model_dump(mode="json")


class FailureCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    trip_id: UUID
    status: int


def create_test_app():
    application = FastAPI(title="Isolated PostgreSQL trace HTTP evidence")
    application.include_router(production_app.router)
    register_exception_handlers(application)
    application.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"http://(?:localhost|127\.0\.0\.1):\d+",
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    prefix = "trace-e2e-" + uuid4().hex
    owners = {"traveler@example.test": prefix + "-a", "other@example.test": prefix + "-b"}
    trips = [
        {
            "trip_id": str(uuid4()),
            "run_id": str(uuid4()),
            "destination_id": item.destination_id,
            "empty": empty,
        }
        for item in DestinationRegistry().catalog()
        for empty in (False, True)
    ]
    failures = {}

    @asynccontextmanager
    async def lifespan(app):
        async with AsyncExitStack() as stack:
            url = get_settings().test_database_url
            if not url:
                raise RuntimeError("Set TEST_DATABASE_URL for isolated PostgreSQL tests")
            connect_args = build_connect_args(url, schema="integration_test")
            # Missing test tables must fail rather than resolve a public table.
            connect_args["server_settings"] = {"search_path": "integration_test,extensions"}
            engine = create_async_engine(
                normalize_database_url(url),
                connect_args=connect_args,
                hide_parameters=True,
            )
            stack.push_async_callback(engine.dispose)
            async with engine.connect() as connection:
                require_test_database(
                    *(await connection.execute(text("SELECT current_schema(), current_user"))).one()
                )
            factory = async_sessionmaker(engine, expire_on_commit=False)

            async def cleanup():
                async with factory() as session:
                    await session.execute(
                        delete(UserModel).where(UserModel.user_id.in_(owners.values()))
                    )
                    await session.commit()

            stack.push_async_callback(cleanup)

            async def database():
                async with factory() as session:
                    yield session

            class LoginFixture(AuthService):
                async def login(self, body):
                    owner = owners.get(body.email)
                    if owner is None or body.password != "synthetic-password-123":
                        raise HTTPException(401, "Authentication required")
                    return AuthTokenResponse(
                        email=body.email,
                        display_name="Synthetic traveler",
                        access_token=make_token(owner),
                        refresh_token=make_token(owner, token_type="refresh"),
                        expires_at=datetime.now(UTC) + timedelta(minutes=5),
                    )

            class FailureBoundary(TripService):
                async def get_trace_summary(self, user_id, **kwargs):
                    key = str(kwargs.get("trip_id"))
                    failure = failures.get(key)
                    if failure:
                        failure[1] -= 1
                        if failure[1] == 0:
                            failures.pop(key)
                        raise HTTPException(failure[0], "Synthetic service boundary failure")
                    return await super().get_trace_summary(user_id, **kwargs)

            def trip_service(session: Annotated[AsyncSession, Depends(get_db)]):
                return FailureBoundary(session)

            def auth_service(session: Annotated[AsyncSession, Depends(get_db)]):
                return LoginFixture(session)

            app.dependency_overrides[get_db] = database
            app.dependency_overrides[get_auth_service] = auth_service
            app.dependency_overrides[get_trip_service] = trip_service
            stack.enter_context(patch.dict("os.environ", SYNTHETIC_AUTH_ENV))
            now = datetime.now(UTC)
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
                await session.flush()
                for item in trips:
                    trip_id = UUID(item["trip_id"])
                    trip = TripStateModel(
                        trip_id=trip_id,
                        user_id=owners["traveler@example.test"],
                        destination_id=item["destination_id"],
                        title="Synthetic trace evidence",
                        status="planned",
                        version=1,
                        start_date=date.today(),
                        end_date=date.today(),
                        state_json=itinerary_state(trip_id, item["destination_id"]),
                        created_at=now,
                        updated_at=now,
                        expires_at=now + timedelta(days=1),
                    )
                    session.add(trip)
                    await session.flush()
                    assert TripResponse.model_validate(trip).itinerary is not None
                    if item["empty"]:
                        continue
                    context = AuthenticatedRunContext(
                        user_id=trip.user_id,
                        trip_id=trip_id,
                        run_id=UUID(item["run_id"]),
                        destination_id=item["destination_id"],
                    )
                    recorder = TraceRecorder(context, DatabaseTraceSink(session, trip.user_id))
                    events = [
                        (
                            "draft_itinerary",
                            "model_call",
                            "error",
                            {
                                "code": "timeout",
                                "attempt": 1,
                                "retry_count": 0,
                                "cost_status": "unavailable",
                            },
                        ),
                        (
                            "draft_itinerary",
                            "model_call",
                            "success",
                            {
                                "attempt": 2,
                                "retry_count": 1,
                                "input_tokens": 42,
                                "cached_input_tokens": 7,
                                "output_tokens": 12,
                                "token_source": "provider",
                                "cost_status": "unavailable",
                            },
                        ),
                        (
                            "gather_facts",
                            "tool_call",
                            "success",
                            {
                                "tool_name": "get_weather_forecast",
                                "data_status": "cached",
                                "cache_at": now,
                                "fallback_used": True,
                            },
                        ),
                        (
                            "safety_reviewer",
                            "review_finding",
                            "success",
                            {
                                "round": 1,
                                "decision": "request_changes",
                                "rule": "travel_time_unverified",
                            },
                        ),
                        ("validate_draft", "validator_run", "success", {"decision": "warning"}),
                    ]
                    for node, kind, status, metadata in events:
                        await recorder.record(
                            node=node,
                            event_type=kind,
                            status=status,
                            started=perf_counter(),
                            metadata=metadata,
                        )
                await session.commit()
            try:
                yield
            finally:
                app.dependency_overrides.clear()

    application.router.lifespan_context = lifespan

    @application.get("/__test__/fixtures", include_in_schema=False)
    async def fixtures():
        return {"database": "isolated_postgresql", "events": "synthetic_recorded", "trips": trips}

    @application.post("/__test__/failure", include_in_schema=False)
    async def failure(body: FailureCase):
        if str(body.trip_id) not in {item["trip_id"] for item in trips} or body.status not in (
            401,
            503,
        ):
            raise HTTPException(422, "Unknown synthetic trip or failure")
        failures[str(body.trip_id)] = [body.status, 2 if body.status == 401 else 1]
        return {"armed": True}

    @application.post("/__test__/shutdown", include_in_schema=False)
    async def shutdown():
        asyncio.get_running_loop().call_later(0.1, application.state.request_shutdown)
        return {"stopping": True}

    return application


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    application = create_test_app()
    server = uvicorn.Server(
        uvicorn.Config(
            application,
            host="127.0.0.1",
            port=args.port,
            access_log=False,
            log_level="critical",
        )
    )
    application.state.request_shutdown = lambda: setattr(server, "should_exit", True)
    server.run()
