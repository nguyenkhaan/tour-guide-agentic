"""Adapter that lets the concrete UC-02 planner repair reviewer findings."""

import inspect
from typing import Any

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.workflows.planning.contract import (
    PlannerDraft,
    PlannerDraftDay,
    PlannerDraftStop,
    PlanningFacts,
    PlanningResult,
    ProgressCallback,
)
from src.agentic.workflows.planning.graph import PlannerAgent
from src.agentic.workflows.planning_review.graph import PlanningDraft as ReviewDraft
from src.shared.itinerary_dto import DayPlanDTO, SlotDTO
from src.shared.review_dto import ReviewReportResponse
from src.shared.trip_profile_dto import TripProfile


class PlannerReviewAdapter:
    def __init__(
        self,
        planner: PlannerAgent,
        profile: Any,
        trip_id: Any,
        *,
        user_preferences: UserPreferenceSnapshot | None = None,
        target_days: tuple[int, ...] = (),
        must_include_poi_ids: tuple[str, ...] = (),
        must_exclude_poi_ids: tuple[str, ...] = (),
        preserved_days: dict[int, DayPlanDTO] | None = None,
        locked_slots: dict[int, tuple[SlotDTO, ...]] | None = None,
        progress_callback: ProgressCallback | None = None,
    ) -> None:
        self._progress_callback = progress_callback
        self._planner, self._profile, self._trip_id = planner, profile, trip_id
        self.latest_result: PlanningResult | None = None
        self._facts: PlanningFacts | None = None
        self._preference_feedback: tuple[str, ...] = ()
        self._user_preferences = user_preferences
        self._target_days = tuple(target_days)
        self._must_include_poi_ids = tuple(must_include_poi_ids)
        self._must_exclude_poi_ids = tuple(must_exclude_poi_ids)
        self._preserved_days = dict(preserved_days) if preserved_days else None
        self._locked_slots = dict(locked_slots) if locked_slots else None

    def initial(
        self, result: PlanningResult, *, preference_feedback: list[str] | None = None
    ) -> ReviewDraft:
        self.latest_result = result
        self._facts = result.facts
        self._preference_feedback = tuple(preference_feedback or ())
        return ReviewDraft(
            itinerary=result.itinerary,
            verified_facts=_facts(result, self._profile),
            trip_profile=self._profile if isinstance(self._profile, TripProfile) else None,
            planner_validation=result.validation,
        )

    async def revise_for_review_findings(
        self,
        draft: ReviewDraft,
        reports: tuple[ReviewReportResponse, ...],
        *,
        next_review_round: int,
    ) -> ReviewDraft:
        feedback = list(self._preference_feedback)
        feedback.extend(
            f"review round {next_review_round}: {finding.rule} at {finding.slot_ref}: {finding.suggestion}"
            for report in reports
            for finding in report.findings
        )
        extra_kwargs: dict[str, Any] = {}
        if isinstance(self._planner, PlannerAgent):
            if self._user_preferences is not None:
                extra_kwargs["user_preferences"] = self._user_preferences
            if self._target_days:
                extra_kwargs["target_days"] = self._target_days
            if self._must_include_poi_ids:
                extra_kwargs["must_include_poi_ids"] = self._must_include_poi_ids
            if self._must_exclude_poi_ids:
                extra_kwargs["must_exclude_poi_ids"] = self._must_exclude_poi_ids
            if self._preserved_days:
                extra_kwargs["preserved_days"] = self._preserved_days
            if self._locked_slots:
                extra_kwargs["locked_slots"] = self._locked_slots
        if self._progress_callback is not None and _accepts_progress(self._planner):
            extra_kwargs["progress_callback"] = self._progress_callback
        result = await self._planner.plan(
            self._profile,
            trip_id=self._trip_id,
            feedback=feedback,
            previous_draft=_to_planner_draft(draft),
            previous_itinerary=draft.itinerary,
            facts=self._facts,
            **extra_kwargs,
        )
        self.latest_result = result
        self._facts = result.facts
        return ReviewDraft(
            itinerary=result.itinerary,
            verified_facts=_facts(result, self._profile),
            trip_profile=self._profile if isinstance(self._profile, TripProfile) else None,
            planner_validation=result.validation,
        )


def _accepts_progress(planner: Any) -> bool:
    params = inspect.signature(planner.plan).parameters.values()
    return any(
        param.name == "progress_callback" or param.kind == inspect.Parameter.VAR_KEYWORD
        for param in params
    )


def _to_planner_draft(draft: ReviewDraft) -> PlannerDraft:
    return PlannerDraft(
        days=[
            PlannerDraftDay(
                day_number=day.day_number,
                stops=[
                    PlannerDraftStop(
                        poi_id=slot.poi_id,
                        role=slot.slot_role,
                        start_time=slot.start_time,
                        end_time=slot.end_time,
                        note=slot.note,
                    )
                    for slot in day.slots
                ],
            )
            for day in draft.itinerary.days
        ]
    )


def _facts(result: PlanningResult, profile: Any) -> dict[str, object]:
    travelers = getattr(profile, "travelers", None)
    budget = getattr(profile, "budget_vnd", None)
    return {
        "budget": budget.model_dump(mode="json") if budget is not None else None,
        "travelers": {
            "adults": travelers.adults,
            "children": travelers.children,
            "mobility_requires_confirmation": bool(travelers.mobility_notes),
        }
        if travelers is not None
        else {"status": "unavailable"},
        "planner_validation": result.validation.model_dump(mode="json"),
        "weather_status": {
            day.isoformat(): status for day, status in result.weather_status.items()
        },
        "facts_status": "source_backed",
    }
