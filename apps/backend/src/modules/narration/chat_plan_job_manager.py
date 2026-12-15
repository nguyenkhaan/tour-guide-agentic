import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import partial
from time import monotonic
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.agentic.workflows.plan_chat.nodes import proposal_profile
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.modules.narration.narration_dto import (
    ChatPlanJobDTO,
    ChatPlanJobItemDTO,
    ChatPlanJobItemStatus,
    ChatPlanJobStatus,
    Language,
    PlanBoardCardDTO,
    PlanProposalDTO,
    PlanProposalSpecDTO,
    plan_board_preview,
)
from src.modules.trip.trip_planning_service import TripPlanningService
from src.modules.trip.trip_service import TripService
from src.shared.itinerary_dto import ItineraryResponse

logger = logging.getLogger(__name__)
_EXECUTION_TIMEOUT_SECONDS = 600
_DATABASE_STEP_TIMEOUT_SECONDS = 10
_APPROVAL_STEP_TIMEOUT_SECONDS = 10
_APPROVAL_CHECK_ATTEMPTS = 2
_DELIVERY_RETRY_DELAYS = (0, 0.25, 1)
_PENDING_ITEMS = frozenset({"queued", "planning_itinerary", "reviewing_itinerary"})


class ChatPlanCapacityError(HTTPException):
    def __init__(self) -> None:
        super().__init__(409, "Background planning capacity is temporarily unavailable")


DraftPublisher = Callable[[ItineraryResponse], Awaitable[None]]
PlanExecutor = Callable[
    [
        AsyncSession,
        str,
        PlanProposalSpecDTO,
        Language,
        tuple[str, ...],
        Callable[[], Awaitable[None]],
        DraftPublisher,
    ],
    Awaitable[None],
]


async def execute_plan(
    db: AsyncSession,
    owner: str,
    plan: PlanProposalSpecDTO,
    language: Language,
    exclusions: tuple[str, ...],
    on_review: Callable[[], Awaitable[None]],
    publish_draft: DraftPublisher,
) -> None:
    await TripPlanningService(db).create_draft_plan_for_chat(
        owner,
        proposal_profile(plan, language),
        title=plan.title or plan.destination_name,
        feedback=[value for value in (plan.variation_focus, plan.notes) if value],
        must_exclude_poi_ids=exclusions,
        on_review=on_review,
        publish_draft=publish_draft,
    )


@dataclass(frozen=True)
class CutoverReadinessReport:
    ready: bool
    admission_open: bool
    active_job_ids: tuple[UUID, ...]
    unsettled_job_ids: tuple[UUID, ...]
    reconciled_job_ids: tuple[UUID, ...]


@dataclass
class _Job:
    owner: str
    view: ChatPlanJobDTO
    language: Language
    worker: asyncio.Task[None] | None = None
    supervisor: asyncio.Task[None] | None = None
    terminal_at: float | None = None
    reservation_settled: asyncio.Event = field(default_factory=asyncio.Event)
    cancel_requested: bool = False
    commit_outcome: Literal["pending", "committed", "rolled_back", "unknown"] = "pending"


