from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.agentic.workflows.intake.contract import TripProfileExtractionFields
from src.modules.narration.narration_dto import PlanProposalDTO, PlanProposalSpecDTO
from src.shared.trip_profile_dto import NonEmptyStr, TripProfile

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
        description="New stops explicitly added to an existing plan, not stops already in it.",
    )
    removed_poi_ids: list[NonEmptyStr] = Field(
        default_factory=list,
        max_length=20,
        exclude=True,
        description="Named stops to remove, skip or avoid, not the remaining stops.",
    )
    preferred_poi_ids: list[NonEmptyStr] | None = Field(
        default=None,
        max_length=20,
        description=(
            "Initial preferences or an explicitly requested full replacement ([] to clear all). "
            "For any incremental revision, including add and remove together, this MUST be null; "
            "use added_poi_ids and removed_poi_ids instead. Do not copy prior preferences here."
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
