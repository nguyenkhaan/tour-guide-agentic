from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel


class LivenessResponse(BaseModel):
    status: Literal["ok"]


router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("/liveness", response_model=LivenessResponse)
async def get_liveness() -> LivenessResponse:
    return LivenessResponse(status="ok")
