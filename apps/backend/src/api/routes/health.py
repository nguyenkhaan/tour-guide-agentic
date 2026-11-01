from fastapi import APIRouter

from src.api.dtos.health import LivenessResponse


router = APIRouter(prefix="/health", tags=["health"])


@router.get("/liveness", response_model=LivenessResponse)
def get_liveness() -> LivenessResponse:
    return LivenessResponse(message="Cloudian 💙 Cloud")
