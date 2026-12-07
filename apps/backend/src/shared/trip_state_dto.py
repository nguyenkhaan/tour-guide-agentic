"""TripState: the single DTO for ``trip_states.state_json``.

Shape follows ``docs/design/database.md`` §4.1 (authoritative). Never returned
to mobile as-is; responses expose curated fields only. Every field has a
default so UC-01 rows (``profile`` + ``clarification_questions``) parse
without a data migration.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.shared.trip_profile_dto import ClarificationQuestion, TripProfile

DecisionKind = Literal["incident", "approval"]
CheckpointReason = Literal["before_side_effect", "after_side_effect", "awaiting_user"]


class CheckpointRecord(BaseModel):
    """``last_checkpoint`` in database.md §4.1."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    checkpoint_id: str = Field(min_length=1, max_length=128)
    node: str = Field(min_length=1, max_length=64)
    state_version: int = Field(ge=1)
    saved_at: datetime


class PendingDecision(BaseModel):
    """A paused choice; option payloads are detailed by UC-04 / booking approval."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    decision_id: str = Field(min_length=1, max_length=128)
    kind: DecisionKind = "incident"
    incident_type: str | None = Field(default=None, max_length=64)
    scope: str | None = Field(default=None, max_length=64)
    affected_slot_ids: list[str] = Field(default_factory=list)
    options: list[dict[str, Any]] = Field(min_length=1, max_length=3)
    created_at: datetime
    state_version: int | None = Field(default=None, ge=1)


class TripState(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = "1.0"
    profile: TripProfile | None = None
    clarification_questions: list[ClarificationQuestion] = Field(default_factory=list)
    itinerary_confirmation: Literal["draft", "confirmed"] | None = None
    # Kept as a mapping: database.md's itinerary (day_index, ISO start/end, validation_round)
    # differs from the validator's ItineraryDTO; UC-02 (PS2.1.4) settles one contract.
    itinerary: dict[str, Any] | None = None
    review_round: int = Field(default=0, ge=0)
    review_reports: list[dict[str, Any]] = Field(default_factory=list)
    completed_slot_ids: list[str] = Field(default_factory=list)
    active_slot_id: str | None = None
    bookings: list[dict[str, Any]] = Field(default_factory=list)
    # shortcut: receipts live until trip expiry, move them to a table if booking volume grows.
    booking_holds: list[dict[str, Any]] = Field(default_factory=list)
    booking_operations: list[dict[str, Any]] = Field(default_factory=list)
    booking_approvals: dict[str, int] = Field(default_factory=dict)
    actual_spend_vnd: int | None = Field(default=None, ge=0)
    pending_decision: PendingDecision | None = None
    checkpoint_at: datetime | None = None
    last_checkpoint: CheckpointRecord | None = None
    # Five-part summary owned by PS2.3.4 (compaction).
    compaction_summary: dict[str, Any] | None = None

    @field_validator("clarification_questions", mode="before")
    @classmethod
    def parse_legacy_questions(cls, values: object) -> object:
        if not isinstance(values, list):
            return values
        return [
            {
                "question_id": f"legacy:{index}",
                "field": "legacy",
                "prompt": question,
                "answer_type": "text",
                "required": True,
            }
            if isinstance(question, str)
            else question
            for index, question in enumerate(values)
        ]
