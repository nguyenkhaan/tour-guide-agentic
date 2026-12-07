from datetime import datetime, timedelta
from typing import Literal, NamedTuple
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError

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


# Single-draft intake (design 2026-12-07). Legacy multi-plan types above are removed in Task 5.
DRAFT_TTL = timedelta(hours=24)
PROPOSAL_TTL = timedelta(minutes=30)

PlanField = Literal[
    "destination", "dates", "travelers", "child_height_cm", "budget", "lodging", "preferences"
]
TurnKind = Literal["plan", "answer", "knowledge", "saved_trip", "approve", "cancel"]


class PlanPatch(TripProfileExtractionFields):
    notes: str | None = Field(default=None, max_length=200)


class PlanTurn(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: TurnKind
    patch: PlanPatch = Field(default_factory=PlanPatch)
    add_poi_ids: list[NonEmptyStr] = Field(default_factory=list, max_length=20)
    remove_poi_ids: list[NonEmptyStr] = Field(default_factory=list, max_length=20)
    start_new_plan: bool = False
    preferences_declined: bool = False


class PlanDraft(TripProfileExtractionFields):
    preferred_poi_ids: list[NonEmptyStr] = Field(
        default_factory=list, max_length=PREFERRED_POI_LIMIT
    )
    notes: str | None = Field(default=None, max_length=200)
    preferences_asked: bool = False


class PlanIntakeState(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[2] = 2
    draft: PlanDraft
    awaiting_field: PlanField | None = None
    proposal: PlanProposalDTO | None = None
    preference_message_ids: tuple[UUID, ...] = ()
    draft_expires_at: datetime
    proposal_expires_at: datetime | None = None


class LegacyPlanState(NamedTuple):
    proposal: PlanProposalDTO | None
    expires_at: datetime


class _LegacyEnvelope(BaseModel):
    proposal: PlanProposalDTO | None = None
    expires_at: datetime


def read_plan_state(raw: object) -> PlanIntakeState | LegacyPlanState | None:
    if not isinstance(raw, dict):
        return None
    try:
        if raw.get("version") == 2:
            return PlanIntakeState.model_validate(raw)
        if "intake" in raw:
            legacy = _LegacyEnvelope.model_validate(
                {"proposal": raw.get("proposal"), "expires_at": raw.get("expires_at")}
            )
            return LegacyPlanState(legacy.proposal, legacy.expires_at)
    except ValidationError:
        return None
    return None


class PlanChatOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: TurnKind
    state: PlanIntakeState | None = None
    question: str | None = None
    spec: PlanProposalSpecDTO | None = None
    unsupported: bool = False
