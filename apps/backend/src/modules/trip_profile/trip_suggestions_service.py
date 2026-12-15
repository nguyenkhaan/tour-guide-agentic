"""Read-only UC-01 suggestions based on an owned, versioned trip profile."""

import re
from datetime import UTC, datetime
from time import perf_counter
from uuid import UUID

import yaml
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.tools.search_poi.contract import PoiSummary
from src.agentic.tools.search_poi.tool import normalize
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.poi_catalog import read_pois
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.suggestions.graph import SuggestionsAgent
from src.models.trip_states import TripStateModel
from src.modules.trip_profile.trip_suggestions_dto import (
    CreateTripSuggestionsRequest,
    SuggestionStatus,
    TripSuggestion,
    TripSuggestionsResponse,
)
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_profile_dto import TripProfile

MAX_CANDIDATES = 20


def _apply_hard_constraints(
    candidates: list[PoiSummary], constraints: list[str]
) -> list[PoiSummary] | None:
    excluded: set[str] = set()
    for constraint in constraints:
        normalized = normalize(constraint.strip().strip(" .!?\"'“”"))
        # shortcut: only exact vetted POI exclusions; add other verified rules after schema review.
        match = re.fullmatch(
            r"(?:khong ghe|khong den|dung ghe|dung den|tranh|bo qua|"
            r"do not visit|don't visit|avoid|skip)(?: dia diem)?[: ]+(.+)",
            normalized,
        )
        if match is None:
            return None
        name = match.group(1).strip(" .!?\"'“”")
        found = [
            poi.poi_id
            for poi in candidates
            if name in (normalize(poi.name_vi), normalize(poi.name_en), poi.poi_id)
        ]
        if len(found) != 1:
            return None
        excluded.add(found[0])
    return [poi for poi in candidates if poi.poi_id not in excluded]


MESSAGES: dict[str, dict[SuggestionStatus, str]] = {
    "vi": {
        "available": "Bạn có thể cân nhắc các địa điểm này khi lập lịch trình.",
        "none": "Chưa tìm thấy địa điểm phù hợp từ dữ liệu hiện có.",
        "needs_clarification": "Vui lòng làm rõ thông tin hoặc ràng buộc chưa được xác minh trước khi xem gợi ý.",
        "unsupported": "Điểm đến này hiện nằm ngoài phạm vi hỗ trợ.",
        "temporarily_unavailable": "Dữ liệu điểm đến đang tạm ngừng cung cấp.",
    },
    "en": {
        "available": "Consider these places when planning your trip.",
        "none": "No suitable places were found in the available data.",
        "needs_clarification": "Please clarify missing details or unverified constraints before viewing suggestions.",
        "unsupported": "This destination is outside the supported area.",
        "temporarily_unavailable": "This destination is temporarily unavailable.",
    },
}


