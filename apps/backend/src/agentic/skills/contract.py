# Khai báo schema bất biến cho skill contract đã được review và allowlist.
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SkillContract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1)
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    description: str = Field(min_length=1)
    when_to_use: str = Field(min_length=1)
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    steps: tuple[str, ...] = Field(min_length=1)
    constraints: tuple[str, ...] = Field(min_length=1)
    examples: tuple[dict[str, Any], ...] = Field(min_length=1)
    final_check: tuple[str, ...] = Field(min_length=1)
    allowed_tools: tuple[str, ...]
    max_planner_rounds: int = Field(ge=1, le=4)
    max_review_rounds: int = Field(ge=1, le=2)


## Kết quả: SkillContract chỉ chứa dữ liệu khai báo, không chứa mã hoặc callback thực thi.
