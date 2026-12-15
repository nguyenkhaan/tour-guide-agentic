import base64
import binascii
import json
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from time import perf_counter
from typing import Any

from fastapi import HTTPException
from fastapi import status as http_status
from pydantic import ValidationError
from sqlalchemy import ColumnElement, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import Actor, AuthenticatedRunContext
from src.agentic.tools.get_weather_forecast.contract import (
    is_within_forecast_window,
    summarize_weather_day,
    unavailable_weather_day,
)
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.planning.graph import get_planner_resources
from src.agentic.workflows.planning.nodes.enrich_slots import OUTDOOR_TAGS, TOOL_MODE, travel_mode
from src.agentic.workflows.planning.nodes.validate_draft import _restrictions
from src.agentic.workflows.trip.contract import (
    TripCommand,
    TripWorkflowDeps,
    TripWorkflowResult,
)
from src.agentic.workflows.trip.graph import create_trip_workflow
from src.models.approval_records import ApprovalRecordModel
from src.models.audit_access_logs import AuditAccessLogModel
from src.models.trace_events import TraceEventModel
from src.models.trip_alerts import TripAlertModel
from src.models.trip_states import TripStateModel
from src.models.trip_summaries import TripSummaryModel
from src.modules.trip.trip_dto import (
    ApprovalAction,
    CompletedSlotsResponse,
    ItineraryCandidate,
    PatchItineraryRequest,
    PatchItineraryResponse,
    TraceSummaryResponse,
    TripAlertClosingStatus,
    TripAlertSeverity,
    TripAlertStatus,
    TripResponse,
    TripStatus,
    UpdateCompletedSlotsRequest,
)
from src.modules.trip.trip_dto import (
    project_trace_summary_event as _trace_summary_event,
)
from src.services.itinerary_validator import ItineraryValidator
from src.services.poi_pricing import quote_ticket_price
from src.shared.itinerary_dto import ItineraryDTO, SlotDTO, ValidationResult
from src.shared.trip_profile_dto import get_enabled_destination_ids
from src.shared.trip_state_dto import CheckpointReason, TripState

MAX_TRACE_EVENTS = 500
# Always reload rows from the database: the session may already hold an older
# copy of the same trip, and a stale version would defeat compare-and-swap.
FRESH_ROWS = {"populate_existing": True}


@dataclass(frozen=True, slots=True)
class TripChoiceSummary:
    """Minimal summary projection for assistant_chat trip selection (never loads state_json)."""

    trip_id: uuid.UUID
    title: str | None
    destination_id: str
    start_date: date | None
    end_date: date | None
    updated_at: datetime


def _ensure_supported_destination(destination_id: str | None) -> None:
    if destination_id is not None and destination_id not in get_enabled_destination_ids():
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Destination is not supported",
        )


def _owned_active_trip(user_id: str, trip_id: uuid.UUID) -> tuple[ColumnElement[bool], ...]:
    return (
        TripStateModel.trip_id == trip_id,
        TripStateModel.user_id == user_id,
        TripStateModel.deleted_at.is_(None),
        TripStateModel.expires_at > func.now(),
    )


