"""Service managing itinerary proposal storage, fixed-order locking, and atomic confirmation."""

import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi import status as http_status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.models.memory_items import MemoryItemModel
from src.models.messages import MessageModel
from src.models.trip_states import TripStateModel
from src.modules.itinerary_proposal.itinerary_proposal_dto import (
    ITINERARY_PROPOSAL_STORAGE_KEY,
    ConfirmItineraryProposalRequest,
    ItineraryProposalIdempotencyReceipt,
    ItineraryProposalResponse,
    ItineraryProposalResult,
    ItineraryProposalStorageV1,
    compute_confirm_payload_digest,
    compute_proposal_digest,
    parse_proposal_storage,
    project_public_proposal,
)
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import MemoryProposalService
from src.modules.trip.trip_dto import (
    ItineraryCandidate,
    ItineraryUpdateIntent,
    PrepareItineraryRequest,
    TripResponse,
)
from src.modules.trip.trip_service import FRESH_ROWS, TripService, _owned_active_trip
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_profile_dto import TripProfile
from src.shared.trip_state_dto import TripState

PROPOSAL_TTL = timedelta(minutes=30)
DEFAULT_PROPOSAL_MESSAGE = (
    "Đã chuẩn bị bản xem trước lịch trình. Vui lòng xem lại và xác nhận để áp dụng."
)


