from datetime import date, datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.get_poi.tool import GetPoiTool
from src.agentic.tools.get_travel_time.contract import TravelTimeOutput, TravelTimeRequest
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastOutput,
    WeatherForecastRequest,
    is_within_forecast_window,
    summarize_weather_day,
    unavailable_weather_day,
)
from src.agentic.tools.search_poi.contract import PoiSummary
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.poi_catalog import (
    OUTDOOR_TAGS,
    TOOL_MODE,
    read_restrictions,
    to_local_time,
)
from src.agentic.tools.validate_itinerary_candidate.contract import (
    CandidateValidationOutput,
    ValidateItineraryCandidateArguments,
)
from src.models.trip_states import TripStateModel
from src.services.destination_registry import DestinationRegistry
from src.services.itinerary_validator import ItineraryValidator
from src.services.poi_pricing import quote_ticket_price
from src.shared.itinerary_dto import (
    DayPlanDTO,
    ItineraryDTO,
    SlotDTO,
    TravelMode,
    ValidationStatus,
    Violation,
)
from src.shared.trip_profile_dto import TripProfile
from src.shared.trip_state_dto import TripState


class _WeatherHandler(Protocol):
    async def __call__(self, request: WeatherForecastRequest) -> WeatherForecastOutput: ...


class _TravelHandler(Protocol):
    async def __call__(self, request: TravelTimeRequest) -> TravelTimeOutput: ...


