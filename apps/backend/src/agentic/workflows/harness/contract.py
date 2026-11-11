# Định nghĩa facts, structured model decision và kết quả công khai của harness tối thiểu.
from typing import Literal

from pydantic import BaseModel, ConfigDict


class PreparationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: str
    poi_ids: tuple[str, ...]
    weather_status: Literal["available", "unavailable"]
    status: Literal["requires_planner_validation"] = "requires_planner_validation"


class HarnessModelDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    ready_for_validation: bool


class HarnessResult(PreparationResult):
    ready_for_validation: bool


## Kết quả: HarnessResult luôn giữ requires_planner_validation và facts do server kiểm soát.
