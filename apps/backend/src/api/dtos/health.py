from typing import Literal

from pydantic import BaseModel


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"
    message: str


class ComponentHealth(BaseModel):
    status: Literal["ok", "unavailable"]
    message: str


class ReadinessResponse(BaseModel):
    status: Literal["ok", "unavailable"]
    database: ComponentHealth
    qdrant: ComponentHealth
