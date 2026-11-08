from fastapi import APIRouter, Response, status

from src.api.dtos.health import ComponentHealth, LivenessResponse, ReadinessResponse
from src.db import check_database_connection
from src.tools.qdrant import check_qdrant_connection

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/liveness", response_model=LivenessResponse)
def get_liveness() -> LivenessResponse:
    return LivenessResponse(message="Cloudian 💙 Cloud")


@router.get(
    "/readiness",
    response_model=ReadinessResponse,
    responses={
        200: {"description": "All dependencies are healthy and ready"},
        503: {"description": "One or more dependencies are unavailable", "model": ReadinessResponse},
    },
)
async def get_readiness(response: Response) -> ReadinessResponse:
    db_ok, db_msg = await check_database_connection()
    qdrant_ok, qdrant_msg = check_qdrant_connection()

    all_ok = db_ok and qdrant_ok
    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ok" if all_ok else "unavailable",
        database=ComponentHealth(
            status="ok" if db_ok else "unavailable",
            message=db_msg,
        ),
        qdrant=ComponentHealth(
            status="ok" if qdrant_ok else "unavailable",
            message=qdrant_msg,
        ),
    )