class ValidateItineraryCandidateTool:
    """Validate an agent-proposed itinerary candidate against saved trip rules and constraints."""

    def __init__(
        self,
        session: AsyncSession,
        destinations: DestinationRegistry,
        *,
        weather: _WeatherHandler | None = None,
        travel: _TravelHandler | None = None,
    ) -> None:
        self._session = session
        self._destinations = destinations
        self._get_poi = GetPoiTool(destinations)
        self._weather = weather
        self._travel = travel

    async def __call__(
        self,
        context: AuthenticatedRunContext,
        arguments: ValidateItineraryCandidateArguments,
    ) -> CandidateValidationOutput:
        if context.trip_id is None or context.destination_id is None:
            raise ToolError("not_found", "validate_itinerary_candidate")

        destination_id = context.destination_id
        stmt = select(TripStateModel).where(
            TripStateModel.trip_id == context.trip_id,
            TripStateModel.user_id == context.user_id,
            TripStateModel.destination_id == destination_id,
            TripStateModel.deleted_at.is_(None),
            TripStateModel.expires_at > func.now(),
        )
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        if row is None:
            raise ToolError("not_found", "validate_itinerary_candidate")

        try:
            state = TripState.model_validate(row.state_json)
        except ValidationError:
            raise ToolError("invalid_data", "validate_itinerary_candidate") from None

        profile = state.profile
        if profile is None or (
            profile.destination_id is not None and profile.destination_id != destination_id
        ):
            raise ToolError("not_found", "validate_itinerary_candidate")

        tz_name = self._destinations.get(destination_id).timezone
        zone = ZoneInfo(tz_name)
        start_date = profile.start_date or datetime.now(zone).date()
        if profile.start_date is not None and profile.end_date is not None:
            num_days = max(1, (profile.end_date - profile.start_date).days + 1)
        else:
            num_days = max((d.day_number for d in arguments.days), default=1)
        trip_dates = [start_date + timedelta(days=offset) for offset in range(num_days)]
        default_mode: TravelMode = (
            "foot-walking" if profile.transport == "walking" else "driving-car"
        )

        extra_violations: list[Violation] = []
        preserved_completed_slots = self._check_completed_slots(
            state=state,
            arguments=arguments,
            zone=zone,
            start_date=start_date,
            violations=extra_violations,
        )

        weather_forecasts = await self._load_weather(destination_id, tz_name, trip_dates)
        days: list[DayPlanDTO] = []
        seen_days: set[int] = set()

        for cand_day in sorted(arguments.days, key=lambda d: d.day_number):
            if cand_day.day_number > len(trip_dates):
                extra_violations.append(
                    Violation(
                        rule="day_out_of_range",
                        severity="error",
                        slot_ref=f"day:{cand_day.day_number}",
                        message=f"Day {cand_day.day_number} exceeds trip duration of {len(trip_dates)} days.",
                        suggestion=f"Keep stops within days 1 to {len(trip_dates)}.",
                    )
                )
                continue
            if cand_day.day_number in seen_days:
                extra_violations.append(
                    Violation(
                        rule="duplicate_day",
                        severity="error",
                        slot_ref=f"day:{cand_day.day_number}",
                        message=f"Duplicate entry for day {cand_day.day_number}.",
                        suggestion="Provide each day_number at most once.",
                    )
                )
                continue
            seen_days.add(cand_day.day_number)

            day_date = trip_dates[cand_day.day_number - 1]
            slots: list[SlotDTO] = []
            previous_poi: PoiSummary | None = None

            for idx, stop in enumerate(cand_day.stops, start=1):
                slot_id = stop.slot_id or f"d{cand_day.day_number}-s{idx}"
                start_local = to_local_time(stop.start_time, zone, day_date)
                end_local = to_local_time(stop.end_time, zone, day_date)
                if end_local <= start_local:
                    extra_violations.append(
                        Violation(
                            rule="invalid_slot_time",
                            severity="error",
                            slot_ref=slot_id,
                            message=f"Slot '{slot_id}' ends before or at its start time.",
                            suggestion="Ensure end_time is strictly after start_time.",
                        )
                    )
                    continue

                try:
                    poi = await self._get_poi(destination_id, stop.poi_id)
                except ToolError:
                    is_wrong_dest = ":" in stop.poi_id and not stop.poi_id.startswith(
                        f"{destination_id}:poi:"
                    )
                    extra_violations.append(
                        Violation(
                            rule="destination_mismatch" if is_wrong_dest else "poi_not_found",
                            severity="error",
                            slot_ref=slot_id,
                            message=(
                                f"POI '{stop.poi_id}' does not belong to destination '{destination_id}'."
                                if is_wrong_dest
                                else f"POI '{stop.poi_id}' was not found in '{destination_id}'."
                            ),
                            suggestion=f"Select a verified POI from '{destination_id}'.",
                        )
                    )
                    continue

                slot_mode = stop.travel_mode or default_mode
                travel = await self._fetch_travel(destination_id, previous_poi, poi, slot_mode)
                cost_vnd, cost_known = self._quote_cost(poi, profile)
                slots.append(
                    SlotDTO(
                        slot_id=slot_id,
                        slot_role=stop.slot_role,
                        poi_id=poi.poi_id,
                        poi_name=poi.name_vi,
                        destination_id=poi.destination_id,
                        start_time=start_local,
                        end_time=end_local,
                        travel_minutes_from_prev=(
                            0
                            if previous_poi is None
                            else travel.minutes
                            if travel is not None
                            else None
                        ),
                        travel_status=(
                            "verified"
                            if previous_poi is None or travel is not None
                            else "unverified"
                        ),
                        travel_mode=None if previous_poi is None else slot_mode,
                        walking_distance_m_from_prev=(
                            round(travel.distance_meters)
                            if travel is not None and slot_mode == "foot-walking"
                            else None
                        ),
                        travel_distance_m_from_prev=(
                            round(travel.distance_meters) if travel is not None else None
                        ),
                        cost_vnd=cost_vnd,
                        cost_source="poi_catalog" if cost_known else None,
                        price_status="verified" if cost_known else "unverified",
                        is_outdoor=bool(set(poi.tags) & OUTDOOR_TAGS),
                        opening_hours=poi.opening_hours,
                        opening_hours_status=poi.opening_hours_status,
                        note=stop.note,
                    )
                )
                previous_poi = poi

            forecast = weather_forecasts.get(day_date)
            day_weather = (
                summarize_weather_day(forecast)
                if forecast is not None
                else unavailable_weather_day(day_date)
            )
            days.append(
                DayPlanDTO(
                    day_number=cand_day.day_number,
                    date=day_date,
                    slots=tuple(slots),
                    weather=day_weather,
                )
            )

        itinerary = ItineraryDTO(
            trip_id=str(context.trip_id),
            destination_id=destination_id,
            days=tuple(days),
        )
        validator = ItineraryValidator(
            restrictions=list(read_restrictions(self._destinations, destination_id)),
            weather_forecasts=weather_forecasts,
            destination_registry=self._destinations,
        )
        result = validator.validate(itinerary, profile)
        merged_violations = (*extra_violations, *result.violations)
        has_errors = any(v.severity == "error" for v in merged_violations)
        has_warnings = any(v.severity == "warning" for v in merged_violations)
        status: ValidationStatus = (
            "invalid" if has_errors else ("warning" if has_warnings else "valid")
        )
        return CandidateValidationOutput(
            is_valid=not has_errors,
            status=status,
            violations=merged_violations,
            summary=result.summary,
            preserved_completed_slots=preserved_completed_slots,
        )

    def _check_completed_slots(
        self,
        *,
        state: TripState,
        arguments: ValidateItineraryCandidateArguments,
        zone: ZoneInfo,
        start_date: date,
        violations: list[Violation],
    ) -> bool:
        raw_itin = state.itinerary or {}
        if (
            not state.completed_slot_ids
            or "itinerary" not in raw_itin
            or raw_itin["itinerary"] is None
        ):
            return True

        try:
            saved_itinerary = ItineraryDTO.model_validate(raw_itin["itinerary"])
        except ValidationError:
            raise ToolError("invalid_data", "validate_itinerary_candidate") from None
        saved_by_id: dict[str, tuple[int, SlotDTO]] = {
            slot.slot_id: (day.day_number, slot)
            for day in saved_itinerary.days
            for slot in day.slots
        }
        cand_days = {day.day_number: day for day in arguments.days}
        all_preserved = True

        for completed_id in state.completed_slot_ids:
            saved_entry = saved_by_id.get(completed_id)
            if saved_entry is None:
                continue
            exp_day, exp_slot = saved_entry
            cand_day = cand_days.get(exp_day)
            day_date = start_date + timedelta(days=exp_day - 1)
            matched = False
            if cand_day is not None:
                for stop in cand_day.stops:
                    if stop.slot_id is not None and stop.slot_id != completed_id:
                        continue
                    stop_start = to_local_time(stop.start_time, zone, day_date)
                    stop_end = to_local_time(stop.end_time, zone, day_date)
                    if (
                        stop.poi_id == exp_slot.poi_id
                        and stop_start == exp_slot.start_time
                        and stop_end == exp_slot.end_time
                    ):
                        matched = True
                        break
            if not matched:
                all_preserved = False
                violations.append(
                    Violation(
                        rule="completed_slot_modified",
                        severity="error",
                        slot_ref=completed_id,
                        message=(
                            f"Completed slot '{completed_id}' on day {exp_day} must be preserved unchanged."
                        ),
                        suggestion="Keep completed slots at their original day, POI, and time range.",
                    )
                )
        return all_preserved

    async def _load_weather(
        self,
        destination_id: str,
        tz_name: str,
        trip_dates: list[date],
    ) -> dict[date, WeatherForecastOutput]:
        if self._weather is None:
            return {}
        forecasts: dict[date, WeatherForecastOutput] = {}
        for day_date in trip_dates:
            if not is_within_forecast_window(tz_name, day_date):
                continue
            try:
                forecasts[day_date] = await self._weather(
                    WeatherForecastRequest(destination_id=destination_id, date=day_date)
                )
            except ToolError:
                continue
        return forecasts

    async def _fetch_travel(
        self,
        destination_id: str,
        previous: PoiSummary | None,
        current: PoiSummary,
        mode: TravelMode,
    ) -> TravelTimeOutput | None:
        if previous is None or self._travel is None:
            return None
        try:
            return await self._travel(
                TravelTimeRequest(
                    destination_id=destination_id,
                    from_poi_id=previous.poi_id,
                    to_poi_id=current.poi_id,
                    mode=TOOL_MODE[mode],
                )
            )
        except ToolError:
            return None

    @staticmethod
    def _quote_cost(poi: PoiSummary, profile: TripProfile) -> tuple[int | None, bool]:
        if profile.travelers is None:
            return None, False
        quote = quote_ticket_price(poi, profile.travelers)
        return quote.total_vnd, (quote.status == "verified" and quote.total_vnd is not None)
