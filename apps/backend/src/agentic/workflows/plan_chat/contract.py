from datetime import datetime, timedelta
from typing import Literal, NamedTuple
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.agentic.workflows.intake.contract import TripProfileExtractionFields
from src.modules.narration.narration_dto import PlanProposalDTO, PlanProposalSpecDTO
from src.shared.trip_profile_dto import NonEmptyStr

PREFERRED_POI_LIMIT = 20
PLAN_APPROVAL_INTERRUPTED = "plan_approval_interrupted"

PendingProposalStatus = Literal[
    "none", "awaiting_approval_adjacent", "awaiting_approval_interrupted"
]


# Single-draft chat planning intake (design 2026-12-07).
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
