# Khai báo schema extraction, input model đã che PII và kết quả công khai của intake workflow.
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Generic, Protocol, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.agentic.tools.shared.contract import ToolError
from src.shared.destination_dto import DestinationId
from src.shared.trip_profile_dto import (
    BudgetVnd,
    ClarificationQuestion,
    InterestCategory,
    LodgingPreference,
    NonEmptyStr,
    TransportMode,
    TripLanguage,
    TripPace,
    TripProfile,
    validate_non_blank,
)

Output = TypeVar("Output", bound=BaseModel)


class ExtractedTravelers(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    adults: int | None = Field(default=None, ge=0, strict=True)
    children: list[Annotated[int, Field(ge=0, le=17, strict=True)]] = Field(default_factory=list)
    child_heights_cm: list[Annotated[int, Field(ge=30, le=250, strict=True)] | None] = Field(
        default_factory=list
    )
    mobility_notes: str | None = None

    @field_validator("mobility_notes")
    @classmethod
    def validate_mobility_notes(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "mobility_notes")
        return value


class TripProfileExtractionFields(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    lodging: LodgingPreference | None = None

    destination_id: DestinationId | None = None
    requested_destination: str | None = Field(default=None, max_length=255)
    start_date: date | None = None
    end_date: date | None = None
    stated_duration_days: int | None = Field(default=None, ge=1, strict=True)
    travelers: ExtractedTravelers | None = None
    budget_vnd: BudgetVnd = Field(default_factory=BudgetVnd)
    interests: list[InterestCategory] = Field(default_factory=list)
    pace: TripPace | None = None
    transport: TransportMode | None = None
    language: TripLanguage | None = None
    hard_constraints: list[NonEmptyStr] = Field(default_factory=list)

    @field_validator("requested_destination")
    @classmethod
    def validate_requested_destination(cls, value: str | None) -> str | None:
        if value is not None:
            validate_non_blank(value, "requested_destination")
        return value


class TripProfileExtraction(TripProfileExtractionFields):
    preferred_poi_ids: list[NonEmptyStr] = Field(default_factory=list, max_length=20)


class TripProfilePromptInput(BaseModel):
    """Dữ liệu đã che PII được phép chuyển cho model extraction."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    redacted_user_message: str = Field(min_length=1)
    repair_instruction: str | None = None


@dataclass(frozen=True)
class ModelResult(Generic[Output]):
    """Structured output và usage độc lập với provider cụ thể."""

    output: Output
    input_tokens: int | None
    cached_input_tokens: int | None
    output_tokens: int | None
    token_source: str


class TripProfileGenerator(Protocol):
    async def generate_trip_profile(
        self, prompt_input: TripProfilePromptInput
    ) -> ModelResult[TripProfileExtraction]: ...


@dataclass(frozen=True)
class IntakeResult:
    profile: TripProfile | None
    questions: tuple[ClarificationQuestion, ...] = ()
    error: ToolError | None = None


## Kết quả: intake chỉ nhận extraction đã kiểm schema và trả IntakeResult, không lộ raw model output.