class ChatPlanJobManager:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession] | None = None,
        plan_executor: PlanExecutor = execute_plan,
    ) -> None:
        self._sessionmaker = sessionmaker
        self._execute = plan_executor
        self._jobs: dict[UUID, _Job] = {}
        self._accepting = True

    def open_admission(self) -> None:
        self._accepting = True

    def close_admission(self) -> None:
        """Quiesce admission without cancelling or interrupting already-authorized running jobs."""
        self._accepting = False

    def mark_reconciled(self, job_id: UUID) -> None:
        job = self._jobs.get(job_id)
        if job is not None:
            job.commit_outcome = "committed"

    def cutover_readiness(self) -> CutoverReadinessReport:
        """Cutover is ready ONLY when admission is closed and every authorized job is terminal & reconciled."""
        active: list[UUID] = []
        unsettled: list[UUID] = []
        reconciled: list[UUID] = []
        for job_id, job in self._jobs.items():
            is_active = job.view.status == "running" or any(
                item.status in _PENDING_ITEMS for item in job.view.items
            )
            if is_active:
                active.append(job_id)
            if not job.reservation_settled.is_set() or job.commit_outcome in {"pending", "unknown"}:
                unsettled.append(job_id)
            elif not is_active and job.commit_outcome == "committed":
                reconciled.append(job_id)
        ready = (not self._accepting) and (not active) and (not unsettled)
        return CutoverReadinessReport(
            ready=ready,
            admission_open=self._accepting,
            active_job_ids=tuple(active),
            unsettled_job_ids=tuple(unsettled),
            reconciled_job_ids=tuple(reconciled),
        )

    def assert_cutover_ready(self) -> CutoverReadinessReport:
        report = self.cutover_readiness()
        if not report.ready:
            raise HTTPException(
                409,
                "Cannot enable cutover while legacy admission is open or authorized jobs remain unsettled",
            )
        return report

    def _prune(self) -> None:
        now = monotonic()
        finished = sorted(
            (job.terminal_at, job_id)
            for job_id, job in self._jobs.items()
            if job.terminal_at is not None and job.commit_outcome != "unknown"
        )
        excess = len(finished) - 128
        for index, (terminal_at, job_id) in enumerate(finished):
            if index < excess or now - terminal_at >= 1200:
                del self._jobs[job_id]

    def reserve(
        self, owner: str, session_id: UUID, proposal: PlanProposalDTO, language: Language
    ) -> ChatPlanJobDTO:
        if not self._accepting:
            raise ChatPlanCapacityError()
        self._prune()
        active = [job for job in self._jobs.values() if job.view.status == "running"]
        owned = [job for job in active if job.owner == owner]
        if (
            len(active) >= 16
            or len(owned) >= 2
            or any(job.view.agent_session_id == session_id for job in owned)
        ):
            raise ChatPlanCapacityError()
        now = datetime.now(UTC)
        view = ChatPlanJobDTO(
            job_id=uuid4(),
            agent_session_id=session_id,
            proposal_id=proposal.proposal_id,
            status="running",
            plan_count=proposal.plan_count,
            completed_count=0,
            failed_count=0,
            items=tuple(
                ChatPlanJobItemDTO(
                    plan_index=plan.plan_index,
                    destination_id=plan.destination_id,
                    destination_name=plan.destination_name,
                    title=plan.title or plan.destination_name,
                    status="queued",
                )
                for plan in sorted(proposal.plans, key=lambda item: item.plan_index)
            ),
            created_at=now,
            updated_at=now,
        )
        self._jobs[view.job_id] = _Job(owner, view, language)
        return view

    def release(self, job_id: UUID) -> None:
        job = self._jobs.get(job_id)
        if job is None or job.reservation_settled.is_set():
            return
        del self._jobs[job_id]
        job.reservation_settled.set()

    @staticmethod
    def _settle_as_interrupted(job: _Job) -> None:
        if job.reservation_settled.is_set():
            return
        job.view = job.view.model_copy(
            update={
                "status": "cancelled",
                "items": tuple(
                    item.model_copy(update={"status": "cancelled"}) for item in job.view.items
                ),
                "summary_answer": (
                    "Plan approval was interrupted. Planning did not start."
                    if job.language == "en"
                    else "Xác nhận kế hoạch bị gián đoạn. Chưa tạo bản nháp."
                ),
                "updated_at": datetime.now(UTC),
            }
        )
        job.terminal_at = monotonic()
        job.reservation_settled.set()

    async def commit_approval(
        self,
        job_id: UUID,
        proposal: PlanProposalDTO,
        run_id: UUID,
        db: AsyncSession,
        factory: async_sessionmaker[AsyncSession],
    ) -> ChatPlanJobDTO:
        job = self._jobs[job_id]
        try:
            try:
                async with asyncio.timeout(_APPROVAL_STEP_TIMEOUT_SECONDS):
                    await db.commit()
            except (Exception, asyncio.CancelledError) as error:
                committed = await self._reconcile_approval(db, factory, job, run_id)
                if committed is False:
                    job.commit_outcome = "rolled_back"
                    self.release(job_id)
                elif committed is True:
                    job.commit_outcome = "committed"
                    self.start(job_id, proposal, run_id, factory)
                else:
                    job.commit_outcome = "unknown"
                if committed is not True or isinstance(error, asyncio.CancelledError):
                    raise
            else:
                job.commit_outcome = "committed"
                self.start(job_id, proposal, run_id, factory)
            return job.view
        finally:
            self._settle_as_interrupted(job)

    @staticmethod
    async def _reconcile_approval(
        db: AsyncSession,
        factory: async_sessionmaker[AsyncSession],
        job: _Job,
        run_id: UUID,
    ) -> bool | None:
        try:
            async with asyncio.timeout(_APPROVAL_STEP_TIMEOUT_SECONDS):
                await db.rollback()
        except Exception as error:
            logger.warning("Background plan approval cleanup failed (%s)", type(error).__name__)
        for _ in range(_APPROVAL_CHECK_ATTEMPTS):
            try:
                async with asyncio.timeout(_APPROVAL_STEP_TIMEOUT_SECONDS), factory() as fresh:
                    # Reacquire the approval lock before treating a missing acknowledgement as rollback.
                    await fresh.scalar(
                        select(AgentSessionModel.agent_session_id)
                        .where(
                            AgentSessionModel.agent_session_id == job.view.agent_session_id,
                            AgentSessionModel.user_id == job.owner,
                        )
                        .with_for_update()
                    )
                    acknowledgement = await fresh.scalar(
                        select(MessageModel.message_id).where(
                            MessageModel.agent_session_id == job.view.agent_session_id,
                            MessageModel.user_id == job.owner,
                            MessageModel.role == "assistant",
                            MessageModel.run_id == str(run_id),
                            MessageModel.metadata_json.contains(
                                {"plan_job_id": str(job.view.job_id)}
                            ),
                        )
                    )
                    return acknowledgement is not None
            except Exception as error:
                logger.warning("Background plan approval check failed (%s)", type(error).__name__)
        return None

    def start(
        self,
        job_id: UUID,
        proposal: PlanProposalDTO,
        run_id: UUID,
        sessionmaker: async_sessionmaker[AsyncSession],
    ) -> None:
        job = self._jobs.get(job_id)
        if job is None or job.reservation_settled.is_set():
            return
        if not self._accepting:
            self._settle_as_interrupted(job)
            return
        if job.commit_outcome == "pending":
            job.commit_outcome = "committed"
        factory = self._sessionmaker if self._sessionmaker is not None else sessionmaker
        job.worker = asyncio.create_task(self._run_plans(job, proposal, job.language, factory))
        job.supervisor = asyncio.create_task(
            self._finalize(job, job.worker, proposal, job.language, run_id, factory)
        )
        job.reservation_settled.set()

    def _owned(self, owner: str, job_id: UUID) -> _Job:
        self._prune()
        job = self._jobs.get(job_id)
        if job is None or job.owner != owner or not job.reservation_settled.is_set():
            raise HTTPException(404, "Background planning job not found")
        return job

    def get(self, owner: str, job_id: UUID) -> ChatPlanJobDTO:
        return self._owned(owner, job_id).view

    def list_for_session(self, owner: str, session_id: UUID) -> tuple[ChatPlanJobDTO, ...]:
        self._prune()
        return tuple(
            job.view
            for job in reversed(self._jobs.values())
            if job.owner == owner
            and job.view.agent_session_id == session_id
            and job.reservation_settled.is_set()
        )

    @staticmethod
    def _cancel(job: _Job) -> None:
        if job.worker and not job.worker.done() and not job.worker.cancelling():
            job.worker.cancel()

    async def cancel(self, owner: str, job_id: UUID) -> ChatPlanJobDTO:
        job = self._owned(owner, job_id)
        if job.view.status != "running" or not any(
            item.status in _PENDING_ITEMS for item in job.view.items
        ):
            return job.view
        job.cancel_requested = True
        self._cancel(job)
        if job.supervisor:
            await asyncio.shield(job.supervisor)
        return job.view

    async def shutdown(self) -> None:
        self._accepting = False
        jobs = tuple(job for job in self._jobs.values() if job.view.status == "running")
        for job in jobs:
            self._cancel(job)
        try:
            async with asyncio.timeout(
                (_APPROVAL_CHECK_ATTEMPTS + 2) * _APPROVAL_STEP_TIMEOUT_SECONDS
            ):
                await asyncio.gather(*(job.reservation_settled.wait() for job in jobs))
        except TimeoutError:
            logger.warning("Background plan approval settlement exceeded the shutdown deadline")
        finally:
            for job in jobs:
                self._settle_as_interrupted(job)
        await asyncio.gather(*(job.supervisor for job in jobs if job.supervisor))

    def clear(self) -> None:
        self._jobs.clear()
        self.open_admission()

    @staticmethod
    def _update_item(
        job: _Job,
        plan_index: int,
        status: ChatPlanJobItemStatus,
        *,
        card: PlanBoardCardDTO | None = None,
        error: str | None = None,
    ) -> None:
        items = tuple(
            item.model_copy(update={"status": status, "card": card, "error_message": error})
            if item.plan_index == plan_index
            else item
            for item in job.view.items
        )
        cards = tuple(item.card for item in items if item.card is not None)
        job.view = job.view.model_copy(
            update={
                "items": items,
                "created_plans": cards,
                "completed_count": len(cards),
                "failed_count": sum(item.status == "failed" for item in items),
                "updated_at": datetime.now(UTC),
            }
        )

    async def _run_plans(
        self,
        job: _Job,
        proposal: PlanProposalDTO,
        language: Language,
        factory: async_sessionmaker[AsyncSession],
    ) -> None:
        lanes: dict[str, list[PlanProposalSpecDTO]] = {}
        for plan in sorted(proposal.plans, key=lambda item: item.plan_index):
            lanes.setdefault(plan.destination_id, []).append(plan)
        await asyncio.gather(
            *(self._run_lane(job, plans, language, factory) for plans in lanes.values())
        )

    async def _run_lane(
        self,
        job: _Job,
        plans: list[PlanProposalSpecDTO],
        language: Language,
        factory: async_sessionmaker[AsyncSession],
    ) -> None:
        visited: set[str] = set()

        async def reviewing(plan_index: int) -> None:
            self._update_item(job, plan_index, "reviewing_itinerary")

        for plan in plans:
            self._update_item(job, plan.plan_index, "planning_itinerary")
            try:
                async with factory() as db:
                    publish = partial(
                        self._publish_draft, job, plan, language, db, factory, visited
                    )
                    await self._execute(
                        db,
                        job.owner,
                        plan,
                        language,
                        tuple(sorted(visited)),
                        partial(reviewing, plan.plan_index),
                        publish,
                    )
            except Exception as error:
                invalid = isinstance(error, HTTPException) and error.status_code == 422
                if not invalid:
                    logger.warning("Background plan failed (%s)", type(error).__name__)
                reason = (
                    _validation_error(language)
                    if invalid
                    else (
                        "Could not create this draft."
                        if language == "en"
                        else "Không thể tạo kế hoạch nháp này."
                    )
                )
                self._update_item(job, plan.plan_index, "failed", error=reason)

    async def _publish_draft(
        self,
        job: _Job,
        plan: PlanProposalSpecDTO,
        language: Language,
        db: AsyncSession,
        factory: async_sessionmaker[AsyncSession],
        visited: set[str],
        itinerary: ItineraryResponse,
    ) -> None:
        if itinerary.validation_status == "invalid":
            raise HTTPException(422, "Generated itinerary failed validation")

        async def commit_and_record() -> None:
            try:
                async with asyncio.timeout(_DATABASE_STEP_TIMEOUT_SECONDS):
                    await db.commit()
                    await self._record_card(job, plan, language, db, itinerary, visited)
            except Exception:
                async with (
                    asyncio.timeout(_DATABASE_STEP_TIMEOUT_SECONDS),
                    factory() as recovery_db,
                ):
                    await self._record_card(job, plan, language, recovery_db, itinerary, visited)

        publication = asyncio.create_task(commit_and_record())
        try:
            await asyncio.shield(publication)
        except asyncio.CancelledError:
            try:
                await publication
            except Exception as error:
                logger.warning(
                    "Cancelled draft publication could not be confirmed (%s)", type(error).__name__
                )
            raise

    async def _record_card(
        self,
        job: _Job,
        plan: PlanProposalSpecDTO,
        language: Language,
        db: AsyncSession,
        itinerary: ItineraryResponse,
        visited: set[str],
    ) -> None:
        row = await TripService(db).get_trip(job.owner, itinerary.trip_id)
        attention = (
            not itinerary.review_complete
            or itinerary.requires_user_attention
            or itinerary.has_high_findings
        )
        error = None
        if not itinerary.review_complete:
            error = (
                "The review is incomplete. Check this draft before confirming."
                if language == "en"
                else "Đánh giá chưa hoàn tất. Hãy kiểm tra bản nháp trước khi xác nhận."
            )
        elif attention:
            error = (
                "Review findings need your attention before confirmation."
                if language == "en"
                else "Cần xem xét kết quả đánh giá trước khi xác nhận."
            )
        visited.update(
            slot.poi_id
            for day in itinerary.itinerary.days
            for slot in day.slots
            if slot.poi_id and not (slot.slot_role or "").startswith("lodging_")
        )
        self._update_item(
            job,
            plan.plan_index,
            "completed",
            card=PlanBoardCardDTO(
                trip_id=row.trip_id,
                title=row.title,
                destination_id=plan.destination_id,
                start_date=row.start_date,
                end_date=row.end_date,
                status="draft",
                itinerary_confirmation="draft",
                budget_total_vnd=plan.budget_total_vnd,
                created_at=row.created_at,
                validation_status=itinerary.validation_status,
                review_complete=itinerary.review_complete,
                requires_user_attention=attention,
                error_message=error,
                **plan_board_preview(itinerary.itinerary),
            ),
        )

    async def _finalize(
        self,
        job: _Job,
        worker: asyncio.Task[None],
        proposal: PlanProposalDTO,
        language: Language,
        run_id: UUID,
        factory: async_sessionmaker[AsyncSession],
    ) -> None:
        done, _ = await asyncio.wait((worker,), timeout=_EXECUTION_TIMEOUT_SECONDS)
        timed_out = not done
        if timed_out:
            self._cancel(job)
        await asyncio.gather(worker, return_exceptions=True)
        cancelled = job.cancel_requested or (worker.cancelled() and not timed_out)
        for item in job.view.items:
            if item.status in _PENDING_ITEMS:
                self._update_item(
                    job,
                    item.plan_index,
                    "cancelled" if cancelled else "failed",
                    error=(
                        "Planning timed out."
                        if language == "en"
                        else "Đã hết thời gian tạo kế hoạch."
                    )
                    if timed_out and not cancelled
                    else None,
                )
        status: ChatPlanJobStatus = (
            "cancelled" if cancelled else "completed" if job.view.created_plans else "failed"
        )
        summary: str | None = None
        message_id = None
        if not cancelled or job.view.created_plans:
            summary = _outcome_answer(
                job.view, language, status, timed_out=timed_out and not cancelled
            )
            message_id = await self._deliver(job, proposal, language, run_id, factory, summary)
            if message_id is None:
                if job.view.created_plans:
                    summary += (
                        " Could not save this result in chat. Open your drafts here or in Plans."
                        if language == "en"
                        else " Chưa lưu được kết quả vào chat. Hãy mở bản nháp ở đây hoặc trong Kế hoạch."
                    )
                else:
                    summary += (
                        " Could not save this result in chat."
                        if language == "en"
                        else " Chưa lưu được kết quả vào chat."
                    )
        job.view = job.view.model_copy(
            update={
                "status": status,
                "summary_answer": summary,
                "result_message_id": message_id,
                "updated_at": datetime.now(UTC),
            }
        )
        job.terminal_at = monotonic()
        self._prune()

    async def _deliver(
        self,
        job: _Job,
        proposal: PlanProposalDTO,
        language: Language,
        run_id: UUID,
        factory: async_sessionmaker[AsyncSession],
        summary: str,
    ) -> UUID | None:
        for delay in _DELIVERY_RETRY_DELAYS:
            await asyncio.sleep(delay)
            try:
                async with asyncio.timeout(_DATABASE_STEP_TIMEOUT_SECONDS):
                    return await self._persist_delivery(
                        job, proposal, language, run_id, factory, summary
                    )
            except Exception as error:
                logger.warning(
                    "Background plan delivery could not be saved (%s)", type(error).__name__
                )
        try:
            async with asyncio.timeout(_DATABASE_STEP_TIMEOUT_SECONDS), factory() as db:
                return await self._delivery_id(db, job)
        except Exception as error:
            logger.warning(
                "Background plan delivery could not be checked (%s)", type(error).__name__
            )
            return None

    @staticmethod
    async def _delivery_id(db: AsyncSession, job: _Job) -> UUID | None:
        return await db.scalar(
            select(MessageModel.message_id).where(
                MessageModel.message_id == job.view.job_id,
                MessageModel.agent_session_id == job.view.agent_session_id,
                MessageModel.user_id == job.owner,
                MessageModel.role == "assistant",
                MessageModel.metadata_json.contains(
                    {
                        "background_plan_delivery": True,
                        "plan_job_id": str(job.view.job_id),
                    }
                ),
            )
        )

    @staticmethod
    async def _persist_delivery(
        job: _Job,
        proposal: PlanProposalDTO,
        language: Language,
        run_id: UUID,
        factory: async_sessionmaker[AsyncSession],
        summary: str,
    ) -> UUID | None:
        async with factory() as db:
            session = await db.scalar(
                select(AgentSessionModel)
                .where(
                    AgentSessionModel.agent_session_id == job.view.agent_session_id,
                    AgentSessionModel.user_id == job.owner,
                    AgentSessionModel.kind == "place_qa",
                    AgentSessionModel.trip_id.is_(None),
                )
                .with_for_update()
            )
            if session is None:
                return None
            existing_id = await ChatPlanJobManager._delivery_id(db, job)
            if existing_id is not None:
                return existing_id
            now = datetime.now(UTC)
            if session.updated_at is not None:
                now = max(now, session.updated_at + timedelta(microseconds=1))
            session.updated_at = now
            message_id = job.view.job_id
            db.add(
                MessageModel(
                    message_id=message_id,
                    agent_session_id=job.view.agent_session_id,
                    user_id=job.owner,
                    role="assistant",
                    content=summary,
                    citations_json=[],
                    metadata_json={
                        "language": language,
                        "intent": "trip",
                        "request_intent": "auto",
                        "background_plan_delivery": True,
                        "plan_job_id": str(job.view.job_id),
                        "plan_proposal": proposal.model_dump(mode="json"),
                        "created_plans": [
                            card.model_dump(mode="json") for card in job.view.created_plans
                        ],
                    },
                    run_id=str(run_id),
                    created_at=now,
                )
            )
            await db.commit()
            return message_id


