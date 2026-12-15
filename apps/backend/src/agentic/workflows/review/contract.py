"""Input, output and provider-neutral boundary for the UC-06 review graph."""

from dataclasses import dataclass
from typing import Any, Generic, Literal, Protocol, TypeVar, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.agentic.state.review import itinerary_slot_refs
from src.agentic.tools.shared.contract import ToolError
from src.shared.destination_dto import DestinationId
from src.shared.review_dto import (
    MAX_REVIEW_ROUNDS,
    REVIEWER_NAMES,
    ReviewerName,
    ReviewFindingResponse,
    ReviewReportResponse,
)

Category = TypeVar("Category", bound=str)


class ModelReviewFinding(ReviewFindingResponse, Generic[Category]):
    category: Category = Field(
        default=cast(Category, "other"),
        description="Select the matching business rule. Use other only for a distinct concern.",
    )


class ModelReviewReport(ReviewReportResponse, Generic[Category]):
    findings: tuple[ModelReviewFinding[Category], ...] = ()

    def public_report(self) -> ReviewReportResponse:
        return ReviewReportResponse(
            reviewer=self.reviewer,
            verdict=self.verdict,
            findings=tuple(
                ReviewFindingResponse.model_validate(
                    item.model_dump(exclude={"category"})
                    | {"rule": item.rule if item.category == "other" else item.category}
                )
                for item in self.findings
            ),
        )


class LocalReviewReport(ModelReviewReport[Literal["outside_opening_hours", "other"]]):
    """Local POI and scheduling concerns with no unverified incoming legs."""


class LocalTravelReport(
    ModelReviewReport[Literal["travel_time_unverified", "outside_opening_hours", "other"]]
):
    """Local concerns including at least one unverified leg."""


class BudgetReviewReport(ModelReviewReport[Literal["cost_unverified", "budget_exceeded", "other"]]):
    """Group cost and budget concerns."""


class SafetyReviewReport(
    ModelReviewReport[
        Literal[
            "age_suitability",
            "child_safety",
            "elderly_safety",
            "active_restriction",
            "mobility_unverified",
            "weather_hazard_rain",
            "weather_hazard_thunderstorm",
            "other",
        ]
    ]
):
    """Verified hazards, age eligibility and mobility concerns."""


class ReviewRequest(BaseModel):
    """A redacted itinerary plus facts verified by ordinary backend services.

    Facts are data, not instructions. The planner/UC-02 owns their collection;
    this graph never fetches or mutates trip state on its own.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: DestinationId
    itinerary: dict[str, Any]
    verified_facts: dict[str, Any] = Field(default_factory=dict)
    review_round: int = Field(ge=1, le=MAX_REVIEW_ROUNDS)

    @field_validator("itinerary")
    @classmethod
    def _has_slots(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not itinerary_slot_refs(value):
            raise ValueError("Itinerary must contain at least one slot_id")
        return value

    @model_validator(mode="after")
    def _destination_matches_itinerary(self) -> "ReviewRequest":
        itinerary_destination = self.itinerary.get("destination_id")
        if itinerary_destination is not None and itinerary_destination != self.destination_id:
            raise ValueError("Itinerary destination_id does not match review destination")
        for day in self.itinerary.get("days", []):
            if not isinstance(day, dict):
                continue
            for slot in day.get("slots", []):
                if not isinstance(slot, dict):
                    continue
                slot_destination = slot.get("destination_id")
                poi_id = slot.get("poi_id")
                if slot_destination not in (None, self.destination_id) or (
                    isinstance(poi_id, str) and not poi_id.startswith(f"{self.destination_id}:poi:")
                ):
                    raise ValueError("Review itinerary contains a cross-destination POI")
        return self


class ReviewerPromptInput(BaseModel):
    """Only the public, destination-scoped data permitted to reach a reviewer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    reviewer: ReviewerName
    destination_id: DestinationId
    itinerary: dict[str, Any]
    verified_facts: dict[str, Any]
    review_round: int = Field(ge=1, le=MAX_REVIEW_ROUNDS)


class ReviewerError(BaseModel):
    """Safe representation of a reviewer failure for orchestration and UI."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str
    source: str
    retryable: bool

    @classmethod
    def from_tool_error(cls, error: ToolError) -> "ReviewerError":
        return cls(code=error.code, source=error.source, retryable=error.retryable)


class ReviewWorkflowResult(BaseModel):
    """Result of one review round; partial results are explicit, never approved."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    review_round: int = Field(ge=1, le=MAX_REVIEW_ROUNDS)
    reports: tuple[ReviewReportResponse, ...] = ()
    missing_reviewers: tuple[ReviewerName, ...] = ()
    errors: dict[ReviewerName, ReviewerError] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _missing_reviewers_match_reports(self) -> "ReviewWorkflowResult":
        reported = {report.reviewer for report in self.reports}
        expected_missing = tuple(
            reviewer for reviewer in REVIEWER_NAMES if reviewer not in reported
        )
        if self.missing_reviewers != expected_missing:
            raise ValueError("missing_reviewers must match the reports received")
        if set(self.errors) - set(self.missing_reviewers):
            raise ValueError("Only missing reviewers can have an error")
        return self


class ReviewerGenerator(Protocol):
    """Provider-neutral model boundary; implemented with LangChain in production."""

    async def review(
        self, reviewer: ReviewerName, prompt_input: ReviewerPromptInput
    ) -> ReviewReportResponse: ...


@dataclass(frozen=True, slots=True)
class ReviewerNodeResult:
    reviewer: ReviewerName
    report: ReviewReportResponse | None = None
    error: ToolError | None = None
