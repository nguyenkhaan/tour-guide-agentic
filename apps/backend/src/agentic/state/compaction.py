# Tóm tắt compaction năm phần của UC-04, gắn trip/destination/state_version để kiểm tính hợp lệ.
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.agentic.runtime.context import DestinationId

MAX_SUMMARY_TEXT_CHARS = 500
MAX_SUMMARY_LIST_ITEMS = 50
MAX_COMPLETED_SLOTS = 200
MAX_PRESERVED_REFERENCES = 100


class CompactionSummary(BaseModel):
    """Shape follows ``compaction_summary`` in docs/design/database.md §4.1."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    destination_id: DestinationId
    state_version: int = Field(ge=1)
    goal: str = Field(min_length=1, max_length=MAX_SUMMARY_TEXT_CHARS)
    constraints: list[str] = Field(default_factory=list, max_length=MAX_SUMMARY_LIST_ITEMS)
    completed_slots: list[str] = Field(default_factory=list, max_length=MAX_COMPLETED_SLOTS)
    current_status: str = Field(min_length=1, max_length=MAX_SUMMARY_TEXT_CHARS)
    open_issues_next_steps: list[str] = Field(
        default_factory=list, max_length=MAX_SUMMARY_LIST_ITEMS
    )
    preserved_references: list[str] = Field(
        default_factory=list, max_length=MAX_PRESERVED_REFERENCES
    )


## Kết quả: một schema duy nhất cho summary; dữ liệu sai schema bị Pydantic từ chối thay vì lọt vào prompt.
