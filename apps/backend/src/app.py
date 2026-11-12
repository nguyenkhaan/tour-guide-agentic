import socket
from datetime import UTC, datetime
from uuid import UUID

import jwt
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from jwt import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.exc import InterfaceError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.api.routes.destinations import router as destinations_router
from src.api.routes.health import router as health_router
from src.core.setting import get_settings
from src.db import get_engine
from src.models.user_sessions import UserSessionModel
from src.models.users import UserModel
from src.modules.auth.auth_router import router as auth_router
from src.modules.auth.auth_service import get_authenticated_subject
from src.modules.community.community_router import router as community_router
from src.modules.conversation.conversation_router import router as conversation_router
from src.modules.media.media_router import router as media_router
from src.modules.mocks.mock_router import router as mock_router
from src.modules.operations.operations_router import router as operations_router
from src.modules.profile.profile_router import router as profile_router
from src.modules.trip.trip_router import router as trip_router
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
app = FastAPI(title="Tour Guide Agent API", version="0.1.0")
register_exception_handlers(app)


@app.middleware("http")
async def jwt_auth_middleware(request: Request, call_next):
    path = request.url.path
    public = (
        not path.startswith("/api/")
        or path.startswith("/api/health/")
        or path == "/api/destinations"
        or path in ("/api/auth/register", "/api/auth/login", "/api/auth/refresh")
        or (path == "/api/reviews/public" and request.method == "GET")
    )
    if request.method == "OPTIONS" or public:
        return await call_next(request)
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    try:
        credentials = (
            HTTPAuthorizationCredentials(scheme=scheme, credentials=token)
            if scheme.lower() == "bearer" and token
            else None
        )
        request.state.user_id = get_authenticated_subject(credentials)
    except StarletteHTTPException as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(request, str(exc.detail)),
        )
    token_settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            token_settings.jwt_secret,
            algorithms=[token_settings.jwt_algorithm],
            options={"require": ["sub"]},
        )
        session_id = claims.get("sid")
        if session_id is None and token_settings.app_env == "production":
            return JSONResponse(
                status_code=401, content=error_payload(request, "Authentication required")
            )
        if session_id is not None:
            if claims.get("type") != "access" or "exp" not in claims or "iat" not in claims:
                return JSONResponse(
                    status_code=401, content=error_payload(request, "Authentication required")
                )
            session_uuid = UUID(session_id)
            async with get_engine().connect() as conn:
                row = (
                    await conn.execute(
                        select(
                            UserSessionModel.revoked_at,
                            UserSessionModel.expires_at,
                            UserModel.status,
                        )
                        .join(UserModel, UserModel.user_id == UserSessionModel.user_id)
                        .where(
                            UserSessionModel.session_id == session_uuid,
                            UserSessionModel.user_id == request.state.user_id,
                        )
                    )
                ).one_or_none()
            if (
                row is None
                or row[0] is not None
                or row[1] <= datetime.now(UTC)
                or row[2] != "active"
            ):
                return JSONResponse(
                    status_code=401, content=error_payload(request, "Authentication required")
                )
    except (ValueError, TypeError, InvalidTokenError):
        return JSONResponse(
            status_code=401, content=error_payload(request, "Authentication required")
        )
    except DATABASE_UNAVAILABLE_ERRORS:
        return JSONResponse(
            status_code=503, content=error_payload(request, "Database service is unavailable")
        )
    except RuntimeError:
        return JSONResponse(
            status_code=503, content=error_payload(request, "Database service is unavailable")
        )
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_allowed_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(health_router, prefix="/api")
app.include_router(destinations_router, prefix="/api")
app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(conversation_router)
app.include_router(media_router)
app.include_router(mock_router)
app.include_router(trip_profile_router)
app.include_router(trip_router)
app.include_router(community_router)
app.include_router(operations_router)
