import math
from datetime import date, datetime, time
from typing import Annotated, Any, Literal, cast
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from src.agentic.trace.events import TraceErrorCode, TraceEventType, TraceStatus
from src.agentic.trace.features import TraceFeature, safe_trace_feature
from src.agentic.trace.payload_filter import TOOL_PERMISSIONS, safe_trace_rule
from src.models.trace_events import TraceEventModel
from src.shared.destination_dto import DestinationId
from src.shared.itinerary_dto import ItineraryDTO, PlannerMemoryContext, SlotRole, ValidationResult
from src.shared.trip_profile_dto import LodgingMode, TripProfile, validate_non_blank

TraceLabel = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[\w./:-]+$")]


class TraceSummaryEvent(BaseModel):
    """Explicit public projection; never expose the persisted payload dictionary."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    event_id: UUID
    parent_event_id: UUID | None = None
    run_id: str
    feature: TraceFeature = "unknown"
    trip_id: UUID | None
    timestamp: datetime
    node: TraceLabel
    event_type: TraceEventType
    status: Literal["success", "error", "unavailable", "unknown"] = "unknown"
    duration_ms: float | None = Field(default=None, ge=0)
    code: TraceErrorCode | None = None
    tool_name: TraceLabel | None = None
    skill_name: TraceLabel | None = None
    skill_version: TraceLabel | None = None
    decision: TraceLabel | None = None
    rule: TraceLabel | None = None
    action: Literal["confirm", "cancel", "confirmed", "cancelled"] | None = None
    round: int | None = Field(default=None, ge=0, le=4, strict=True)
    attempt: int | None = Field(default=None, ge=1, le=2, strict=True)
    retry_count: int | None = Field(default=None, ge=0, le=1, strict=True)
    cache_at: datetime | None = None
    fallback_used: bool | None = Field(default=None, strict=True)
    data_status: (
        Literal[
            "available",
            "unavailable",
            "verified",
            "unverified",
            "anomalous",
            "cached",
            "fresh",
            "unknown",
            "summary_stored",
            "summary_from_checkpoint",
        ]
        | None
    ) = None
    provider: TraceLabel | None = None
    model: TraceLabel | None = None
    resolved_model: TraceLabel | None = None
    input_tokens: int | None = Field(default=None, ge=0, strict=True)
    cached_input_tokens: int | None = Field(default=None, ge=0, strict=True)
    output_tokens: int | None = Field(default=None, ge=0, strict=True)
    token_source: Literal["provider", "estimated", "unavailable"] | None = None
    api_cost_usd: float | None = Field(default=None, ge=0)
    cost_status: Literal["provider", "estimated", "unavailable"] | None = None
    billing_tier: Literal["paid", "free"] | None = None
    price_card_version: TraceLabel | None = None
    state_version: int | None = Field(default=None, ge=1, strict=True)


class TraceSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    destination_id: DestinationId
    trip_id: UUID | None
    run_id: str | None
    feature: TraceFeature | None = None
    items: list[TraceSummaryEvent]
    truncated: bool
    total_api_cost_usd: float | None = Field(default=None, ge=0)
    cost_status: Literal["complete", "incomplete", "unavailable"]


class TraceRunCard(BaseModel):
    run_id: UUID
    feature: TraceFeature
    trip_id: UUID | None
    destination_id: DestinationId | None
    started_at: datetime
    ended_at: datetime
    event_count: int
    status: Literal["success", "error", "unavailable", "unknown"]


class TraceRunListResponse(BaseModel):
    items: list[TraceRunCard]
    next_offset: int | None = None


class TraceRunDetailResponse(BaseModel):
    run_id: UUID
    feature: TraceFeature
    trip_id: UUID | None
    destination_id: DestinationId | None
    items: list[TraceSummaryEvent]
    truncated: bool
    total_api_cost_usd: float | None = Field(default=None, ge=0)
    cost_status: Literal["complete", "incomplete", "unavailable"]


_TRACE_FIELD_ADAPTERS = {
    name: TypeAdapter(
        cast(
            Any,
            Annotated[field.annotation, *field.metadata] if field.metadata else field.annotation,
        ),
        config={"allow_inf_nan": False},
    )
    for name, field in TraceSummaryEvent.model_fields.items()
}


def project_trace_summary_event(row: TraceEventModel) -> TraceSummaryEvent:
    try:
        run_id = str(UUID(row.run_id))
    except (TypeError, ValueError):
        run_id = "unknown"
    public: dict[str, Any] = {
        "event_id": row.event_id,
        "run_id": run_id,
        "feature": safe_trace_feature(getattr(row, "feature", None)),
        "trip_id": row.trip_id,
        "timestamp": row.created_at,
        "node": "unknown",
        "event_type": row.event_type,
    }
    # Validate fields independently so malformed legacy metadata cannot hide the whole run.
    payload = row.payload if isinstance(row.payload, dict) else {}
    for key, value in {**payload, "node": row.node}.items():
        if key not in _TRACE_FIELD_ADAPTERS or key in public and key != "node":
            continue
        if key == "rule":
            value = safe_trace_rule(value)
        if key == "node":
            value = value if isinstance(value, str) and value in PUBLIC_TRACE_NODES else "unknown"
        if key == "tool_name":
            value = value if isinstance(value, str) and value in TOOL_PERMISSIONS else None
        try:
            public[key] = _TRACE_FIELD_ADAPTERS[key].validate_python(value)
        except ValidationError:
            continue
    return TraceSummaryEvent.model_validate(public)


TripStatus = Literal["draft", "planned", "in_progress", "completed", "cancelled"]
ReplanPreference = Literal[
    "weather_rain",
    "weather_wind",
    "weather_sunny",
    "indoor",
    "outdoor",
    "relaxed",
    "packed",
    "reduce_travel",
]
TripAlertSeverity = Literal["info", "warning", "critical"]
TripAlertStatus = Literal["open", "resolved", "dismissed"]
TripAlertClosingStatus = Literal["resolved", "dismissed"]
ApprovalAction = Literal["confirm", "cancel"]

DEFAULT_TRIP_LIST_LIMIT = 20
MAX_TRIP_LIST_LIMIT = 50

PUBLIC_TRACE_NODES = frozenset(
    {
        "assistant_chat_respond",
        "assistant_chat_tools",
        "guard_context",
        "validate",
        "review",
        "revise",
        "finish",
        "planner",
        "memory_read",
        "memory_write",
        "confirmed_save",
        "intake",
        "intake_input",
        "extract_profile",
        "schema_validation",
        "route_profile",
        "intake_error",
        "model_configuration",
        "plan",
        "resume",
        "respond",
        "gather_facts",
        "draft_itinerary",
        "enrich_slots",
        "validate_draft",
        "persist_itinerary",
        "planning_review",
        "edit_itinerary",
        "safety_reviewer",
        "budget_checker",
        "local_expert",
        "narration_retrieve",
        "narration_generate",
        "narration_check",
        "narration_configuration",
        "trip_suggestions",
        "select_suggestions",
        "trip_assistant_generate",
        "trip_companion_agent",
        "trip_companion_tool",
        "trip_companion_compact",
        "approval",
        "compaction",
        "incident",
        "narrate",
    }
)
PUBLIC_TRACE_CODES = frozenset(
    {
        "timeout",
        "unavailable",
        "not_found",
        "invalid_data",
        "permission_denied",
        "conflict",
        "approval_required",
    }
)


class TraceSummaryItem(BaseModel):
    event_id: UUID
    run_id: UUID | None
    feature: TraceFeature = "unknown"
    node: str | None
    event_type: TraceEventType
    status: TraceStatus | None
    duration_ms: float | None = Field(ge=0, allow_inf_nan=False)
    code: TraceErrorCode | None
    created_at: datetime
    summary: TraceSummaryEvent | None = None

    @classmethod
    def from_event(cls, event: TraceEventModel) -> "TraceSummaryItem":
        payload = event.payload if isinstance(event.payload, dict) else {}
        status = payload.get("status")
        code = payload.get("code")
        raw_duration = payload.get("duration_ms")
        try:
            duration = (
                float(raw_duration)
                if isinstance(raw_duration, (int, float)) and not isinstance(raw_duration, bool)
                else None
            )
        except OverflowError:
            duration = None
        try:
            run_id = UUID(event.run_id)
        except (TypeError, ValueError):
            run_id = None
        return cls.model_validate(
            {
                "event_id": event.event_id,
                "run_id": run_id,
                "feature": safe_trace_feature(getattr(event, "feature", None)),
                "node": event.node if event.node in PUBLIC_TRACE_NODES else None,
                "event_type": event.event_type,
                "status": status
                if isinstance(status, str) and status in ("success", "error", "unavailable")
                else None,
                "duration_ms": duration
                if duration is not None and duration >= 0 and math.isfinite(duration)
                else None,
                "code": code if isinstance(code, str) and code in PUBLIC_TRACE_CODES else None,
                "created_at": event.created_at,
                "summary": project_trace_summary_event(event).model_copy(
                    update={
                        "node": event.node if event.node in PUBLIC_TRACE_NODES else "unknown",
                        "duration_ms": duration
                        if duration is not None and duration >= 0 and math.isfinite(duration)
                        else None,
                    }
                )
                if run_id is not None
                else None,
            }
        )


class TracePageResponse(BaseModel):
    items: list[TraceSummaryItem]
    next_cursor: str | None = None


class ResolveTripAlertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: TripAlertClosingStatus


class ConfirmItineraryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    expected_version: int = Field(ge=1, strict=True)
    acknowledge_high_findings: bool = Field(default=False, strict=True)


class UpdateTripRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    expected_version: int = Field(ge=1, strict=True)
    title: str = Field(min_length=1, max_length=255)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return validate_non_blank(value, "title").strip()


class ItineraryEditBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    expected_version: int = Field(ge=1, strict=True)
    slot_id: str = Field(min_length=1, max_length=100)


class NoteItineraryRequest(ItineraryEditBase):
    kind: Literal["note"]
    note: str | None = Field(max_length=300)


class ReplacePoiItineraryRequest(ItineraryEditBase):
    kind: Literal["replace_poi"]
    poi_id: str = Field(min_length=1, max_length=100)


class RescheduleItineraryRequest(ItineraryEditBase):
    kind: Literal["reschedule"]
    start_time: time
    end_time: time

    @field_validator("start_time", "end_time")
    @classmethod
    def require_local_time(cls, value: time) -> time:
        if value.tzinfo is not None:
            raise ValueError("Use local destination time without a timezone")
        return value


class AddSlotItineraryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    slot_role: SlotRole | None = None

    expected_version: int = Field(ge=1, strict=True)
    kind: Literal["add_slot"]
    day_number: int = Field(ge=1, le=5, strict=True)
    poi_id: str = Field(min_length=1, max_length=100)
    start_time: time
    end_time: time
    slot_id: str | None = Field(default=None, min_length=1, max_length=100)
    note: str | None = Field(default=None, max_length=300)

    @field_validator("start_time", "end_time")
    @classmethod
    def require_local_time(cls, value: time) -> time:
        if value.tzinfo is not None:
            raise ValueError("Use local destination time without a timezone")
        return value


class RemoveSlotItineraryRequest(ItineraryEditBase):
    kind: Literal["remove_slot"]


class UpdateSlotItineraryRequest(ItineraryEditBase):
    kind: Literal["update_slot"]
    slot_role: SlotRole | None = None
    poi_id: str | None = Field(default=None, min_length=1, max_length=100)
    start_time: time | None = None
    end_time: time | None = None
    note: str | None = Field(default=None, max_length=300)

    @field_validator("start_time", "end_time")
    @classmethod
    def require_local_time(cls, value: time | None) -> time | None:
        if value is not None and value.tzinfo is not None:
            raise ValueError("Use local destination time without a timezone")
        return value


PatchItineraryRequest = Annotated[
    NoteItineraryRequest
    | ReplacePoiItineraryRequest
    | RescheduleItineraryRequest
    | AddSlotItineraryRequest
    | RemoveSlotItineraryRequest
    | UpdateSlotItineraryRequest,
    Field(discriminator="kind"),
]


class UpdateCompletedSlotsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    expected_version: int = Field(ge=1, strict=True)
    slot_id: str = Field(min_length=1, max_length=100)
    completed: bool = True


class CompletedSlotsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    version: int = Field(ge=1)
    completed_slot_ids: list[str]


class PatchItineraryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    candidate: ItineraryDTO
    validation: ValidationResult
    applied: bool
    version: int = Field(ge=1)


TargetDayInt = Annotated[int, Field(ge=1, le=5, strict=True)]


class ReplanItineraryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    lodging_mode: LodgingMode | None = None
    accommodation_poi_id: str | None = Field(default=None, min_length=1, max_length=100)
    drop_off_or_checkin_before_sightseeing: bool | None = None

    expected_version: int = Field(ge=1, strict=True)
    budget_total_vnd: int | None = Field(default=None, ge=1, strict=True)
    session_constraint_ids: tuple[UUID, ...] = Field(default_factory=tuple, max_length=20)
    instruction: str | None = Field(default=None, max_length=1000)
    preferences: tuple[ReplanPreference, ...] = Field(default_factory=tuple, max_length=8)
    target_days: tuple[TargetDayInt, ...] = Field(default_factory=tuple, max_length=5)
    must_include_poi_ids: tuple[str, ...] = Field(default_factory=tuple, max_length=10)
    must_exclude_poi_ids: tuple[str, ...] = Field(default_factory=tuple, max_length=20)

    @field_validator("target_days")
    @classmethod
    def validate_target_days(cls, values: tuple[int, ...]) -> tuple[int, ...]:
        if any(day < 1 or day > 5 for day in values):
            raise ValueError("target_days values must be between 1 and 5")
        if len(set(values)) != len(values):
            raise ValueError("target_days must be unique")
        return values

    @field_validator("must_include_poi_ids", "must_exclude_poi_ids")
    @classmethod
    def validate_poi_ids(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        cleaned = tuple(value.strip() for value in values)
        if any(not value for value in cleaned):
            raise ValueError("POI IDs must not be empty")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("POI IDs must be unique")
        return cleaned

    @model_validator(mode="after")
    def validate_replan_input(self) -> "ReplanItineraryRequest":
        if (
            not self.instruction
            and not self.preferences
            and not self.target_days
            and not self.must_include_poi_ids
            and not self.must_exclude_poi_ids
            and not self.session_constraint_ids
            and self.lodging_mode is None
            and self.accommodation_poi_id is None
            and self.drop_off_or_checkin_before_sightseeing is None
            and self.budget_total_vnd is None
        ):
            raise ValueError("At least one replan constraint or instruction is required")
        if self.lodging_mode == "selected" and not self.accommodation_poi_id:
            raise ValueError("Selected lodging requires accommodation_poi_id")
        if self.accommodation_poi_id and self.lodging_mode in {"none", "auto"}:
            raise ValueError("accommodation_poi_id requires selected lodging mode")
        if set(self.must_include_poi_ids) & set(self.must_exclude_poi_ids):
            raise ValueError("must_include_poi_ids and must_exclude_poi_ids must be disjoint")
        if len(set(self.preferences)) != len(self.preferences):
            raise ValueError("Replan preferences must be unique")
        groups = (
            {"weather_rain", "weather_wind", "weather_sunny"},
            {"indoor", "outdoor"},
            {"relaxed", "packed"},
        )
        for group in groups:
            if len(group.intersection(self.preferences)) > 1:
                raise ValueError("Replan preferences conflict within a section")
        return self


class TripResponse(BaseModel):
    """Trip metadata for mobile; never carries user_id or raw state_json."""

    model_config = ConfigDict(extra="forbid", frozen=True, from_attributes=True)

    trip_id: UUID
    destination_id: DestinationId | None
    requested_destination: str | None
    title: str | None
    start_date: date | None
    end_date: date | None
    status: TripStatus
    version: int = Field(ge=1)
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    profile: dict[str, Any] | None = None
    itinerary: ItineraryDTO | None = None
    validation: ValidationResult | None = None
    planning_profile: TripProfile | None = None
    memory_context: PlannerMemoryContext | None = None
    planner_rounds: int | None = None
    weather_status: dict[str, Literal["available", "unavailable"]] | None = None
    itinerary_confirmation: Literal["draft", "confirmed"] | None = None
    completed_slot_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def extract_state_fields(cls, data: Any) -> Any:
        state_json: dict[str, Any] = {}
        if isinstance(data, dict):
            raw_state = data.get("state_json")
            if isinstance(raw_state, dict):
                state_json = raw_state
        elif hasattr(data, "state_json"):
            raw_state = getattr(data, "state_json", None)
            if isinstance(raw_state, dict):
                state_json = raw_state

        profile_val: Any = None
        if "profile" in state_json and isinstance(state_json["profile"], dict):
            profile_val = state_json["profile"]
        elif hasattr(state_json.get("profile"), "model_dump"):
            profile_val = state_json["profile"].model_dump(mode="json")

        itin_node = state_json.get("itinerary")
        raw_itin: Any = None
        raw_val: Any = None
        planner_rounds: int | None = None
        weather_status: dict[str, Literal["available", "unavailable"]] | None = None
        itinerary_confirmation: Literal["draft", "confirmed"] | None = None
        completed_slot_ids: list[str] = []

        if isinstance(itin_node, dict):
            if "itinerary" in itin_node:
                raw_itin = itin_node.get("itinerary")
                raw_val = itin_node.get("validation")
                planner_rounds = itin_node.get("planner_rounds")
                weather_status = itin_node.get("weather_status")
            elif "days" in itin_node:
                raw_itin = itin_node
                raw_val = state_json.get("validation")
                planner_rounds = state_json.get("planner_rounds")
                weather_status = state_json.get("weather_status")
        itinerary_confirmation = state_json.get("itinerary_confirmation")
        raw_completed_slot_ids = state_json.get("completed_slot_ids")
        if isinstance(raw_completed_slot_ids, list):
            completed_slot_ids = [item for item in raw_completed_slot_ids if isinstance(item, str)]

        if not isinstance(planner_rounds, int):
            planner_rounds = None
        if not isinstance(weather_status, dict):
            weather_status = None
        else:
            weather_status = {
                str(k): v for k, v in weather_status.items() if v in ("available", "unavailable")
            }
        if itinerary_confirmation not in ("draft", "confirmed"):
            itinerary_confirmation = None

        itinerary_dto: ItineraryDTO | None = None
        if isinstance(raw_itin, dict):
            try:
                itinerary_dto = ItineraryDTO.model_validate(raw_itin)
            except ValidationError:
                itinerary_dto = None

        validation_dto: ValidationResult | None = None
        if isinstance(raw_val, dict):
            try:
                validation_dto = ValidationResult.model_validate(raw_val)
            except ValidationError:
                validation_dto = None

        planning_profile = memory_context = None
        if isinstance(itin_node, dict) and itinerary_dto is not None:
            try:
                planning_profile = TripProfile.model_validate(itin_node["planning_profile"])
            except (KeyError, ValidationError):
                pass
            try:
                memory_context = PlannerMemoryContext.model_validate(itin_node["memory_context"])
            except (KeyError, ValidationError):
                pass
        if not isinstance(data, dict):
            existing_profile = getattr(data, "profile", None)
            existing_itinerary = getattr(data, "itinerary", None)
            existing_validation = getattr(data, "validation", None)
            existing_planner_rounds = getattr(data, "planner_rounds", None)
            existing_weather_status = getattr(data, "weather_status", None)
            existing_completed_slot_ids = getattr(data, "completed_slot_ids", None)
            return {
                "trip_id": getattr(data, "trip_id", None),
                "destination_id": getattr(data, "destination_id", None),
                "requested_destination": getattr(data, "requested_destination", None),
                "title": getattr(data, "title", None),
                "start_date": getattr(data, "start_date", None),
                "end_date": getattr(data, "end_date", None),
                "status": getattr(data, "status", None),
                "version": getattr(data, "version", None),
                "created_at": getattr(data, "created_at", None),
                "updated_at": getattr(data, "updated_at", None),
                "expires_at": getattr(data, "expires_at", None),
                "planning_profile": planning_profile,
                "memory_context": memory_context,
                "profile": profile_val if existing_profile is None else existing_profile,
                "itinerary": (itinerary_dto if existing_itinerary is None else existing_itinerary),
                "validation": (
                    validation_dto if existing_validation is None else existing_validation
                ),
                "planner_rounds": (
                    planner_rounds if existing_planner_rounds is None else existing_planner_rounds
                ),
                "weather_status": (
                    weather_status if existing_weather_status is None else existing_weather_status
                ),
                "itinerary_confirmation": (
                    itinerary_confirmation
                    if getattr(data, "itinerary_confirmation", None) is None
                    else getattr(data, "itinerary_confirmation")
                ),
                "completed_slot_ids": (
                    completed_slot_ids
                    if existing_completed_slot_ids is None
                    else existing_completed_slot_ids
                ),
            }
        else:
            copied = dict(data)
            copied.setdefault("planning_profile", planning_profile)
            copied.setdefault("memory_context", memory_context)
            copied.setdefault("profile", profile_val)
            copied.setdefault("itinerary", itinerary_dto)
            copied.setdefault("validation", validation_dto)
            copied.setdefault("planner_rounds", planner_rounds)
            copied.setdefault("weather_status", weather_status)
            copied.setdefault("itinerary_confirmation", itinerary_confirmation)
            copied.setdefault("completed_slot_ids", completed_slot_ids)
            return copied


class TripListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[TripResponse]
    # Opaque keyset cursor for the next page; null when this is the last page.
    next_cursor: str | None = None


class TripAlertResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, from_attributes=True)

    trip_alert_id: UUID
    trip_id: UUID
    destination_id: DestinationId
    alert_type: str
    severity: TripAlertSeverity
    message: str
    source_ref: str | None
    status: TripAlertStatus
    created_at: datetime
    resolved_at: datetime | None


class TripAlertListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[TripAlertResponse]


class TripSummaryResponse(BaseModel):
    """Derived snapshot; trip_states.state_json stays the source of truth."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: UUID
    destination_id: DestinationId
    summary: str
    generated_from_version: int = Field(ge=1)
    current_version: int = Field(ge=1)
    is_stale: bool
    created_at: datetime
