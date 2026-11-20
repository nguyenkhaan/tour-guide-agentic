import time
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from src.core.qdrant import check_qdrant_connection
from src.core.setting import get_settings
from src.db import check_database_connection, get_engine
from src.modules.health.health_dto import (
    ComponentHealth,
    DatabaseHealth,
    LivenessResponse,
    ReadinessResponse,
)

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/liveness", response_model=LivenessResponse)
def get_liveness() -> LivenessResponse:
    return LivenessResponse(message="Cloudian 💙 Cloud")


async def _get_latest_migration() -> str | None:
    try:
        engine = get_engine()
        async with engine.connect() as conn:
            res = await conn.execute(
                text("SELECT version FROM schema_migrations ORDER BY version DESC LIMIT 1;")
            )
            row = res.fetchone()
            if row:
                return str(row[0])
    except Exception:
        pass
    return None


@router.get(
    "/readiness",
    response_model=ReadinessResponse,
    responses={
        200: {"description": "All dependencies are healthy and ready"},
        503: {
            "description": "One or more dependencies are unavailable",
            "model": ReadinessResponse,
        },
    },
)
async def get_readiness(response: Response) -> ReadinessResponse:
    settings = get_settings()

    # 1. Database check with latency measurement
    db_start = time.perf_counter()
    db_ok, db_msg = await check_database_connection()
    db_latency_ms = round((time.perf_counter() - db_start) * 1000, 2)

    latest_migration: str | None = None
    if db_ok:
        latest_migration = await _get_latest_migration()

    db_health = DatabaseHealth(
        status="ok" if db_ok else "unavailable",
        message=db_msg,
        latency_ms=db_latency_ms,
        latest_migration=latest_migration,
    )

    # 2. Qdrant check with latency measurement
    qdrant_start = time.perf_counter()
    qdrant_ok, qdrant_msg = check_qdrant_connection()
    qdrant_latency_ms = round((time.perf_counter() - qdrant_start) * 1000, 2)

    qdrant_health = ComponentHealth(
        status="ok" if qdrant_ok else "unavailable",
        message=qdrant_msg,
        latency_ms=qdrant_latency_ms,
    )

    # 3. Auth configuration check
    auth_status: Literal["ok", "unavailable", "unconfigured"]
    missing_secrets = [
        name
        for name, value in (
            ("ACCESS_SECRET", settings.access_secret),
            ("REFRESH_SECRET", settings.refresh_secret),
        )
        if not value
    ]
    short_secrets = [
        name
        for name, value in (
            ("ACCESS_SECRET", settings.access_secret),
            ("REFRESH_SECRET", settings.refresh_secret),
        )
        if value and len(value.encode()) < 32
    ]
    if missing_secrets:
        auth_status = "unconfigured"
        auth_msg = f"{', '.join(missing_secrets)} is not configured"
        auth_ok = False
    elif short_secrets:
        auth_status = "unavailable"
        auth_msg = f"{', '.join(short_secrets)} is insecurely short (must be >= 32 bytes)"
        auth_ok = False
    elif settings.access_secret == settings.refresh_secret:
        auth_status = "unavailable"
        auth_msg = "ACCESS_SECRET and REFRESH_SECRET must be different"
        auth_ok = False
    else:
        auth_status = "ok"
        auth_msg = f"JWT authentication configured ({settings.jwt_algorithm})"
        auth_ok = True

    auth_health = ComponentHealth(
        status=auth_status,
        message=auth_msg,
    )

    # 4. Overall status calculation
    all_ok = db_ok and qdrant_ok and auth_ok
    overall_status: Literal["ok", "degraded", "unavailable"]
    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        if not db_ok or not qdrant_ok:
            overall_status = "unavailable"
        else:
            overall_status = "degraded"
    else:
        overall_status = "ok"

    return ReadinessResponse(
        status=overall_status,
        timestamp=datetime.now(UTC).isoformat(),
        version="0.1.0",
        environment=settings.app_env,
        database=db_health,
        qdrant=qdrant_health,
        auth=auth_health,
    )
