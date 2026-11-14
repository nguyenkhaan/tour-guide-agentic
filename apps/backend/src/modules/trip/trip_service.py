import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from typing import Any

from fastapi import HTTPException
from fastapi import status as http_status
from pydantic import ValidationError
from sqlalchemy import ColumnElement, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import Actor, AuthenticatedRunContext
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.trip.contract import (
    TripCommand,
    TripWorkflowDeps,
    TripWorkflowResult,
)
from src.agentic.workflows.trip.graph import create_trip_workflow
from src.api.dtos.trip_profile import get_enabled_destination_ids
from src.api.dtos.trip_state import CheckpointReason, TripState
from src.models.approval_records import ApprovalRecordModel
from src.models.trace_events import TraceEventModel
from src.models.trip_alerts import TripAlertModel
from src.models.trip_states import TripStateModel
from src.models.trip_summaries import TripSummaryModel
from src.modules.trip.trip_dto import (
    ApprovalAction,
    TripAlertClosingStatus,
    TripAlertSeverity,
    TripAlertStatus,
    TripStatus,
)

MAX_TRACE_EVENTS = 500
# Always reload rows from the database: the session may already hold an older
# copy of the same trip, and a stale version would defeat compare-and-swap.
FRESH_ROWS = {"populate_existing": True}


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
        self, user_id: str, trip_id: uuid.UUID, *, expected_version: int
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
        confirmed_state = state.model_copy(update={"itinerary_confirmation": "confirmed"})
        return await self.update_trip_state(
            user_id,
            trip_id,
            expected_version=expected_version,
            state_json=confirmed_state.model_dump(mode="json"),
            status="planned",
            destination_id=trip.destination_id,
        )

    async def list_trips(
        self, user_id: str, *, limit: int, destination_id: str | None = None
    ) -> Sequence[TripStateModel]:
        _ensure_supported_destination(destination_id)
        conditions = [
            TripStateModel.user_id == user_id,
            TripStateModel.deleted_at.is_(None),
            TripStateModel.expires_at > func.now(),
        ]
        if destination_id is not None:
            conditions.append(TripStateModel.destination_id == destination_id)
        result = await self._session.scalars(
            select(TripStateModel)
            .where(*conditions)
            .order_by(TripStateModel.updated_at.desc(), TripStateModel.trip_id)
            .limit(limit)
            .execution_options(**FRESH_ROWS)
        )
        return result.all()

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

    async def list_trace_events(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        *,
        run_id: str | None = None,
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
            .limit(MAX_TRACE_EVENTS)
            .execution_options(**FRESH_ROWS)
        )
        if run_id is not None:
            statement = statement.where(TraceEventModel.run_id == run_id)
        return (await self._session.scalars(statement)).all()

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
