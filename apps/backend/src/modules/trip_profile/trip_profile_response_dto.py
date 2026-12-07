from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.shared.destination_dto import DestinationId
from src.shared.memory_dto import MemoryProposalResultResponse
from src.shared.trip_profile_dto import (
    ClarificationQuestion,
    TripProfile,
    validate_non_blank,
)

MAX_CLARIFICATION_QUESTIONS = 3

TripProfileStatus = Literal[
    "draft",
    "clarifying",
    "ready_for_plan",
    "unsupported",
    "planned",
    "in_progress",
    "completed",
    "cancelled",
]


class TripProfileResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    run_id: UUID
    agent_session_id: UUID | None = None
    destination_id: DestinationId | None = None
    title: str | None = None
    status: TripProfileStatus
    version: int = Field(ge=1, strict=True)
    memory_suggestion: MemoryProposalResultResponse | None = None
    profile: TripProfile
    clarification_questions: list[ClarificationQuestion] = Field(
        default_factory=list, max_length=MAX_CLARIFICATION_QUESTIONS
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "title")
        return value

    @field_validator("clarification_questions", mode="before")
    @classmethod
    def parse_legacy_questions(cls, values: object) -> object:
        if not isinstance(values, list):
            return values
        return [
            (
                {
                    "question_id": f"legacy:{index}",
                    "field": "legacy",
                    "prompt": question,
                    "answer_type": "text",
                    "required": True,
                }
                if isinstance(question, str)
                else question
            )
            for index, question in enumerate(values)
        ]

    @model_validator(mode="after")
    def validate_response_consistency(self) -> Self:
        if self.destination_id != self.profile.destination_id:
            raise ValueError("destination_id must match profile.destination_id")

        if self.profile.route == "plan":
            if self.status not in {"draft", "ready_for_plan", "planned"}:
                raise ValueError(
                    "route=plan requires status in {'draft', 'ready_for_plan', 'planned'}"
                )
            if self.clarification_questions:
                raise ValueError("route=plan must not include clarification_questions")
        elif self.profile.route == "ask_user":
            if self.status not in {"draft", "clarifying"}:
                raise ValueError("route=ask_user requires status in {'draft', 'clarifying'}")
            if not self.clarification_questions:
                raise ValueError("route=ask_user requires 1 to 3 clarification_questions")
        elif self.profile.route == "unsupported":
            if self.status not in {"draft", "unsupported", "cancelled"}:
                raise ValueError(
                    "route=unsupported requires status in {'draft', 'unsupported', 'cancelled'}"
                )

        return self