def encode_trip_cursor(updated_at: datetime, trip_id: uuid.UUID, *, kind: str = "trips") -> str:
    ts = updated_at if updated_at.tzinfo is not None else updated_at.replace(tzinfo=UTC)
    raw = json.dumps(
        {"k": kind, "ts": ts.astimezone(UTC).isoformat(), "id": str(trip_id)},
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_trip_cursor(token: str, *, kind: str = "trips") -> tuple[datetime, uuid.UUID]:
    invalid = HTTPException(status_code=422, detail="Invalid pagination cursor")
    if not token or not token.isascii() or len(token) > 512 or len(token) % 4 == 1:
        raise invalid
    padded = token + ("=" * ((4 - (len(token) % 4)) % 4))
    try:
        payload = json.loads(
            base64.b64decode(padded.encode("ascii"), altchars=b"-_", validate=True)
        )
        if not isinstance(payload, dict) or payload.get("k") != kind:
            raise ValueError("Cursor kind mismatch")
        ts_raw, id_raw = payload.get("ts"), payload.get("id")
        if not isinstance(ts_raw, str) or not isinstance(id_raw, str):
            raise ValueError("Missing cursor fields")
        parsed_ts = datetime.fromisoformat(ts_raw)
        if parsed_ts.tzinfo is None:
            raise ValueError("Cursor timestamp must include timezone")
        return parsed_ts.astimezone(UTC), uuid.UUID(id_raw)
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        raise invalid from None


class TripService:
    """Owner-scoped persistence for trip state and its child records.

    ``user_id`` always comes from the validated JWT ``sub``. Every query filters
    by it, and child rows also filter by the trip's ``destination_id``. Each
    write method is one use case and commits on success. Errors are raised as
    ``HTTPException``; the global handler in ``main.py`` turns them into the
    D-17 envelope. A statement that may break a database rule runs inside a
    savepoint, so a violation rolls back only that statement and keeps other
    pending work (for example trace events) in the session. A missing or
    foreign trip is reported as 404.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ------------------------------------------------------------------ trip state

    async def create_trip(
        self,
        user_id: str,
        *,
        destination_id: str | None = None,
        requested_destination: str | None = None,
        title: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        status: TripStatus = "draft",
        state_json: Mapping[str, Any] | None = None,
    ) -> TripStateModel:
        _ensure_supported_destination(destination_id)
        trip = TripStateModel(
            user_id=user_id,
            destination_id=destination_id,
            requested_destination=requested_destination,
            title=title,
            start_date=start_date,
            end_date=end_date,
            status=status,
            version=1,
            state_json=dict(state_json or {}),
        )
        try:
            async with self._session.begin_nested():
                self._session.add(trip)
                await self._session.flush()
        except IntegrityError:
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Trip data is invalid",
            ) from None
        await self._session.refresh(trip)
        await self._session.commit()
        return trip

    async def _lock_active_trip(self, user_id: str, trip_id: uuid.UUID) -> TripStateModel | None:
        return await self._session.scalar(
            select(TripStateModel)
            .where(*_owned_active_trip(user_id, trip_id))
            .with_for_update()
            .execution_options(**FRESH_ROWS)
        )

    async def apply_itinerary_candidate(
        self,
        user_id: str,
        candidate: ItineraryCandidate,
        *,
        acknowledge_high_findings: bool = False,
    ) -> TripResponse:
        """Apply a validated itinerary candidate inside the caller's active transaction (NO commit).

        Only called by ``ItineraryProposalService.confirm`` after ownership, digest, expiry,
        and dependency checks have succeeded. Never invokes planner/model/external tools.
        """
        _ensure_supported_destination(candidate.destination_id)
        if candidate.validation.status == "invalid":
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Itinerary candidate is invalid",
            )
        if candidate.review.has_high_findings and not acknowledge_high_findings:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="High review findings require explicit acknowledgement",
            )

        context = candidate.memory_context
        if context is not None:
            # Session-only constraints never persist to trip_states.
            overrides: dict[str, Any] = {"session_constraint_count": 0}
            if context.pace_source == "session":
                overrides.update(
                    pace_source="unset",
                    effective_pace=None,
                    max_activity_minutes_per_day=None,
                    max_walking_distance_m_per_day=None,
                )
            context = context.model_copy(update=overrides)

        planning_profile = candidate.profile.model_copy(
            update={
                "lodging": candidate.profile.planning_lodging(),
                "pace": context.effective_pace
                if context and context.effective_pace
                else candidate.profile.pace,
            }
        )
        review_reports = [report.model_dump(mode="json") for report in candidate.review.reports]

        if candidate.operation == "create":
            trip_id = candidate.candidate_id
            itinerary_dto = candidate.itinerary.model_copy(update={"trip_id": str(trip_id)})
            itinerary_payload: dict[str, Any] = {
                "planning_profile": planning_profile.model_dump(mode="json"),
                "memory_context": context.model_dump(mode="json") if context else None,
                "run_id": str(candidate.run_id),
                "planner_rounds": candidate.planner_rounds,
                "weather_status": {
                    day.isoformat(): status for day, status in candidate.weather_status.items()
                },
                "itinerary": itinerary_dto.model_dump(mode="json"),
                "validation": candidate.validation.model_dump(mode="json"),
            }
            if candidate.review.has_high_findings:
                itinerary_payload["review_acknowledgement"] = {
                    "state_version": 1,
                    "review_round": candidate.review.review_round,
                }
            state = TripState(
                profile=candidate.profile,
                itinerary=itinerary_payload,
                itinerary_confirmation="confirmed",
                review_round=candidate.review.review_round,
                review_reports=review_reports,
            )
            trip = TripStateModel(
                trip_id=trip_id,
                user_id=user_id,
                destination_id=candidate.destination_id,
                title=candidate.title,
                start_date=candidate.profile.start_date,
                end_date=candidate.profile.end_date,
                status="planned",
                version=1,
                state_json=state.model_dump(mode="json"),
            )
            try:
                async with self._session.begin_nested():
                    self._session.add(trip)
                    await self._session.flush()
            except IntegrityError:
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Trip candidate could not be created",
                ) from None
            await self._session.refresh(trip)
            return TripResponse.model_validate(trip)

        # Update existing trip atomically with OCC and UC-04 protections.
        if candidate.target_trip_id is None or candidate.base_version is None:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Update candidate requires target trip and base version",
            )
        existing_trip = await self._lock_active_trip(user_id, candidate.target_trip_id)
        if existing_trip is None:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Target trip no longer exists or is unavailable",
            )
        if existing_trip.version != candidate.base_version:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip state has changed; reload it and try again",
            )
        if existing_trip.destination_id != candidate.destination_id:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip destination mismatch",
            )
        try:
            existing_state = TripState.model_validate(dict(existing_trip.state_json or {}))
        except ValidationError:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip state is incompatible",
            ) from None
        if existing_state.pending_decision is not None:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Resolve the pending trip decision before applying itinerary changes",
            )

        candidate_slot_ids = {
            slot.slot_id for day in candidate.itinerary.days for slot in day.slots
        }
        if any(slot_id not in candidate_slot_ids for slot_id in existing_state.completed_slot_ids):
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Completed slots must be preserved when applying itinerary changes",
            )
        confirmed_booking_pois = {
            str(booking.get("poi_id"))
            for booking in existing_state.bookings
            if booking.get("status") == "confirmed" and booking.get("poi_id")
        }
        if confirmed_booking_pois:
            candidate_poi_ids = {
                slot.poi_id for day in candidate.itinerary.days for slot in day.slots
            }
            if any(poi_id not in candidate_poi_ids for poi_id in confirmed_booking_pois):
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Confirmed bookings must be preserved when applying itinerary changes",
                )

        itinerary_dto = candidate.itinerary.model_copy(
            update={"trip_id": str(candidate.target_trip_id)}
        )
        itinerary_payload = {
            "planning_profile": planning_profile.model_dump(mode="json"),
            "memory_context": context.model_dump(mode="json") if context else None,
            "run_id": str(candidate.run_id),
            "planner_rounds": candidate.planner_rounds,
            "weather_status": {
                day.isoformat(): status for day, status in candidate.weather_status.items()
            },
            "itinerary": itinerary_dto.model_dump(mode="json"),
            "validation": candidate.validation.model_dump(mode="json"),
        }
        if candidate.review.has_high_findings:
            itinerary_payload["review_acknowledgement"] = {
                "state_version": candidate.base_version + 1,
                "review_round": candidate.review.review_round,
            }
        updated_state = existing_state.model_copy(
            update={
                "profile": candidate.profile,
                "itinerary": itinerary_payload,
                "itinerary_confirmation": "confirmed",
                "review_round": candidate.review.review_round,
                "review_reports": review_reports,
            }
        )
        updated_trip = await self.update_trip_state(
            user_id,
            candidate.target_trip_id,
            expected_version=candidate.base_version,
            state_json=updated_state.model_dump(mode="json"),
            status="planned",
            title=candidate.title,
            destination_id=candidate.destination_id,
            start_date=candidate.profile.start_date,
            end_date=candidate.profile.end_date,
            commit=False,
        )
        return TripResponse.model_validate(updated_trip)

    async def get_trip(self, user_id: str, trip_id: uuid.UUID) -> TripStateModel:
        trip = await self._session.scalar(
            select(TripStateModel)
            .where(*_owned_active_trip(user_id, trip_id))
            .execution_options(**FRESH_ROWS)
        )
        if trip is None:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Trip not found",
            )
        return trip

    async def confirm_itinerary(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        *,
        expected_version: int,
        acknowledge_high_findings: bool = False,
    ) -> TripStateModel:
        """Atomically promote a valid planner draft to the confirmed trip state."""
        trip = await self.get_trip(user_id, trip_id)
        if trip.version != expected_version:
            await self._session.rollback()
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip version conflict",
            )
        try:
            state = TripState.model_validate(dict(trip.state_json or {}))
        except ValidationError:
            await self._session.rollback()
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip state is incompatible",
            ) from None
        if state.itinerary is None:
            await self._session.rollback()
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip has no itinerary draft",
            )
        validation = state.itinerary.get("validation")
        if not isinstance(validation, dict) or validation.get("status") == "invalid":
            await self._session.rollback()
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Itinerary draft is invalid",
            )
        from src.shared.review_dto import ReviewReportResponse

        try:
            reports = tuple(
                ReviewReportResponse.model_validate(item) for item in state.review_reports
            )
        except ValueError:
            await self._session.rollback()
            raise HTTPException(409, "Trip review state is invalid") from None
        has_high = any(
            finding.severity == "high" for report in reports for finding in report.findings
        )
        if has_high and not acknowledge_high_findings:
            await self._session.rollback()
            raise HTTPException(409, "High review findings require explicit acknowledgement")
        itinerary_state = dict(state.itinerary)
        if has_high:
            itinerary_state["review_acknowledgement"] = {
                "state_version": expected_version,
                "review_round": state.review_round,
            }
        confirmed_state = state.model_copy(
            update={"itinerary_confirmation": "confirmed", "itinerary": itinerary_state}
        )
        return await self.update_trip_state(
            user_id,
            trip_id,
            expected_version=expected_version,
            state_json=confirmed_state.model_dump(mode="json"),
            status="planned",
            destination_id=trip.destination_id,
        )

    async def update_completed_slots(
        self, user_id: str, trip_id: uuid.UUID, body: UpdateCompletedSlotsRequest
    ) -> CompletedSlotsResponse:
        trip = await self.get_trip(user_id, trip_id)
        version, destination_id = trip.version, trip.destination_id
        try:
            state = TripState.model_validate(dict(trip.state_json or {}))
            if state.itinerary is None:
                raise ValueError("Missing itinerary")
            itinerary = ItineraryDTO.model_validate(state.itinerary["itinerary"])
        except (ValidationError, KeyError, ValueError):
            await self._session.rollback()
            raise HTTPException(409, "Trip has no compatible itinerary") from None
        await self._session.rollback()
        if version != body.expected_version:
            raise HTTPException(409, "Trip version conflict")
        if state.pending_decision is not None:
            raise HTTPException(409, "Resolve the pending trip decision before editing")

        valid_slot_ids = {slot.slot_id for day in itinerary.days for slot in day.slots}
        if body.slot_id not in valid_slot_ids:
            raise HTTPException(404, "Itinerary slot not found")

        updated_ids = list(state.completed_slot_ids)
        if body.completed:
            if body.slot_id not in updated_ids:
                updated_ids.append(body.slot_id)
        else:
            updated_ids = [item for item in updated_ids if item != body.slot_id]

        updated_state = state.model_copy(update={"completed_slot_ids": updated_ids})
        updated = await self.update_trip_state(
            user_id,
            trip_id,
            expected_version=version,
            state_json=updated_state.model_dump(mode="json"),
            destination_id=destination_id,
        )
        return CompletedSlotsResponse(
            trip_id=trip_id,
            version=updated.version,
            completed_slot_ids=updated_ids,
        )

    async def patch_itinerary(
        self, user_id: str, trip_id: uuid.UUID, body: PatchItineraryRequest
    ) -> PatchItineraryResponse:
        trip = await self.get_trip(user_id, trip_id)
        version, destination_id = trip.version, trip.destination_id
        try:
            state = TripState.model_validate(dict(trip.state_json or {}))
            if state.itinerary is None:
                raise ValueError("Missing itinerary")
            itinerary = ItineraryDTO.model_validate(state.itinerary["itinerary"])
            validation = ValidationResult.model_validate(state.itinerary["validation"])
        except (ValidationError, KeyError, ValueError):
            await self._session.rollback()
            raise HTTPException(409, "Trip has no compatible itinerary") from None
        await self._session.rollback()
        if version != body.expected_version:
            raise HTTPException(409, "Trip version conflict")
        if destination_id is None or itinerary.destination_id != destination_id:
            raise HTTPException(409, "Trip destination mismatch")
        if state.pending_decision is not None:
            raise HTTPException(409, "Resolve the pending trip decision before editing")

        days = list(itinerary.days)
        if body.kind == "add_slot":
            day_matches = [di for di, day in enumerate(days) if day.day_number == body.day_number]
            if len(day_matches) != 1:
                raise HTTPException(404, "Itinerary day not found")
            day_index = day_matches[0]
            slots = list(days[day_index].slots)
            slot_index = -1
        else:
            matches = [
                (di, si)
                for di, day in enumerate(days)
                for si, slot in enumerate(day.slots)
                if slot.slot_id == body.slot_id
            ]
            if len(matches) != 1:
                raise HTTPException(404, "Itinerary slot not found")
            if body.slot_id in state.completed_slot_ids:
                raise HTTPException(409, "Completed slots cannot be edited")
            day_index, slot_index = matches[0]
            slots = list(days[day_index].slots)
            slot = slots[slot_index]
            if slot.destination_id != destination_id or not slot.poi_id.startswith(
                destination_id + ":poi:"
            ):
                raise HTTPException(409, "Trip destination mismatch")

        context = AuthenticatedRunContext(
            user_id=user_id, trip_id=trip_id, destination_id=destination_id
        )
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        trace = TraceRecorder(context, buffer)
        started = perf_counter()
        note_only_update = body.kind == "note" or (
            body.kind == "update_slot"
            and body.poi_id is None
            and body.start_time is None
            and body.end_time is None
        )
        requires_validation = not note_only_update
        try:
            if body.kind == "note" or (
                body.kind == "update_slot"
                and body.poi_id is None
                and body.start_time is None
                and body.end_time is None
            ):
                slots[slot_index] = slots[slot_index].model_copy(update={"note": body.note})
            else:
                resources = get_planner_resources()

                async def read(name: str, arguments: dict[str, Any]) -> Any:
                    return await resources.tools.invoke(
                        name, arguments, context=context, trace=trace, node="edit_itinerary"
                    )

                async def apply_poi_fields(slot_obj: SlotDTO, poi_id: str) -> SlotDTO:
                    poi = await read("get_poi", {"poi_id": poi_id})
                    quote = (
                        quote_ticket_price(poi, state.profile.travelers)
                        if state.profile and state.profile.travelers
                        else None
                    )
                    known_price = quote is not None and quote.status == "verified"
                    return slot_obj.model_copy(
                        update={
                            "poi_id": poi.poi_id,
                            "poi_name": poi.name_vi,
                            "cost_vnd": quote.total_vnd if quote else None,
                            "cost_source": "poi_catalog" if known_price else None,
                            "price_status": "verified" if known_price else "unverified",
                            "opening_hours": poi.opening_hours,
                            "opening_hours_status": poi.opening_hours_status,
                            "is_outdoor": bool(set(poi.tags) & OUTDOOR_TAGS),
                        }
                    )

                async def recompute_leg(index: int) -> None:
                    if index < 0 or index >= len(slots):
                        return
                    current = slots[index]
                    if current.slot_id in state.completed_slot_ids:
                        raise HTTPException(409, "Completed slots cannot be edited")
                    if index == 0:
                        slots[0] = current.model_copy(
                            update={
                                "travel_minutes_from_prev": 0,
                                "travel_status": "verified",
                                "travel_mode": None,
                                "travel_distance_m_from_prev": None,
                                "walking_distance_m_from_prev": None,
                            }
                        )
                        return
                    mode = current.travel_mode or (
                        travel_mode(state.profile) if state.profile else "driving-car"
                    )
                    leg = await read(
                        "get_travel_time",
                        {
                            "from_poi_id": slots[index - 1].poi_id,
                            "to_poi_id": current.poi_id,
                            "mode": TOOL_MODE[mode],
                        },
                    )
                    slots[index] = current.model_copy(
                        update={
                            "travel_minutes_from_prev": leg.minutes,
                            "travel_status": "verified",
                            "travel_mode": mode,
                            "travel_distance_m_from_prev": round(leg.distance_meters),
                            "walking_distance_m_from_prev": round(leg.distance_meters)
                            if mode == "foot-walking"
                            else None,
                        }
                    )

                if body.kind == "reschedule":
                    slots[slot_index] = slots[slot_index].model_copy(
                        update={"start_time": body.start_time, "end_time": body.end_time}
                    )
                elif body.kind == "replace_poi":
                    slots[slot_index] = await apply_poi_fields(slots[slot_index], body.poi_id)
                    for index in (slot_index, slot_index + 1):
                        if index > 0:
                            await recompute_leg(index)
                elif body.kind == "update_slot":
                    updated_slot = slots[slot_index]
                    if body.poi_id is not None:
                        updated_slot = await apply_poi_fields(updated_slot, body.poi_id)
                    time_updates: dict[str, Any] = {}
                    if body.start_time is not None:
                        time_updates["start_time"] = body.start_time
                    if body.end_time is not None:
                        time_updates["end_time"] = body.end_time
                    if "note" in body.model_fields_set:
                        time_updates["note"] = body.note
                    if "slot_role" in body.model_fields_set:
                        time_updates["slot_role"] = body.slot_role
                    if time_updates:
                        updated_slot = updated_slot.model_copy(update=time_updates)
                    slots[slot_index] = updated_slot
                    if body.poi_id is not None:
                        for index in (slot_index, slot_index + 1):
                            if index > 0:
                                await recompute_leg(index)
                elif body.kind == "add_slot":
                    poi = await read("get_poi", {"poi_id": body.poi_id})
                    quote = (
                        quote_ticket_price(poi, state.profile.travelers)
                        if state.profile and state.profile.travelers
                        else None
                    )
                    known_price = quote is not None and quote.status == "verified"
                    existing_ids = {s.slot_id for d in itinerary.days for s in d.slots}
                    counter = len(slots) + 1
                    new_slot_id = f"d{body.day_number}-s{counter}"
                    while new_slot_id in existing_ids:
                        counter += 1
                        new_slot_id = f"d{body.day_number}-s{counter}"
                    new_slot = SlotDTO(
                        slot_id=new_slot_id,
                        slot_role=body.slot_role,
                        poi_id=poi.poi_id,
                        poi_name=poi.name_vi,
                        destination_id=poi.destination_id,
                        start_time=body.start_time,
                        end_time=body.end_time,
                        travel_minutes_from_prev=0,
                        travel_status="verified",
                        travel_mode=None,
                        cost_vnd=quote.total_vnd if quote else None,
                        cost_source="poi_catalog" if known_price else None,
                        price_status="verified" if known_price else "unverified",
                        is_outdoor=bool(set(poi.tags) & OUTDOOR_TAGS),
                        opening_hours=poi.opening_hours,
                        opening_hours_status=poi.opening_hours_status,
                        note=body.note,
                    )
                    slots.append(new_slot)
                    slots.sort(key=lambda item: (item.start_time, item.end_time))
                    new_index = next(
                        i for i, item in enumerate(slots) if item.slot_id == new_slot_id
                    )
                    await recompute_leg(new_index)
                    await recompute_leg(new_index + 1)
                else:  # remove_slot
                    slots.pop(slot_index)
                    await recompute_leg(slot_index)

                weather = {}
                zone = resources.destinations.get(destination_id).timezone
                for index, day in enumerate(days):
                    if is_within_forecast_window(zone, day.date):
                        weather[day.date] = await read("get_weather_forecast", {"date": day.date})
                    days[index] = day.model_copy(
                        update={
                            "weather": summarize_weather_day(weather[day.date])
                            if day.date in weather
                            else unavailable_weather_day(day.date)
                        }
                    )
            days[day_index] = days[day_index].model_copy(update={"slots": tuple(slots)})
            candidate = itinerary.model_copy(update={"days": tuple(days)})
            if requires_validation:
                validation = ItineraryValidator(
                    restrictions=list(_restrictions(resources.destinations, destination_id)),
                    weather_forecasts=weather,
                    destination_registry=resources.destinations,
                ).validate(candidate, state.profile)
                await trace.record(
                    node="edit_itinerary",
                    event_type="validator_run",
                    started=started,
                    status="error" if validation.status == "invalid" else "success",
                    metadata={
                        "operation": "itinerary_validator",
                        "decision": validation.status,
                        "violation_refs": tuple(v.rule for v in validation.violations[:16]),
                    },
                )
            await trace.record(
                node="edit_itinerary",
                event_type="workflow_step",
                started=started,
                status="success",
                metadata={"operation": "edit_itinerary", "decision": body.kind},
            )
        except ToolError as error:
            await self._write_edit_trace(events, user_id)
            raise HTTPException(
                404 if error.code == "not_found" else 503, "Itinerary edit facts are unavailable"
            ) from None
        if requires_validation and validation.status == "invalid":
            await self._write_edit_trace(events, user_id)
            return PatchItineraryResponse(
                candidate=candidate, validation=validation, applied=False, version=version
            )
        stored_itinerary = {
            **state.itinerary,
            "itinerary": candidate.model_dump(mode="json"),
            "validation": validation.model_dump(mode="json"),
        }
        if requires_validation:
            stored_itinerary["weather_status"] = {
                day.date.isoformat(): ("available" if day.date in weather else "unavailable")
                for day in candidate.days
            }
        stored = state.model_copy(update={"itinerary": stored_itinerary})
        sink = DatabaseTraceSink(session=self._session, authenticated_subject=user_id)
        for event in events:
            await sink(event)
        updated = await self.update_trip_state(
            user_id,
            trip_id,
            expected_version=version,
            state_json=stored.model_dump(mode="json"),
            destination_id=destination_id,
        )
        return PatchItineraryResponse(
            candidate=candidate, validation=validation, applied=True, version=updated.version
        )

    async def _write_edit_trace(self, events: list[TraceEvent], user_id: str) -> None:
        sink = DatabaseTraceSink(session=self._session, authenticated_subject=user_id)
        for event in events:
            await sink(event)
        await self._session.commit()

    async def list_trips(
        self,
        user_id: str,
        *,
        limit: int,
        destination_id: str | None = None,
        cursor: str | None = None,
    ) -> tuple[Sequence[TripStateModel], str | None]:
        """Newest-updated first, keyset-paginated so later pages stay stable while scrolling."""
        _ensure_supported_destination(destination_id)
        conditions = [
            TripStateModel.user_id == user_id,
            TripStateModel.deleted_at.is_(None),
            TripStateModel.expires_at > func.now(),
        ]
        if destination_id is not None:
            conditions.append(TripStateModel.destination_id == destination_id)
        if cursor is not None:
            cursor_ts, cursor_id = decode_trip_cursor(cursor)
            conditions.append(
                or_(
                    TripStateModel.updated_at < cursor_ts,
                    (TripStateModel.updated_at == cursor_ts) & (TripStateModel.trip_id > cursor_id),
                )
            )
        result = await self._session.scalars(
            select(TripStateModel)
            .where(*conditions)
            .order_by(TripStateModel.updated_at.desc(), TripStateModel.trip_id)
            .limit(limit + 1)
            .execution_options(**FRESH_ROWS)
        )
        rows = result.all()
        page = rows[:limit]
        next_cursor = (
            encode_trip_cursor(page[-1].updated_at, page[-1].trip_id) if len(rows) > limit else None
        )
        return page, next_cursor

    async def search_trip_choices(
        self,
        user_id: str,
        *,
        enabled_destination_ids: Sequence[str],
        query: str = "",
        destination_id: str | None = None,
        cursor: str | None = None,
        limit: int = 5,
        matching_destination_ids: Sequence[str] = (),
    ) -> tuple[list[TripChoiceSummary], str | None]:
        """Paginated owner + enabled-destination summary search for assistant_chat (D-29).

        Never modifies `list_trips` semantics and never selects `state_json` (trip details).
        """
        enabled = tuple(dict.fromkeys(enabled_destination_ids))
        if not enabled:
            return [], None
        if destination_id is not None and destination_id not in enabled:
            return [], None

        conditions: list[ColumnElement[bool]] = [
            TripStateModel.user_id == user_id,
            TripStateModel.deleted_at.is_(None),
            TripStateModel.expires_at > func.now(),
            TripStateModel.destination_id.in_(enabled),
        ]
        if destination_id is not None:
            conditions.append(TripStateModel.destination_id == destination_id)

        needle = query.strip().lower()
        if needle:
            match_clauses: list[ColumnElement[bool]] = [
                func.lower(func.coalesce(TripStateModel.title, "")).contains(needle),
                func.lower(func.coalesce(TripStateModel.destination_id, "")).contains(needle),
            ]
            matched_dests = tuple(d for d in matching_destination_ids if d in enabled)
            if matched_dests:
                match_clauses.append(TripStateModel.destination_id.in_(matched_dests))
            conditions.append(or_(*match_clauses))

        if cursor is not None:
            cursor_ts, cursor_id = decode_trip_cursor(cursor, kind="trip_choices")
            conditions.append(
                or_(
                    TripStateModel.updated_at < cursor_ts,
                    (TripStateModel.updated_at == cursor_ts) & (TripStateModel.trip_id > cursor_id),
                )
            )

        stmt = (
            select(
                TripStateModel.trip_id,
                TripStateModel.title,
                TripStateModel.destination_id,
                TripStateModel.start_date,
                TripStateModel.end_date,
                TripStateModel.updated_at,
            )
            .where(*conditions)
            .order_by(TripStateModel.updated_at.desc(), TripStateModel.trip_id.asc())
            .limit(limit + 1)
            .execution_options(**FRESH_ROWS)
        )
        rows = (await self._session.execute(stmt)).all()
        page_rows = rows[:limit]
        items = [
            TripChoiceSummary(
                trip_id=row.trip_id,
                title=row.title,
                destination_id=str(row.destination_id),
                start_date=row.start_date,
                end_date=row.end_date,
                updated_at=row.updated_at,
            )
            for row in page_rows
            if row.destination_id is not None
        ]
        next_cursor = (
            encode_trip_cursor(items[-1].updated_at, items[-1].trip_id, kind="trip_choices")
            if len(rows) > limit and items
            else None
        )
        return items, next_cursor

    async def update_trip_state(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        *,
        expected_version: int,
        state_json: Mapping[str, Any],
        status: TripStatus | None = None,
        title: str | None = None,
        destination_id: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        commit: bool = True,
    ) -> TripStateModel:
        """Compare-and-swap on ``version``; ``None`` keeps the stored value.

        Two concurrent resumes with the same ``expected_version``: one commits
        ``version + 1``, the other gets HTTP 409.
        """
        _ensure_supported_destination(destination_id)
        conditions = [
            *_owned_active_trip(user_id, trip_id),
            TripStateModel.version == expected_version,
        ]
        values: dict[str, Any] = {
            "state_json": dict(state_json),
            "version": TripStateModel.version + 1,
            "updated_at": func.now(),
        }
        optional_values = {
            "status": status,
            "title": title,
            "start_date": start_date,
            "end_date": end_date,
        }
        values.update({key: value for key, value in optional_values.items() if value is not None})
        if destination_id is not None:
            # destination_id may be set once (draft → chosen), never changed.
            values["destination_id"] = destination_id
            conditions.append(
                or_(
                    TripStateModel.destination_id.is_(None),
                    TripStateModel.destination_id == destination_id,
                )
            )

        statement = (
            update(TripStateModel)
            .where(*conditions)
            .values(**values)
            .returning(TripStateModel)
            .execution_options(synchronize_session=False, **FRESH_ROWS)
        )
        try:
            async with self._session.begin_nested():
                trip = (await self._session.execute(statement)).scalar_one_or_none()
        except IntegrityError:
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Trip data is invalid",
            ) from None

        if trip is None:
            current = await self.get_trip(user_id, trip_id)
            if destination_id is not None and current.destination_id not in (
                None,
                destination_id,
            ):
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Trip destination cannot be changed once it is set",
                )
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip state has changed; reload it and try again",
            )

        if commit:
            await self._session.commit()
        return trip

    async def update_trip_title(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        *,
        expected_version: int,
        title: str,
    ) -> TripStateModel:
        """Compare-and-swap on ``version`` to update only the trip's ``title``."""
        conditions = [
            *_owned_active_trip(user_id, trip_id),
            TripStateModel.version == expected_version,
        ]
        statement = (
            update(TripStateModel)
            .where(*conditions)
            .values(
                title=title.strip(),
                version=TripStateModel.version + 1,
                updated_at=func.now(),
            )
            .returning(TripStateModel)
            .execution_options(synchronize_session=False, **FRESH_ROWS)
        )
        try:
            async with self._session.begin_nested():
                trip = (await self._session.execute(statement)).scalar_one_or_none()
        except IntegrityError:
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Trip data is invalid",
            ) from None

        if trip is None:
            await self.get_trip(user_id, trip_id)
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip state has changed; reload it and try again",
            )

        await self._session.commit()
        return trip

    async def delete_trip(self, user_id: str, trip_id: uuid.UUID) -> None:
        """Soft delete, revoke pending approvals and drop the trip's traces now
        (docs/design/database.md §5.2). The retention job hard-deletes later."""
        deleted = await self._session.scalar(
            update(TripStateModel)
            .where(
                TripStateModel.trip_id == trip_id,
                TripStateModel.user_id == user_id,
                TripStateModel.deleted_at.is_(None),
            )
            .values(deleted_at=func.now(), updated_at=func.now())
            .returning(TripStateModel.trip_id)
        )
        if deleted is None:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Trip not found",
            )

        await self._session.execute(
            update(ApprovalRecordModel)
            .where(
                ApprovalRecordModel.trip_id == trip_id,
                ApprovalRecordModel.user_id == user_id,
                ApprovalRecordModel.status == "pending",
            )
            .values(status="revoked")
        )
        await self._session.execute(
            delete(TraceEventModel).where(
                TraceEventModel.trip_id == trip_id,
                TraceEventModel.user_id == user_id,
            )
        )
        await self._session.commit()

    async def build_run_context(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        *,
        actor: Actor = "planner",
    ) -> AuthenticatedRunContext:
        """Build the agent run context from the stored trip, never from client input."""
        trip = await self.get_trip(user_id, trip_id)
        if trip.destination_id is None:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip has no destination yet",
            )
        return AuthenticatedRunContext(
            user_id=user_id,
            trip_id=trip.trip_id,
            destination_id=trip.destination_id,
            actor=actor,
        )

    # ------------------------------------------------------------------ traces

    async def get_trace_summary(
        self,
        user_id: str,
        *,
        destination_id: str,
        trip_id: uuid.UUID | None = None,
        run_id: str | None = None,
        technical: bool = False,
        actor_role: str = "user",
    ) -> TraceSummaryResponse:
        if technical and actor_role not in {"admin", "operator"}:
            raise HTTPException(status_code=403, detail="Technical trace access is forbidden")
        if trip_id is None and run_id is None:
            raise HTTPException(status_code=422, detail="Provide trip_id or run_id")
        _ensure_supported_destination(destination_id)
        if trip_id is not None:
            if technical:
                trip = await self._session.scalar(
                    select(TripStateModel).where(
                        TripStateModel.trip_id == trip_id,
                        TripStateModel.destination_id == destination_id,
                        TripStateModel.deleted_at.is_(None),
                        TripStateModel.expires_at > func.now(),
                    )
                )
            else:
                trip = await self.get_trip(user_id, trip_id)
            if trip is None or trip.destination_id != destination_id:
                if technical:
                    await self._audit_trace_access(
                        user_id, None, destination_id, str(trip_id), "denied"
                    )
                raise HTTPException(status_code=404, detail="Trace not found")
        active_trip = (
            select(TripStateModel.trip_id)
            .where(
                TripStateModel.trip_id == TraceEventModel.trip_id,
                TripStateModel.user_id == TraceEventModel.user_id,
                TripStateModel.destination_id == destination_id,
                TripStateModel.deleted_at.is_(None),
                TripStateModel.expires_at > func.now(),
            )
            .exists()
        )
        statement = select(TraceEventModel).where(
            TraceEventModel.destination_id == destination_id,
            TraceEventModel.expires_at > func.now(),
            or_(TraceEventModel.trip_id.is_(None), active_trip),
        )
        if not technical:
            statement = statement.where(TraceEventModel.user_id == user_id)
        else:
            statement = statement.where(TraceEventModel.user_id.is_not(None))
        if trip_id is not None:
            statement = statement.where(TraceEventModel.trip_id == trip_id)
        if run_id is not None:
            statement = statement.where(TraceEventModel.run_id == run_id)
        rows = list(
            (
                await self._session.scalars(
                    statement.order_by(
                        TraceEventModel.created_at.desc(), TraceEventModel.event_id.desc()
                    )
                    .limit(MAX_TRACE_EVENTS + 1)
                    .execution_options(**FRESH_ROWS)
                )
            ).all()
        )
        if technical:
            subjects = {row.user_id for row in rows} or {None}
            for subject in subjects:
                await self._audit_trace_access(
                    user_id,
                    subject,
                    destination_id,
                    run_id or str(trip_id),
                    "denied" if run_id is not None and not rows else "allowed",
                )
        if run_id is not None and not rows:
            raise HTTPException(status_code=404, detail="Trace not found")
        truncated = len(rows) > MAX_TRACE_EVENTS
        items = [_trace_summary_event(row) for row in reversed(rows[:MAX_TRACE_EVENTS])]
        model_events = [item for item in items if item.event_type == "model_call"]
        known_costs = [item.api_cost_usd for item in model_events if item.api_cost_usd is not None]
        complete = bool(model_events) and len(known_costs) == len(model_events) and not truncated
        public_run_id = None
        if run_id is not None:
            try:
                public_run_id = str(uuid.UUID(run_id))
            except ValueError:
                public_run_id = "unknown"
        return TraceSummaryResponse(
            destination_id=destination_id,
            trip_id=trip_id,
            run_id=public_run_id,
            items=items,
            truncated=truncated,
            total_api_cost_usd=sum(known_costs) if complete else None,
            cost_status="complete" if complete else "incomplete" if known_costs else "unavailable",
        )

    async def _audit_trace_access(
        self,
        actor: str,
        subject: str | None,
        destination_id: str,
        resource_id: str,
        outcome: str,
    ) -> None:
        self._session.add(
            AuditAccessLogModel(
                audit_access_log_id=uuid.uuid4(),
                actor_user_id=actor,
                subject_user_id=subject,
                action="read_trace_summary",
                resource_type="trace_events",
                resource_id=resource_id,
                outcome=outcome,
                metadata_json={"destination_id": destination_id},
                created_at=datetime.now(UTC),
            )
        )
        try:
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise

    async def list_trace_events(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        *,
        run_id: str | None = None,
        limit: int = MAX_TRACE_EVENTS,
        after: tuple[datetime, uuid.UUID] | None = None,
    ) -> Sequence[TraceEventModel]:
        trip = await self.get_trip(user_id, trip_id)
        statement = (
            select(TraceEventModel)
            .where(
                TraceEventModel.trip_id == trip.trip_id,
                TraceEventModel.user_id == user_id,
                TraceEventModel.destination_id == trip.destination_id,
                TraceEventModel.expires_at > func.now(),
            )
            .order_by(TraceEventModel.created_at, TraceEventModel.event_id)
            .limit(limit)
            .execution_options(**FRESH_ROWS)
        )
        if run_id is not None:
            statement = statement.where(TraceEventModel.run_id == run_id)
        if after is not None:
            timestamp, event_id = after
            statement = statement.where(
                or_(
                    TraceEventModel.created_at > timestamp,
                    (TraceEventModel.created_at == timestamp)
                    & (TraceEventModel.event_id > event_id),
                )
            )
        return (await self._session.scalars(statement)).all()

    async def list_trace_page(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        *,
        run_id: uuid.UUID | None,
        limit: int,
        cursor: str | None,
    ) -> tuple[Sequence[TraceEventModel], str | None]:
        kind = f"trace:{trip_id}:{run_id or ''}"
        after = decode_trip_cursor(cursor, kind=kind) if cursor is not None else None
        rows = await self.list_trace_events(
            user_id,
            trip_id,
            run_id=str(run_id) if run_id else None,
            limit=limit + 1,
            after=after,
        )
        page = rows[:limit]
        next_cursor = (
            encode_trip_cursor(page[-1].created_at, page[-1].event_id, kind=kind)
            if len(rows) > limit
            else None
        )
        return page, next_cursor

    # ------------------------------------------------------------------ alerts

    async def create_alert(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        *,
        alert_type: str,
        severity: TripAlertSeverity,
        message: str,
        source_ref: str | None = None,
    ) -> TripAlertModel:
        trip = await self.get_trip(user_id, trip_id)
        if trip.destination_id is None:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip has no destination yet",
            )
        alert = TripAlertModel(
            trip_alert_id=uuid.uuid4(),
            trip_id=trip.trip_id,
            user_id=user_id,
            destination_id=trip.destination_id,
            alert_type=alert_type,
            severity=severity,
            message=message,
            source_ref=source_ref,
            status="open",
            created_at=datetime.now(UTC),
        )
        try:
            async with self._session.begin_nested():
                self._session.add(alert)
                await self._session.flush()
        except IntegrityError:
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Trip data is invalid",
            ) from None
        await self._session.commit()
        return alert

    async def list_alerts(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        *,
        status: TripAlertStatus | None = None,
    ) -> Sequence[TripAlertModel]:
        trip = await self.get_trip(user_id, trip_id)
        statement = (
            select(TripAlertModel)
            .where(
                TripAlertModel.trip_id == trip.trip_id,
                TripAlertModel.user_id == user_id,
                TripAlertModel.destination_id == trip.destination_id,
            )
            .order_by(TripAlertModel.created_at.desc(), TripAlertModel.trip_alert_id)
            .execution_options(**FRESH_ROWS)
        )
        if status is not None:
            statement = statement.where(TripAlertModel.status == status)
        return (await self._session.scalars(statement)).all()

    async def resolve_alert(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        trip_alert_id: uuid.UUID,
        *,
        status: TripAlertClosingStatus,
    ) -> TripAlertModel:
        """Close an open alert; closing an already closed alert returns it unchanged."""
        trip = await self.get_trip(user_id, trip_id)
        owned_alert = (
            TripAlertModel.trip_alert_id == trip_alert_id,
            TripAlertModel.trip_id == trip.trip_id,
            TripAlertModel.user_id == user_id,
            TripAlertModel.destination_id == trip.destination_id,
        )
        alert = (
            await self._session.execute(
                update(TripAlertModel)
                .where(*owned_alert, TripAlertModel.status == "open")
                # DB transaction time can predate an app-stamped created_at.
                .values(
                    status=status,
                    resolved_at=func.greatest(func.clock_timestamp(), TripAlertModel.created_at),
                )
                .returning(TripAlertModel)
                .execution_options(synchronize_session=False, **FRESH_ROWS)
            )
        ).scalar_one_or_none()
        if alert is not None:
            await self._session.commit()
            return alert

        existing = await self._session.scalar(
            select(TripAlertModel).where(*owned_alert).execution_options(**FRESH_ROWS)
        )
        if existing is None:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Trip alert not found",
            )
        return existing

    # ------------------------------------------------------------------ summaries

    async def get_summary(
        self, user_id: str, trip_id: uuid.UUID
    ) -> tuple[TripSummaryModel, TripStateModel]:
        """Return the snapshot with its trip so callers can tell whether it is stale."""
        trip = await self.get_trip(user_id, trip_id)
        summary = await self._session.scalar(
            select(TripSummaryModel)
            .where(
                TripSummaryModel.trip_id == trip.trip_id,
                TripSummaryModel.user_id == user_id,
                TripSummaryModel.destination_id == trip.destination_id,
            )
            .execution_options(**FRESH_ROWS)
        )
        if summary is None:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Trip summary not found",
            )
        return summary, trip

    async def upsert_summary(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        *,
        generated_from_version: int,
        summary: str,
    ) -> TripSummaryModel:
        """Write a snapshot only from the current trip version.

        The early check gives a fast 409; trigger ``trg_trip_summaries_version``
        (migration 0007) closes the race with a concurrent state update.
        """
        trip = await self.get_trip(user_id, trip_id)
        if trip.destination_id is None:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip has no destination yet",
            )
        if generated_from_version != trip.version:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip summary must be generated from the current trip version",
            )

        insert_statement = pg_insert(TripSummaryModel).values(
            trip_id=trip.trip_id,
            user_id=user_id,
            destination_id=trip.destination_id,
            summary=summary,
            generated_from_version=generated_from_version,
            created_at=func.now(),
        )
        statement = insert_statement.on_conflict_do_update(
            index_elements=[TripSummaryModel.trip_id],
            set_={
                "summary": insert_statement.excluded.summary,
                "generated_from_version": insert_statement.excluded.generated_from_version,
                "created_at": insert_statement.excluded.created_at,
            },
            where=TripSummaryModel.user_id == user_id,
        ).returning(TripSummaryModel)
        try:
            async with self._session.begin_nested():
                snapshot = (
                    await self._session.execute(statement, execution_options=FRESH_ROWS)
                ).scalar_one_or_none()
        except IntegrityError:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip summary must be generated from the current trip version",
            ) from None
        if snapshot is None:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Trip not found",
            )
        await self._session.commit()
        return snapshot

    # ------------------------------------------------------------------ approvals

    async def create_approval(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        *,
        action: ApprovalAction,
        displayed_price_vnd: int,
        idempotency_key: str,
        hold_id: str | None = None,
        booking_id: str | None = None,
        commit: bool = True,
    ) -> ApprovalRecordModel:
        """Issue a single-use approval; repeating the same key returns the same record."""
        trip = await self.get_trip(user_id, trip_id)
        if trip.destination_id is None:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip has no destination yet",
            )
        statement = (
            pg_insert(ApprovalRecordModel)
            .values(
                user_id=user_id,
                trip_id=trip.trip_id,
                destination_id=trip.destination_id,
                action=action,
                hold_id=hold_id,
                booking_id=booking_id,
                displayed_price_vnd=displayed_price_vnd,
                idempotency_key=idempotency_key,
            )
            .on_conflict_do_nothing(constraint="uq_approval_idempotency")
            .returning(ApprovalRecordModel)
        )
        try:
            async with self._session.begin_nested():
                approval = (
                    await self._session.execute(statement, execution_options=FRESH_ROWS)
                ).scalar_one_or_none()
        except IntegrityError:
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Trip data is invalid",
            ) from None

        if approval is None:
            existing = await self._session.scalar(
                select(ApprovalRecordModel)
                .where(
                    ApprovalRecordModel.user_id == user_id,
                    ApprovalRecordModel.idempotency_key == idempotency_key,
                )
                .execution_options(**FRESH_ROWS)
            )
            requested = (trip.trip_id, action, hold_id, booking_id, displayed_price_vnd)
            if existing is None or requested != (
                existing.trip_id,
                existing.action,
                existing.hold_id,
                existing.booking_id,
                existing.displayed_price_vnd,
            ):
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Idempotency key was already used for a different approval",
                )
            return existing

        if commit:
            await self._session.commit()
        return approval

    async def consume_approval(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        approval_id: uuid.UUID,
        *,
        action: ApprovalAction,
        current_price_vnd: int,
        hold_id: str | None = None,
        booking_id: str | None = None,
        commit: bool = True,
    ) -> ApprovalRecordModel:
        """Atomically consume a pending approval (docs/design/database.md §5.3)."""
        trip = await self.get_trip(user_id, trip_id)
        targets: list[ColumnElement[bool]] = []
        if hold_id is not None:
            targets.append(ApprovalRecordModel.hold_id == hold_id)
        if action == "cancel" and booking_id is not None:
            targets.append(ApprovalRecordModel.booking_id == booking_id)
        if not targets:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Approval is invalid, expired or already used",
            )

        approval = (
            await self._session.execute(
                update(ApprovalRecordModel)
                .where(
                    ApprovalRecordModel.approval_id == approval_id,
                    ApprovalRecordModel.user_id == user_id,
                    ApprovalRecordModel.trip_id == trip.trip_id,
                    ApprovalRecordModel.destination_id == trip.destination_id,
                    ApprovalRecordModel.action == action,
                    ApprovalRecordModel.displayed_price_vnd == current_price_vnd,
                    or_(*targets),
                    ApprovalRecordModel.status == "pending",
                    ApprovalRecordModel.expires_at > func.now(),
                )
                .values(status="consumed", used_at=func.now())
                .returning(ApprovalRecordModel)
                .execution_options(synchronize_session=False, **FRESH_ROWS)
            )
        ).scalar_one_or_none()
        if approval is None:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Approval is invalid, expired or already used",
            )
        if commit:
            await self._session.commit()
        return approval