class TripSuggestionsService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _read_trip(self, trip_id: UUID, subject: str) -> TripStateModel:
        result = await self.db.execute(
            select(TripStateModel)
            .where(
                TripStateModel.trip_id == trip_id,
                TripStateModel.user_id == subject,
                TripStateModel.deleted_at.is_(None),
                TripStateModel.expires_at > datetime.now(UTC),
            )
            .execution_options(populate_existing=True)
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise HTTPException(404, "Trip not found")
        return row

    async def _vetted_candidates(
        self,
        registry: DestinationRegistry,
        destination_id: str,
        constraints: list[str] | None = None,
    ) -> list[PoiSummary] | None:
        inventory = yaml.safe_load(
            registry.data_path(destination_id, "sources_path").read_text(encoding="utf-8")
        )
        if not isinstance(inventory, dict) or not isinstance(inventory.get("sources"), list):
            raise ValueError("Invalid source inventory")
        approved: set[tuple[str, str]] = set()
        for source in inventory["sources"]:
            if not isinstance(source, dict):
                raise ValueError("Invalid source record")
            if (
                source.get("destination_id") == destination_id
                and source.get("status") == "approved"
                and source.get("reviewer")
                and isinstance(source.get("url"), str)
                and isinstance(source.get("license"), str)
                and isinstance(source.get("extracted_fields"), list)
                and "name_vi" in source.get("extracted_fields", [])
            ):
                approved.add((source["url"], source["license"]))
        vetted: list[PoiSummary] = [
            poi
            for poi in read_pois(registry, destination_id)
            if poi.verified_at is not None and (str(poi.source_url), poi.license) in approved
        ]
        filtered = _apply_hard_constraints(vetted, constraints or [])
        return filtered[:MAX_CANDIDATES] if filtered is not None else None

    async def _flush_events(self, events: list[TraceEvent], subject: str) -> None:
        sink = DatabaseTraceSink(self.db, subject)
        for event in events:
            await sink(event)
        await self.db.commit()

    async def suggest(
        self, trip_id: UUID, body: CreateTripSuggestionsRequest, subject: str
    ) -> TripSuggestionsResponse:
        row = await self._read_trip(trip_id, subject)
        if row.version != body.expected_version:
            raise HTTPException(409, "Trip version conflict")
        destination_id = row.destination_id
        profile_data = row.state_json.get("profile") if isinstance(row.state_json, dict) else None
        if (
            not isinstance(profile_data, dict)
            or profile_data.get("destination_id") != destination_id
        ):
            raise HTTPException(503, "Trip profile data is unavailable")
        route = profile_data.get("route")
        language = "en" if profile_data.get("language") == "en" else "vi"
        await self.db.rollback()  # No transaction spans file I/O or model calls.

        context = AuthenticatedRunContext(
            user_id=subject,
            trip_id=trip_id,
            destination_id=destination_id,
            feature="trip_suggestions",
        )
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        trace = TraceRecorder(context, buffer)
        status: SuggestionStatus
        items: list[TripSuggestion] = []
        model_failed = False
        try:
            if route == "unsupported":
                status = "unsupported"
            elif route == "ask_user" or destination_id is None:
                status = "needs_clarification"
            elif route != "plan":
                raise ValueError("Unexpected trip route")
            else:
                registry = DestinationRegistry()
                if registry.is_known_disabled(destination_id):
                    status = "temporarily_unavailable"
                else:
                    registry.get(destination_id)
                    profile = TripProfile.model_validate(profile_data)
                    candidates = await self._vetted_candidates(
                        registry, destination_id, profile.hard_constraints
                    )
                    if candidates is None:
                        status = "needs_clarification"
                    elif not candidates:
                        status = "none"
                    else:
                        try:
                            runtime = create_agent_runtime(
                                context=context,
                                session=self.db,
                                trace_sink=buffer,
                                purpose="planning",
                            )
                        except ValueError:
                            raise ToolError("unavailable", "suggestions") from None
                        public_facts: dict[str, object] = {
                            "language": profile.language,
                            "interests": profile.interests,
                            "pace": profile.pace,
                            "transport": profile.transport,
                            "candidates": [
                                {
                                    "poi_id": poi.poi_id,
                                    "name": poi.name_en if language == "en" else poi.name_vi,
                                    "category": poi.category,
                                    "tags": poi.tags,
                                }
                                for poi in candidates
                            ],
                        }
                        selected = await SuggestionsAgent(runtime).choose(
                            public_facts, [poi.poi_id for poi in candidates]
                        )
                        by_id = {poi.poi_id: poi for poi in candidates}
                        items = [
                            TripSuggestion(
                                poi_id=choice.poi_id,
                                name=(
                                    by_id[choice.poi_id].name_en
                                    if language == "en"
                                    else by_id[choice.poi_id].name_vi
                                ),
                                reason=choice.reason,
                                source_url=by_id[choice.poi_id].source_url,
                            )
                            for choice in selected
                        ]
                        status = "available" if items else "none"
        except (ToolError, ValidationError, ValueError, OSError, KeyError, yaml.YAMLError):
            model_failed = True

        try:
            # A new SELECT and identity refresh detect concurrent profile/destination changes.
            fresh = await self._read_trip(trip_id, subject)
            if fresh.version != body.expected_version or fresh.destination_id != destination_id:
                await trace.record(
                    node="trip_suggestions",
                    event_type="error",
                    started=perf_counter(),
                    status="error",
                    metadata={"code": "conflict"},
                )
                # A changed destination cannot accept the previous destination's trip-bound trace.
                await self._flush_events(
                    [event.model_copy(update={"trip_id": None}) for event in events]
                    if fresh.destination_id != destination_id
                    else events,
                    subject,
                )
                raise HTTPException(409, "Trip version conflict")
            if (
                not model_failed
                and route == "plan"
                and destination_id is not None
                and status in ("available", "none")
            ):
                # Re-read manifests: a destination may be disabled during the model call.
                try:
                    current_registry = DestinationRegistry()
                    if current_registry.is_known_disabled(destination_id):
                        status = "temporarily_unavailable"
                        items = []
                    else:
                        current_registry.get(destination_id)
                except (ValueError, OSError, yaml.YAMLError):
                    model_failed = True
            await trace.record(
                node="trip_suggestions",
                event_type="error" if model_failed else "workflow_step",
                started=perf_counter(),
                status="error" if model_failed else "success",
                metadata={"code": "unavailable"} if model_failed else {"decision": status},
            )
            await self._flush_events(events, subject)
        except Exception:
            await self.db.rollback()
            raise

        if model_failed:
            raise HTTPException(503, "Trip suggestions are temporarily unavailable")
        return TripSuggestionsResponse(
            trip_id=trip_id,
            run_id=context.run_id,
            profile_version=body.expected_version,
            destination_id=destination_id,
            status=status,
            message=MESSAGES[language][status],
            items=items,
        )
