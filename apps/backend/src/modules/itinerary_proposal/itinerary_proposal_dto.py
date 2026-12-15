"""Public DTOs, versioned internal storage schema, canonical digest, and public projection."""

import hashlib
import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from src.modules.trip.trip_dto import (
    CandidateOperation,
    CandidateReviewSummary,
    ItineraryCandidate,
    ItineraryDiff,
    TripResponse,
)
from src.shared.destination_dto import DestinationId
from src.shared.itinerary_dto import ItineraryDTO, ValidationResult
from src.shared.trip_profile_dto import TripProfile, validate_non_blank

PROPOSAL_SCHEMA_VERSION: Literal[1] = 1
# Server-only metadata_json storage key; never projected into MessageResponse.metadata_json.
ITINERARY_PROPOSAL_STORAGE_KEY = "itinerary_proposal_storage"

ItineraryProposalStatus = Literal[
    "preparing",
    "awaiting_confirmation",
    "applied",
    "cancelled",
    "expired",
    "superseded",
]


class ItineraryProposalResponse(BaseModel):
    """Public preview projection of an itinerary proposal; zero internal dependency/JWT fields."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    proposal_id: UUID
    session_id: UUID
    operation: CandidateOperation
    destination_id: DestinationId
    revision: int = Field(ge=1)
    digest: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    status: ItineraryProposalStatus
    title: str | None = None
    profile: TripProfile
    itinerary: ItineraryDTO
    diff: ItineraryDiff
    validation: ValidationResult
    review: CandidateReviewSummary
    target_trip_id: UUID | None = None
    base_version: int | None = Field(default=None, ge=1)
    result_trip_id: UUID | None = None
    result_trip_version: int | None = Field(default=None, ge=1)
    created_at: datetime
    expires_at: datetime
    applied_at: datetime | None = None
    cancelled_at: datetime | None = None


class ConfirmItineraryProposalRequest(BaseModel):
    """Explicit confirmation payload bound to revision, canonical digest, and idempotency key."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    revision: int = Field(ge=1)
    digest: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    idempotency_key: str = Field(min_length=8, max_length=128)
    acknowledge_high_findings: bool = False

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, value: str) -> str:
        cleaned = validate_non_blank(value, "idempotency_key")
        if not cleaned.isascii():
            raise ValueError("idempotency_key must contain ASCII characters only")
        return cleaned


class ItineraryProposalResult(BaseModel):
    """Result of confirming an itinerary proposal."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    proposal: ItineraryProposalResponse
    trip: TripResponse | None = None
    version: int | None = Field(default=None, ge=1)


class ItineraryProposalIdempotencyReceipt(BaseModel):
    """Server-only idempotency receipt bound to owner/session/proposal/action/payload."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    idempotency_key: str = Field(min_length=8, max_length=128)
    owner_id: str = Field(min_length=1, max_length=128)
    session_id: UUID
    proposal_id: UUID
    action: Literal["confirm"] = "confirm"
    payload_digest: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    result_trip_id: UUID
    result_trip_version: int = Field(ge=1)
    recorded_at: datetime


class ItineraryProposalStorageV1(BaseModel):
    """Versioned server-only storage model persisted in assistant message metadata_json."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    proposal_id: UUID
    session_id: UUID
    revision: int = Field(ge=1)
    digest: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    status: ItineraryProposalStatus
    candidate: ItineraryCandidate
    created_at: datetime
    expires_at: datetime
    applied_at: datetime | None = None
    cancelled_at: datetime | None = None
    result_trip_id: UUID | None = None
    result_trip_version: int | None = Field(default=None, ge=1)
    confirm_receipt: ItineraryProposalIdempotencyReceipt | None = None


def _canonical_sha256(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def compute_proposal_digest(candidate: ItineraryCandidate, *, revision: int) -> str:
    """Compute canonical SHA-256 over every user-visible field of the candidate preview."""
    payload = {
        "schema_version": PROPOSAL_SCHEMA_VERSION,
        "revision": revision,
        "operation": candidate.operation,
        "destination_id": candidate.destination_id,
        "title": candidate.title,
        "target_trip_id": str(candidate.target_trip_id) if candidate.target_trip_id else None,
        "base_version": candidate.base_version,
        "profile": candidate.profile.model_dump(mode="json"),
        "itinerary": candidate.itinerary.model_dump(mode="json"),
        "diff": candidate.diff.model_dump(mode="json"),
        "validation": candidate.validation.model_dump(mode="json"),
        "review": candidate.review.model_dump(mode="json"),
    }
    return _canonical_sha256(payload)


def compute_confirm_payload_digest(body: ConfirmItineraryProposalRequest) -> str:
    """Bind idempotency replay strictly to revision, digest, and high-finding acknowledgement."""
    return _canonical_sha256(
        {
            "revision": body.revision,
            "digest": body.digest,
            "acknowledge_high_findings": body.acknowledge_high_findings,
        }
    )


def parse_proposal_storage(raw: Any) -> ItineraryProposalStorageV1 | None:
    """Validate versioned server-only storage; unsupported schema_version returns None."""
    if not isinstance(raw, Mapping):
        return None
    if raw.get("schema_version") != PROPOSAL_SCHEMA_VERSION:
        return None
    try:
        return ItineraryProposalStorageV1.model_validate(raw)
    except ValidationError:
        return None


def project_public_proposal(
    raw: Any, *, now: datetime | None = None
) -> ItineraryProposalResponse | None:
    """Project internal proposal storage into the strict public DTO (never leaks dependencies/JWT)."""
    storage = parse_proposal_storage(raw)
    if storage is None:
        return None
    effective_now = now or datetime.now(UTC)
    status: ItineraryProposalStatus = storage.status
    if status == "awaiting_confirmation" and storage.expires_at <= effective_now:
        status = "expired"
    candidate = storage.candidate
    return ItineraryProposalResponse(
        proposal_id=storage.proposal_id,
        session_id=storage.session_id,
        operation=candidate.operation,
        destination_id=candidate.destination_id,
        revision=storage.revision,
        digest=storage.digest,
        status=status,
        title=candidate.title,
        profile=candidate.profile,
        itinerary=candidate.itinerary,
        diff=candidate.diff,
        validation=candidate.validation,
        review=candidate.review,
        target_trip_id=candidate.target_trip_id,
        base_version=candidate.base_version,
        result_trip_id=storage.result_trip_id,
        result_trip_version=storage.result_trip_version,
        created_at=storage.created_at,
        expires_at=storage.expires_at,
        applied_at=storage.applied_at,
        cancelled_at=storage.cancelled_at,
    )