# ---------------------------------------------------------------- PS2.3.2 workflow

_TOOL_ERROR_STATUS = {
    "conflict": http_status.HTTP_409_CONFLICT,
    "not_found": http_status.HTTP_404_NOT_FOUND,
    "invalid_data": http_status.HTTP_422_UNPROCESSABLE_CONTENT,
}


class TripCheckpointStore:
    """``CheckpointStore`` backed by ``trip_states`` (PS2.3.2).

    Each ``save`` is one short compare-and-swap transaction through
    ``TripService.update_trip_state`` (owner, active trip, version and
    destination filters), so no transaction spans a pause for the user.
    """

    def __init__(
        self,
        trip_service: TripService,
        session: AsyncSession,
        *,
        user_id: str,
        trip_id: uuid.UUID,
        destination_id: str | None,
    ) -> None:
        self._trip_service = trip_service
        self._session = session
        self._user_id = user_id
        self._trip_id = trip_id
        self._destination_id = destination_id

    async def save(
        self,
        trip_state: TripState,
        *,
        expected_version: int,
        node: str,
        reason: CheckpointReason,
    ) -> int:
        del node, reason  # Already stamped into trip_state.last_checkpoint by the graph.
        try:
            trip = await self._trip_service.update_trip_state(
                self._user_id,
                self._trip_id,
                expected_version=expected_version,
                state_json=trip_state.model_dump(mode="json"),
                destination_id=self._destination_id,
            )
        except HTTPException as error:
            # A failed CAS re-reads the trip; close that transaction before the graph goes on.
            await self._session.rollback()
            if error.status_code == http_status.HTTP_409_CONFLICT:
                raise ToolError("conflict", "checkpoint") from None
            if error.status_code == http_status.HTTP_404_NOT_FOUND:
                raise ToolError("not_found", "checkpoint") from None
            if error.status_code == http_status.HTTP_422_UNPROCESSABLE_CONTENT:
                raise ToolError("invalid_data", "checkpoint") from None
            raise
        return trip.version


