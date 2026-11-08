import time
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from src.api.dtos.health import (
    ComponentHealth,
    DatabaseHealth,
    LivenessResponse,
    ReadinessResponse,
)
from src.configs.setting import get_settings
from src.db import check_database_connection, get_engine
from src.tools.qdrant import check_qdrant_connection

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
    jwt_secret = settings.jwt_secret
    auth_status: Literal["ok", "unavailable", "unconfigured"]
    if not jwt_secret:
        auth_status = "unconfigured"
        auth_msg = "JWT_SECRET is not configured"
        auth_ok = False
    elif len(jwt_secret) < 32:
        auth_status = "unavailable"
        auth_msg = "JWT_SECRET is insecurely short (must be >= 32 bytes)"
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
