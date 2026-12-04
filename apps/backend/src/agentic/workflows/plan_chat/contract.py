from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.agentic.workflows.intake.contract import TripProfileExtractionFields
from src.modules.narration.narration_dto import PlanProposalDTO, PlanProposalSpecDTO
from src.shared.trip_profile_dto import NonEmptyStr, TripProfile

PREFERRED_POI_LIMIT = 20
PLAN_APPROVAL_INTERRUPTED = "plan_approval_interrupted"

ProposalAction = Literal["approve", "cancel", "revise", "other"]
PendingProposalStatus = Literal[
    "none", "awaiting_approval_adjacent", "awaiting_approval_interrupted"
]


class PlanChatInput(TripProfileExtractionFields):
    plan_index: int | None = Field(default=None, ge=1, le=3)
    title: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=200)
    added_poi_ids: list[NonEmptyStr] = Field(
        default_factory=list,
        max_length=20,
        exclude=True,
        description=(
            "Follow-up edits only (when previous_user_requirements is not null): new stops "
            "explicitly added to an existing plan while keeping its other stops. "
            "Leave [] on initial requests."
        ),
    )
    removed_poi_ids: list[NonEmptyStr] = Field(
        default_factory=list,
        max_length=20,
        exclude=True,
        description=(
            "Named stops the user explicitly asks to remove, skip, or avoid "
            "(e.g. 'bỏ', 'đừng đi', 'không ghé')."
        ),
    )
    preferred_poi_ids: list[NonEmptyStr] | None = Field(
        default=None,
        max_length=PREFERRED_POI_LIMIT,
        description=(
            "When previous_user_requirements is null (initial request): list all stops the user "
            "asks to visit for that plan, even if other stops are excluded in removed_poi_ids. "
            "When previous_user_requirements is not null (follow-up): leave null for incremental "
            "add/remove or unrelated edits; set only for an explicit full replacement or [] to clear all."
        ),
    )


class PlanChatDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    intent: Literal["planning", "knowledge"]
    proposal_action: ProposalAction | None = None
    plan_count: int | None = Field(default=None, ge=1)
    plans: tuple[PlanChatInput, ...] = Field(default=(), max_length=3)


class PlanChatExtraction(PlanChatDecision):
    plan_count: int = Field(default=1, ge=1)
    preferred_poi_limit_plan_index: int | None = Field(default=None, exclude=True)


class ChatPlanState(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    intake: PlanChatExtraction
    proposal: PlanProposalDTO | None = None
    expires_at: datetime


class ResolvedChatPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    profile: TripProfile
    spec: PlanProposalSpecDTO | None = None
    questions: tuple[str, ...] = ()