class TripWorkflowService:
    """FastAPI entry point to the trip orchestration graph (PS2.3.2).

    Reads the owned trip, closes the read transaction before running the graph,
    buffers trace events (writing them during the run would keep a transaction
    open across model/tool calls) and persists them once the run ends, also when
    it fails. UC-01 intake still runs through ``TripProfileService``.
    """

    def __init__(self, session: AsyncSession, trip_service: TripService | None = None) -> None:
        self._session = session
        self._trip_service = trip_service or TripService(session)

    async def run(
        self, user_id: str, trip_id: uuid.UUID, command: TripCommand
    ) -> TripWorkflowResult:
        trip = await self._trip_service.get_trip(user_id, trip_id)
        raw_state = dict(trip.state_json or {})
        version = trip.version
        destination_id = trip.destination_id
        await self._session.rollback()  # No transaction stays open while the graph runs.
        try:
            trip_state = TripState.model_validate(raw_state)
        except ValidationError:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip state is incompatible",
            ) from None

        context = AuthenticatedRunContext(
            user_id=user_id, trip_id=trip_id, destination_id=destination_id
        )
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        deps = TripWorkflowDeps(
            context=context,
            trace=TraceRecorder(context, buffer),
            checkpoint=TripCheckpointStore(
                self._trip_service,
                self._session,
                user_id=user_id,
                trip_id=trip_id,
                destination_id=destination_id,
            ),
        )
        try:
            result = await create_trip_workflow(deps).run(
                command,
                state_version=version,
                trip_state=trip_state,
                destination_id=destination_id,
            )
        except ToolError as error:
            await self._persist_trace(events, user_id)
            status_code = _TOOL_ERROR_STATUS.get(
                error.code, http_status.HTTP_503_SERVICE_UNAVAILABLE
            )
            raise HTTPException(status_code=status_code, detail="Trip workflow failed") from None
        except Exception:
            await self._persist_trace(events, user_id)
            raise
        await self._persist_trace(events, user_id)
        return result

    async def _persist_trace(self, events: list[TraceEvent], user_id: str) -> None:
        """Write buffered events in their own short transaction."""
        await self._session.rollback()
        sink = DatabaseTraceSink(session=self._session, authenticated_subject=user_id)
        try:
            for event in events:
                await sink(event)
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
