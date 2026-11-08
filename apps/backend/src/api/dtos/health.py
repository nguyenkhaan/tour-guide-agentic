from typing import Literal

from pydantic import BaseModel


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"
    message: str


class ComponentHealth(BaseModel):
    status: Literal["ok", "unavailable", "unconfigured"]
    message: str
    latency_ms: float | None = None


class DatabaseHealth(ComponentHealth):
    latest_migration: str | None = None


class ReadinessResponse(BaseModel):
    status: Literal["ok", "degraded", "unavailable"]
    timestamp: str
    version: str
    environment: str
    database: DatabaseHealth
    qdrant: ComponentHealth
    auth: ComponentHealth