def _validation_error(language: Language) -> str:
    return (
        "This draft did not pass validation."
        if language == "en"
        else "Kế hoạch nháp này không vượt qua bước kiểm tra tính hợp lệ."
    )


def _outcome_answer(
    job: ChatPlanJobDTO,
    language: Language,
    status: ChatPlanJobStatus,
    *,
    timed_out: bool,
) -> str:
    attention = sum(card.requires_user_attention is True for card in job.created_plans)
    reviewed = job.completed_count - attention
    validation_failed = sum(item.error_message == _validation_error(language) for item in job.items)
    if status == "failed" and not timed_out and not validation_failed:
        return (
            f"Could not create {job.plan_count}/{job.plan_count} draft plans. Please try again later."
            if language == "en"
            else f"Không thể tạo {job.plan_count}/{job.plan_count} kế hoạch nháp. Vui lòng thử lại sau."
        )
    parts = []
    if language == "en":
        if status == "cancelled":
            parts.append("Background planning cancelled.")
        elif timed_out:
            parts.append("Background planning timed out.")
        if reviewed == job.plan_count:
            return f"Created {reviewed}/{job.plan_count} draft plans."
        if job.created_plans:
            parts.append(f"Created {reviewed}/{job.plan_count} fully reviewed draft plans.")
        if attention:
            drafts = "draft needs" if attention == 1 else "drafts need"
            parts.append(f"{attention} {drafts} your attention before confirmation.")
        if job.failed_count:
            parts.append(f"Could not create {job.failed_count}/{job.plan_count} draft plans.")
        if validation_failed:
            drafts = "draft" if validation_failed == 1 else "drafts"
            parts.append(f"{validation_failed} {drafts} did not pass validation.")
    else:
        if status == "cancelled":
            parts.append("Đã huỷ tạo kế hoạch nền.")
        elif timed_out:
            parts.append("Đã hết thời gian tạo kế hoạch nền.")
        if reviewed == job.plan_count:
            return f"Đã tạo {reviewed}/{job.plan_count} kế hoạch nháp."
        if job.created_plans:
            parts.append(
                f"Đã tạo {reviewed}/{job.plan_count} kế hoạch nháp đã được đánh giá đầy đủ."
            )
        if attention:
            parts.append(f"{attention} kế hoạch nháp cần bạn xem xét trước khi xác nhận.")
        if job.failed_count:
            parts.append(f"Không thể tạo {job.failed_count}/{job.plan_count} kế hoạch nháp.")
        if validation_failed:
            parts.append(
                f"{validation_failed} kế hoạch nháp không vượt qua bước kiểm tra tính hợp lệ."
            )
    return " ".join(parts)


CHAT_PLAN_JOBS = ChatPlanJobManager()