class ItineraryProposalService:
    """Owner-scoped proposal lifecycle: internal issue + public get/confirm/cancel."""

    def __init__(
        self,
        db: AsyncSession,
        *,
        trip_service: TripService | None = None,
        memory_proposals: MemoryProposalService | None = None,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self._db = db
        self._trips = trip_service or TripService(db)
        self._memory_proposals = memory_proposals or MemoryProposalService(MemoryService(db))
        self._now = now_fn or (lambda: datetime.now(UTC))

    async def prepare_chat_update(
        self,
        user: AuthenticatedUser,
        session_id: UUID,
        *,
        trip_id: UUID | None,
        base_version: int | None,
        destination_id: str | None,
        content: str,
        intent: ItineraryUpdateIntent,
        language: Literal["vi", "en"],
    ) -> tuple[str, ItineraryProposalResponse | None]:
        """Prepare only. This path cannot confirm a proposal or mutate a trip."""
        from src.modules.trip.trip_planning_service import TripPlanningService

        english = language == "en"
        normalized = re.sub(r"[^\w\s]", "", content.casefold()).strip()
        if normalized in {
            "ok",
            "okay",
            "yes",
            "đồng ý",
            "xác nhận",
            "confirm",
            "hello",
            "hi",
            "chào",
            "xin chào",
            "cảm ơn",
            "thanks",
            "thank you",
        }:
            return (
                "Use the preview's confirmation button to save changes."
                if english
                else "Hãy dùng nút xác nhận trên bản xem trước để lưu thay đổi.",
                None,
            )
        if trip_id is None or base_version is None or destination_id is None:
            return (
                "Please select the trip to edit first."
                if english
                else "Vui lòng chọn chuyến cần sửa trước khi lập bản xem trước.",
                None,
            )
        # Reject malformed/cross-destination model constraints before any planner call.
        registry = DestinationRegistry()
        allowed = {str(poi["poi_id"]) for poi in registry.list_pois(destination_id)}
        if any(
            poi not in allowed
            for poi in (*intent.must_include_poi_ids, *intent.must_exclude_poi_ids)
        ):
            return (
                "Please choose a verified place in this trip's destination."
                if english
                else "Hãy chọn địa điểm có dữ liệu trong điểm đến của chuyến đang mở.",
                None,
            )
        if intent.changes_trip_dates or (intent.requested_duration_days or 0) > 5:
            return (
                "Changing trip dates or duration is not supported. Please create a new trip."
                if english
                else "Chưa hỗ trợ sửa ngày hoặc thời lượng này; hãy tạo chuyến mới.",
                None,
            )
        await self.supersede_pending(user, session_id)
        request = PrepareItineraryRequest(
            operation="update",
            target_trip_id=trip_id,
            base_version=base_version,
            instruction=content,
            **intent.model_dump(exclude={"changes_trip_dates"}),
        )
        try:
            prepared = await TripPlanningService(self._db, session_jti=user.jti).prepare_candidate(
                user,
                request,
                session_id=session_id,
            )
        except HTTPException as exc:
            if exc.status_code not in {404, 409}:
                raise
            await self._db.rollback()
            return (
                "The trip changed or has a pending incident. Reopen it and resolve pending decisions before requesting a new preview."
                if english
                else "Chuyến đi đã thay đổi hoặc có sự cố đang chờ xử lý. Hãy mở lại lịch trình, xử lý quyết định đang chờ rồi yêu cầu bản xem trước mới.",
                None,
            )
        if prepared.status != "ready" or prepared.candidate is None:
            return (
                prepared.message
                or ("No changes were saved." if english else "Chưa lưu thay đổi nào."),
                None,
            )
        candidate = prepared.candidate
        if (
            candidate.operation != "update"
            or candidate.target_trip_id != trip_id
            or candidate.base_version != base_version
            or candidate.destination_id != destination_id
        ):
            raise HTTPException(409, "Candidate binding mismatch")
        answer = (
            "Review the itinerary changes below. Nothing has been saved; booking approvals remain separate."
            if english
            else "Hãy xem phần thay đổi lịch trình bên dưới. Chưa lưu thay đổi; booking vẫn cần xác nhận riêng."
        )
        proposal = await self.issue(user, session_id, candidate, content=answer)
        return answer, proposal

    async def supersede_pending(self, user: AuthenticatedUser, session_id: UUID) -> None:
        """Invalidate previous previews before preparing a changed draft."""
        try:
            await self._lock_owned_session(session_id, user.user_id)
            rows = await self._lock_session_proposal_messages(session_id, user.user_id)
            for row in rows:
                parsed = parse_proposal_storage(
                    row.metadata_json.get(ITINERARY_PROPOSAL_STORAGE_KEY)
                )
                if parsed is not None and parsed.status == "awaiting_confirmation":
                    row.metadata_json = {
                        **row.metadata_json,
                        ITINERARY_PROPOSAL_STORAGE_KEY: parsed.model_copy(
                            update={"status": "superseded"}
                        ).model_dump(mode="json"),
                    }
            await self._db.commit()
        except Exception:
            await self._db.rollback()
            raise

    async def issue(
        self,
        user: AuthenticatedUser,
        session_id: UUID,
        candidate: ItineraryCandidate,
        *,
        content: str | None = None,
        message_id: UUID | None = None,
    ) -> ItineraryProposalResponse:
        """Internal-only: persist a computed candidate preview into session message metadata."""
        if candidate.session_id != session_id:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Candidate session mismatch",
            )
        if candidate.validation.status == "invalid":
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Cannot issue proposal for an invalid itinerary candidate",
            )

        try:
            session = await self._lock_owned_session(session_id, user.user_id)
            if session.destination_id is not None and (
                session.destination_id != candidate.destination_id
            ):
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Session destination mismatch",
                )
            if (
                candidate.operation == "update"
                and session.trip_id is not None
                and session.trip_id != candidate.target_trip_id
            ):
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Session trip mismatch",
                )

            existing_rows = await self._lock_session_proposal_messages(session_id, user.user_id)
            max_revision = 0
            for existing in existing_rows:
                raw_storage = (existing.metadata_json or {}).get(ITINERARY_PROPOSAL_STORAGE_KEY)
                parsed = parse_proposal_storage(raw_storage)
                if parsed is None:
                    continue
                if parsed.revision > max_revision:
                    max_revision = parsed.revision
                if parsed.status == "awaiting_confirmation":
                    superseded = parsed.model_copy(update={"status": "superseded"})
                    existing.metadata_json = {
                        **dict(existing.metadata_json or {}),
                        ITINERARY_PROPOSAL_STORAGE_KEY: superseded.model_dump(mode="json"),
                    }

            now = self._now()
            revision = max_revision + 1
            proposal_id = message_id or uuid4()
            digest = compute_proposal_digest(candidate, revision=revision)
            storage = ItineraryProposalStorageV1(
                schema_version=1,
                proposal_id=proposal_id,
                session_id=session_id,
                revision=revision,
                digest=digest,
                status="awaiting_confirmation",
                candidate=candidate,
                created_at=now,
                expires_at=now + PROPOSAL_TTL,
            )
            storage_dict = storage.model_dump(mode="json")
            row = MessageModel(
                message_id=proposal_id,
                agent_session_id=session_id,
                user_id=user.user_id,
                role="assistant",
                content=(content or DEFAULT_PROPOSAL_MESSAGE).strip() or DEFAULT_PROPOSAL_MESSAGE,
                citations_json=[],
                metadata_json={ITINERARY_PROPOSAL_STORAGE_KEY: storage_dict},
                run_id=str(candidate.run_id),
                created_at=now,
            )
            session.updated_at = now
            self._db.add(row)
            await self._db.flush()
            await self._db.commit()
        except Exception:
            await self._db.rollback()
            raise

        projected = project_public_proposal(storage_dict, now=now)
        assert projected is not None
        return projected

    async def get(
        self,
        user: AuthenticatedUser,
        session_id: UUID,
        proposal_id: UUID,
    ) -> ItineraryProposalResponse:
        await self._get_owned_session(session_id, user.user_id)
        message = await self._get_proposal_message(session_id, proposal_id, user.user_id)
        projected = project_public_proposal(
            (message.metadata_json or {}).get(ITINERARY_PROPOSAL_STORAGE_KEY),
            now=self._now(),
        )
        if projected is None or projected.proposal_id != proposal_id:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Itinerary proposal not found",
            )
        return projected

    async def confirm(
        self,
        user: AuthenticatedUser,
        session_id: UUID,
        proposal_id: UUID,
        body: ConfirmItineraryProposalRequest,
    ) -> ItineraryProposalResult:
        """Atomically apply the exact previewed candidate snapshot in one short transaction.

        Fixed lock order: session -> proposal message -> trip (if update) -> memory dependencies.
        Never invokes a model or external API while holding database locks.
        """
        payload_digest = compute_confirm_payload_digest(body)
        now = self._now()

        try:
            # 1. Lock session
            session = await self._lock_owned_session(session_id, user.user_id)
            # 2. Lock proposal message
            message = await self._lock_proposal_message(session_id, proposal_id, user.user_id)
            raw_storage = (message.metadata_json or {}).get(ITINERARY_PROPOSAL_STORAGE_KEY)
            storage = parse_proposal_storage(raw_storage)
            if (
                storage is None
                or storage.proposal_id != proposal_id
                or storage.session_id != session_id
            ):
                raise HTTPException(
                    status_code=http_status.HTTP_404_NOT_FOUND,
                    detail="Itinerary proposal not found",
                )

            expected_digest = compute_proposal_digest(storage.candidate, revision=storage.revision)
            if storage.digest != expected_digest:
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Itinerary proposal integrity check failed",
                )

            # Idempotent replay handling for already-applied proposals.
            if storage.status == "applied":
                receipt = storage.confirm_receipt
                if receipt is not None and receipt.idempotency_key == body.idempotency_key:
                    if (
                        receipt.owner_id == user.user_id
                        and receipt.session_id == session_id
                        and receipt.proposal_id == proposal_id
                        and receipt.action == "confirm"
                        and receipt.payload_digest == payload_digest
                    ):
                        trip_row = await self._get_optional_owned_trip(
                            user.user_id, receipt.result_trip_id
                        )
                        trip_dto = (
                            TripResponse.model_validate(trip_row) if trip_row is not None else None
                        )
                        projected = project_public_proposal(
                            storage.model_dump(mode="json"), now=now
                        )
                        assert projected is not None
                        await self._db.rollback()
                        return ItineraryProposalResult(
                            proposal=projected,
                            trip=trip_dto,
                            version=receipt.result_trip_version,
                        )
                    raise HTTPException(
                        status_code=http_status.HTTP_409_CONFLICT,
                        detail="Idempotency key was already used with a different confirmation payload",
                    )
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Itinerary proposal has already been applied",
                )

            if storage.status == "cancelled":
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Itinerary proposal was cancelled",
                )
            if storage.status == "superseded":
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Itinerary proposal was superseded by a newer revision",
                )
            if storage.status == "preparing":
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Itinerary proposal is not ready for confirmation",
                )
            if storage.status == "expired" or storage.expires_at <= now:
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Itinerary proposal has expired; please generate a new preview",
                )

            if body.revision != storage.revision:
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Itinerary proposal revision mismatch",
                )
            if body.digest != expected_digest:
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Itinerary proposal digest mismatch",
                )

            candidate = storage.candidate
            if candidate.validation.status == "invalid":
                raise HTTPException(
                    status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Itinerary proposal is invalid",
                )
            if candidate.review.has_high_findings and not body.acknowledge_high_findings:
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="High review findings require explicit acknowledgement",
                )
            if session.destination_id is not None and (
                session.destination_id != candidate.destination_id
            ):
                raise HTTPException(
                    status_code=http_status.HTTP_409_CONFLICT,
                    detail="Session destination mismatch",
                )

            # 3. Lock target trip (for update operations) and validate snapshot freshness.
            current_profile: TripProfile | None = candidate.profile
            if candidate.operation == "update":
                if candidate.target_trip_id is None or candidate.base_version is None:
                    raise HTTPException(
                        status_code=http_status.HTTP_409_CONFLICT,
                        detail="Invalid update proposal target",
                    )
                if session.trip_id is not None and session.trip_id != candidate.target_trip_id:
                    raise HTTPException(
                        status_code=http_status.HTTP_409_CONFLICT,
                        detail="Session trip mismatch",
                    )
                trip_row = await self._lock_owned_trip(user.user_id, candidate.target_trip_id)
                if trip_row is None:
                    raise HTTPException(
                        status_code=http_status.HTTP_409_CONFLICT,
                        detail="Target trip no longer exists or is unavailable",
                    )
                if trip_row.version != candidate.base_version:
                    raise HTTPException(
                        status_code=http_status.HTTP_409_CONFLICT,
                        detail="Trip state has changed; reload it and try again",
                    )
                if trip_row.destination_id != candidate.destination_id:
                    raise HTTPException(
                        status_code=http_status.HTTP_409_CONFLICT,
                        detail="Trip destination mismatch",
                    )
                try:
                    existing_state = TripState.model_validate(dict(trip_row.state_json or {}))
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
                current_profile = existing_state.profile

            # 4. Lock & revalidate memory / trip-only dependencies in fixed order.
            memory_ids = tuple(
                sorted(
                    {dep.ref_id for dep in candidate.dependencies if dep.kind == "memory"},
                    key=str,
                )
            )
            if memory_ids:
                await self._lock_memory_dependencies(user.user_id, memory_ids)
            await self._memory_proposals.validate_itinerary_dependencies(
                user, candidate, current_profile=current_profile
            )

            # 5. Apply candidate snapshot and persist applied marker in ONE transaction.
            trip_response = await self._trips.apply_itinerary_candidate(
                user.user_id,
                candidate,
                acknowledge_high_findings=body.acknowledge_high_findings,
            )

            receipt = ItineraryProposalIdempotencyReceipt(
                idempotency_key=body.idempotency_key,
                owner_id=user.user_id,
                session_id=session_id,
                proposal_id=proposal_id,
                action="confirm",
                payload_digest=payload_digest,
                result_trip_id=trip_response.trip_id,
                result_trip_version=trip_response.version,
                recorded_at=now,
            )
            updated_storage = storage.model_copy(
                update={
                    "status": "applied",
                    "applied_at": now,
                    "result_trip_id": trip_response.trip_id,
                    "result_trip_version": trip_response.version,
                    "confirm_receipt": receipt,
                }
            )
            updated_dict = updated_storage.model_dump(mode="json")
            message.metadata_json = {
                **dict(message.metadata_json or {}),
                ITINERARY_PROPOSAL_STORAGE_KEY: updated_dict,
            }
            session.updated_at = now
            await self._db.flush()
            await self._db.commit()
        except Exception:
            await self._db.rollback()
            raise

        projected = project_public_proposal(updated_dict, now=now)
        assert projected is not None
        return ItineraryProposalResult(
            proposal=projected,
            trip=trip_response,
            version=trip_response.version,
        )

    async def cancel(
        self,
        user: AuthenticatedUser,
        session_id: UUID,
        proposal_id: UUID,
    ) -> ItineraryProposalResponse:
        """Cancel an unapplied proposal; if commit already won the race, return final applied state."""
        now = self._now()
        try:
            session = await self._lock_owned_session(session_id, user.user_id)
            message = await self._lock_proposal_message(session_id, proposal_id, user.user_id)
            raw_storage = (message.metadata_json or {}).get(ITINERARY_PROPOSAL_STORAGE_KEY)
            storage = parse_proposal_storage(raw_storage)
            if (
                storage is None
                or storage.proposal_id != proposal_id
                or storage.session_id != session_id
            ):
                raise HTTPException(
                    status_code=http_status.HTTP_404_NOT_FOUND,
                    detail="Itinerary proposal not found",
                )

            if storage.status in ("applied", "cancelled", "superseded", "expired"):
                projected = project_public_proposal(storage.model_dump(mode="json"), now=now)
                assert projected is not None
                await self._db.rollback()
                return projected

            if storage.status == "awaiting_confirmation" and storage.expires_at <= now:
                expired_storage = storage.model_copy(update={"status": "expired"})
                expired_dict = expired_storage.model_dump(mode="json")
                message.metadata_json = {
                    **dict(message.metadata_json or {}),
                    ITINERARY_PROPOSAL_STORAGE_KEY: expired_dict,
                }
                await self._db.flush()
                await self._db.commit()
                projected = project_public_proposal(expired_dict, now=now)
                assert projected is not None
                return projected

            cancelled_storage = storage.model_copy(
                update={"status": "cancelled", "cancelled_at": now}
            )
            cancelled_dict = cancelled_storage.model_dump(mode="json")
            message.metadata_json = {
                **dict(message.metadata_json or {}),
                ITINERARY_PROPOSAL_STORAGE_KEY: cancelled_dict,
            }
            session.updated_at = now
            await self._db.flush()
            await self._db.commit()
        except Exception:
            await self._db.rollback()
            raise

        projected = project_public_proposal(cancelled_dict, now=now)
        assert projected is not None
        return projected

    # ------------------------------------------------------------------ row lookups & locks

    async def _get_owned_session(self, session_id: UUID, user_id: str) -> AgentSessionModel:
        row = await self._db.scalar(
            select(AgentSessionModel)
            .where(
                AgentSessionModel.agent_session_id == session_id,
                AgentSessionModel.user_id == user_id,
            )
            .execution_options(**FRESH_ROWS)
        )
        if row is None:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Agent session not found",
            )
        return row

    async def _lock_owned_session(self, session_id: UUID, user_id: str) -> AgentSessionModel:
        row = await self._db.scalar(
            select(AgentSessionModel)
            .where(
                AgentSessionModel.agent_session_id == session_id,
                AgentSessionModel.user_id == user_id,
            )
            .with_for_update()
            .execution_options(**FRESH_ROWS)
        )
        if row is None:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Agent session not found",
            )
        return row

    async def _get_proposal_message(
        self, session_id: UUID, proposal_id: UUID, user_id: str
    ) -> MessageModel:
        row = await self._db.scalar(
            select(MessageModel)
            .where(
                MessageModel.message_id == proposal_id,
                MessageModel.agent_session_id == session_id,
                MessageModel.user_id == user_id,
                MessageModel.role == "assistant",
            )
            .execution_options(**FRESH_ROWS)
        )
        if row is None:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Itinerary proposal not found",
            )
        return row

    async def _lock_proposal_message(
        self, session_id: UUID, proposal_id: UUID, user_id: str
    ) -> MessageModel:
        row = await self._db.scalar(
            select(MessageModel)
            .where(
                MessageModel.message_id == proposal_id,
                MessageModel.agent_session_id == session_id,
                MessageModel.user_id == user_id,
                MessageModel.role == "assistant",
            )
            .with_for_update()
            .execution_options(**FRESH_ROWS)
        )
        if row is None:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Itinerary proposal not found",
            )
        return row

    async def _lock_session_proposal_messages(
        self, session_id: UUID, user_id: str
    ) -> list[MessageModel]:
        rows = await self._db.scalars(
            select(MessageModel)
            .where(
                MessageModel.agent_session_id == session_id,
                MessageModel.user_id == user_id,
                MessageModel.role == "assistant",
                MessageModel.metadata_json.has_key(ITINERARY_PROPOSAL_STORAGE_KEY),
            )
            .order_by(MessageModel.message_id.asc())
            .with_for_update()
            .execution_options(**FRESH_ROWS)
        )
        return list(rows.all())

    async def _lock_owned_trip(self, user_id: str, trip_id: UUID) -> TripStateModel | None:
        return await self._db.scalar(
            select(TripStateModel)
            .where(*_owned_active_trip(user_id, trip_id))
            .with_for_update()
            .execution_options(**FRESH_ROWS)
        )

    async def _get_optional_owned_trip(self, user_id: str, trip_id: UUID) -> TripStateModel | None:
        return await self._db.scalar(
            select(TripStateModel)
            .where(*_owned_active_trip(user_id, trip_id))
            .execution_options(**FRESH_ROWS)
        )

    async def _lock_memory_dependencies(self, user_id: str, memory_ids: tuple[UUID, ...]) -> None:
        await self._db.execute(
            select(MemoryItemModel.memory_id)
            .where(
                MemoryItemModel.user_id == user_id,
                MemoryItemModel.memory_id.in_(memory_ids),
            )
            .order_by(MemoryItemModel.memory_id.asc())
            .with_for_update(read=True)
        )
