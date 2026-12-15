import asyncio
import logging
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.core.setting import get_settings
from src.modules.assistant_chat.assistant_chat_router import router as assistant_chat_router
from src.modules.auth.auth_router import router as auth_router
from src.modules.booking.booking_router import router as booking_router
from src.modules.community.community_router import router as community_router
from src.modules.conversation.conversation_router import router as conversation_router
from src.modules.conversation.conversation_router import trip_router as trip_assistant_router
from src.modules.guide.destination_router import router as destinations_router
from src.modules.guide.guide_router import router as guide_router
from src.modules.health.health_router import router as health_router
from src.modules.media.media_router import router as media_router
from src.modules.memory.memory_router import router as memory_router
from src.modules.memory_proposal.memory_proposal_router import router as memory_proposal_router
from src.modules.mocks.mock_router import router as mock_router
from src.modules.narration.chat_plan_job_manager import CHAT_PLAN_JOBS
from src.modules.narration.narration_router import router as narration_router
from src.modules.operations.operations_router import router as operations_router
from src.modules.operations.operations_service import recover_interrupted_eval_runs
from src.modules.profile.profile_router import router as profile_router
from src.modules.trip.trip_router import router as trip_router
from src.modules.trip_companion.companion_router import trip_companion_router
from src.modules.trip_profile.trip_profile_router import router as trip_profile_router

# Supabase down or unreachable: answer 503 and never fall back to a local database.
DATABASE_UNAVAILABLE_ERRORS: tuple[type[Exception], ...] = (
    OperationalError,
    InterfaceError,
    ConnectionError,
    TimeoutError,
    socket.gaierror,
)


def error_payload(request: Request, detail: str) -> dict[str, str]:
    """D-17 error envelope shared by every HTTP error."""
    return {
        "path": request.url.path,
        "timestamp": datetime.now(UTC).isoformat(),
        "detail": detail,
    }


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Services raise fastapi.HTTPException(status_code, detail="...") directly.
    assert isinstance(exc, StarletteHTTPException)
    detail = exc.detail if isinstance(exc.detail, str) else "Request rejected"
    return JSONResponse(
        status_code=exc.status_code,
        content=error_payload(request, detail),
        headers=exc.headers,
    )


async def validation_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=422, content=error_payload(request, "Invalid request"))


async def database_unavailable_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content=error_payload(request, "Database service is unavailable"),
    )


async def unexpected_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Internal exception details belong in server logs, never in the mobile response.
    return JSONResponse(
        status_code=500,
        content=error_payload(request, "The server could not complete the request"),
    )


def register_exception_handlers(application: FastAPI) -> None:
    application.add_exception_handler(StarletteHTTPException, http_exception_handler)
    application.add_exception_handler(RequestValidationError, validation_exception_handler)
    for error_type in DATABASE_UNAVAILABLE_ERRORS:
        application.add_exception_handler(error_type, database_unavailable_handler)
    application.add_exception_handler(Exception, unexpected_exception_handler)


settings = get_settings()


logger = logging.getLogger(__name__)

_EVAL_RECOVERY_TIMEOUT_SECONDS = 10.0


async def _recover_eval_runs() -> None:
    """Close eval runs whose worker died with the previous process.

    Runs before the app serves requests, so it can never close a run this
    process starts. A database outage must not block startup.
    """
    try:
        recovered = await asyncio.wait_for(
            recover_interrupted_eval_runs(), timeout=_EVAL_RECOVERY_TIMEOUT_SECONDS
        )
    except Exception:
        logger.warning("Eval run recovery skipped", exc_info=True)
        return
    if recovered:
        logger.info("Closed %d eval run(s) interrupted by a restart", len(recovered))


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    await _recover_eval_runs()
    CHAT_PLAN_JOBS.open_admission()
    try:
        yield
    finally:
        await CHAT_PLAN_JOBS.shutdown()


app = FastAPI(title="Tour Guide Agent API", version="0.1.0", lifespan=lifespan)
register_exception_handlers(app)


app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_allowed_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)

app.include_router(health_router, prefix="/api")
app.include_router(destinations_router, prefix="/api")
app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(memory_proposal_router)
app.include_router(memory_router)
app.include_router(conversation_router)
app.include_router(assistant_chat_router)
app.include_router(trip_assistant_router)
app.include_router(trip_companion_router)
app.include_router(media_router)
app.include_router(mock_router)
app.include_router(trip_profile_router)
app.include_router(trip_router)
app.include_router(booking_router)
app.include_router(narration_router)
app.include_router(guide_router)
app.include_router(community_router)
app.include_router(operations_router)
