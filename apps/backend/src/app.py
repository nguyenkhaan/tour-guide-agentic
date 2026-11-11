from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.routes.destinations import router as destinations_router
from src.api.routes.health import router as health_router
from src.core.setting import get_settings
from src.modules.auth.auth_router import router as auth_router
from src.modules.conversation.conversation_router import router as conversation_router
from src.modules.media.media_router import router as media_router
from src.modules.mocks.mock_router import router as mock_router
from src.modules.profile.profile_router import router as profile_router
from src.modules.trip_profile.trip_profile_router import router as trip_profile_router


def error_payload(request: Request, detail: str) -> dict[str, str]:
    return {
        "path": request.url.path,
        "timestamp": datetime.now(UTC).isoformat(),
        "detail": detail,
    }


settings = get_settings()
app = FastAPI(title="Tour Guide Agent API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_allowed_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, str) else "Request rejected"
    return JSONResponse(status_code=exc.status_code, content=error_payload(request, detail))


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(status_code=422, content=error_payload(request, "Invalid request"))


@app.exception_handler(Exception)
async def unexpected_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Internal exception details belong in server logs, never in the mobile response.
    return JSONResponse(
        status_code=500,
        content=error_payload(request, "The server could not complete the request"),
    )


app.include_router(health_router, prefix="/api")
app.include_router(destinations_router, prefix="/api")
app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(conversation_router)
app.include_router(media_router)
app.include_router(mock_router)
app.include_router(trip_profile_router)
