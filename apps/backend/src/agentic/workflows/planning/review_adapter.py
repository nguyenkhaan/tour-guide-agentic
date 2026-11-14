"""Adapter that lets the concrete UC-02 planner repair reviewer findings."""

from typing import Any

from src.agentic.workflows.planning.contract import (
    PlannerDraft,
    PlannerDraftDay,
    PlannerDraftStop,
    PlanningFacts,
    PlanningResult,
)
from src.agentic.workflows.planning.graph import PlannerAgent
from src.agentic.workflows.planning_review.graph import PlanningDraft as ReviewDraft
from src.api.dtos.review import ReviewReportResponse


class PlannerReviewAdapter:
    def __init__(self, planner: PlannerAgent, profile: Any, trip_id) -> None:
        self._planner, self._profile, self._trip_id = planner, profile, trip_id
        self.latest_result: PlanningResult | None = None
        self._facts: PlanningFacts | None = None
        self._preference_feedback: tuple[str, ...] = ()

    def initial(
        self, result: PlanningResult, *, preference_feedback: list[str] | None = None
    ) -> ReviewDraft:
        self.latest_result = result
        self._facts = result.facts
        self._preference_feedback = tuple(preference_feedback or ())
        return ReviewDraft(itinerary=result.itinerary, verified_facts=_facts(result))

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
        result = await self._planner.plan(
            self._profile,
            trip_id=self._trip_id,
            feedback=feedback,
            previous_draft=_to_planner_draft(draft),
            facts=self._facts,
        )
        self.latest_result = result
        self._facts = result.facts
        return ReviewDraft(itinerary=result.itinerary, verified_facts=_facts(result))


def _to_planner_draft(draft: ReviewDraft) -> PlannerDraft:
    return PlannerDraft(
        days=[
            PlannerDraftDay(
                day_number=day.day_number,
                stops=[
                    PlannerDraftStop(
                        poi_id=slot.poi_id,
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


def _facts(result: PlanningResult) -> dict[str, object]:
    return {
        "planner_validation": result.validation.model_dump(mode="json"),
        "weather_status": {
            day.isoformat(): status for day, status in result.weather_status.items()
        },
        "facts_status": "source_backed",
    }
