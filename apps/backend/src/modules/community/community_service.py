"""Community place reviews, reporting, and moderation service."""

from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

import yaml
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.audit_access_logs import AuditAccessLogModel
from src.models.base_model import AuditOutcome, PlaceReviewStatus, ReviewReportStatus
from src.models.place_reviews import PlaceReviewModel
from src.models.review_moderation_logs import ReviewModerationLogModel
from src.models.review_reports import ReviewReportModel
from src.modules.community.community_dto import (
    CreatePlaceReviewRequest,
    CreateReviewReportRequest,
    ModerateReviewRequest,
    ModerationActionType,
    ModerationLogListResponse,
    ModerationLogResponse,
    PlaceReviewListResponse,
    PlaceReviewResponse,
    PlaceReviewStatusType,
    ReviewReportListResponse,
    ReviewReportReasonType,
    ReviewReportResponse,
    ReviewReportStatusType,
    UpdatePlaceReviewRequest,
    UpdateReviewReportStatusRequest,
)
from src.services.destination_registry import DestinationRegistry

_MODERATION_TARGET_STATUS: dict[str, str] = {
    "approve": PlaceReviewStatus.PUBLIC.value,
    "reject": PlaceReviewStatus.REJECTED.value,
    "hide": PlaceReviewStatus.HIDDEN.value,
    "restore": PlaceReviewStatus.PUBLIC.value,
}


class CommunityService:
    def __init__(
        self,
        db: AsyncSession,
        registry: DestinationRegistry | None = None,
    ) -> None:
        self.db = db
        self._registry = registry

    def _get_registry(self) -> DestinationRegistry:
        if self._registry is not None:
            return self._registry
        try:
            self._registry = DestinationRegistry()
        except (OSError, ValueError, yaml.YAMLError):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Destination catalog is unavailable",
            ) from None
        return self._registry

    def _validate_destination(self, destination_id: str) -> None:
        if not destination_id.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="destination_id must not be blank",
            )
        registry = self._get_registry()
        try:
            registry.get(destination_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from None

    def _validate_poi(self, destination_id: str, poi_id: str) -> None:
        registry = self._get_registry()
        try:
            poi_path = registry.data_path(destination_id, "poi_path")
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from None

        try:
            document = yaml.safe_load(poi_path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Destination catalog is unavailable",
            ) from None

        records = document.get("pois") if isinstance(document, dict) else None
        if not isinstance(records, list):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Destination catalog is unavailable",
            )

        valid_poi_ids = {
            record.get("poi_id")
            for record in records
            if isinstance(record, dict) and record.get("destination_id") == destination_id
        }
        if poi_id not in valid_poi_ids:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Unrecognized poi_id for destination",
            )

    async def create_review(
        self,
        body: CreatePlaceReviewRequest,
        user_id: str,
    ) -> PlaceReviewResponse:
        self._validate_poi(body.destination_id, body.poi_id)
        now = datetime.now(UTC)
        row = PlaceReviewModel(
            place_review_id=uuid4(),
            user_id=user_id,
            destination_id=body.destination_id,
            poi_id=body.poi_id,
            rating=body.rating,
            body=body.body,
            status=PlaceReviewStatus.PENDING.value,
            created_at=now,
            updated_at=now,
        )
        try:
            self.db.add(row)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return self._to_review_response(row)

    async def list_my_reviews(
        self,
        user_id: str,
        destination_id: str | None = None,
    ) -> PlaceReviewListResponse:
        if destination_id is not None:
            self._validate_destination(destination_id)
        stmt = select(PlaceReviewModel).where(PlaceReviewModel.user_id == user_id)
        if destination_id is not None:
            stmt = stmt.where(PlaceReviewModel.destination_id == destination_id)
        stmt = stmt.order_by(
            PlaceReviewModel.created_at.desc(),
            PlaceReviewModel.place_review_id.desc(),
        )
        result = await self.db.execute(stmt)
        rows = result.scalars().all()
        return PlaceReviewListResponse(items=[self._to_review_response(row) for row in rows])

    async def list_public_reviews(
        self,
        destination_id: str,
        poi_id: str,
    ) -> PlaceReviewListResponse:
        self._validate_destination(destination_id)
        if not poi_id.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="poi_id must not be blank",
            )
        stmt = (
            select(PlaceReviewModel)
            .where(
                PlaceReviewModel.destination_id == destination_id,
                PlaceReviewModel.poi_id == poi_id,
                PlaceReviewModel.status == PlaceReviewStatus.PUBLIC.value,
            )
            .order_by(
                PlaceReviewModel.created_at.desc(),
                PlaceReviewModel.place_review_id.desc(),
            )
        )
        result = await self.db.execute(stmt)
        rows = result.scalars().all()
        return PlaceReviewListResponse(items=[self._to_review_response(row) for row in rows])

    async def update_review(
        self,
        place_review_id: UUID,
        body: UpdatePlaceReviewRequest,
        user_id: str,
    ) -> PlaceReviewResponse:
        result = await self.db.execute(
            select(PlaceReviewModel).where(PlaceReviewModel.place_review_id == place_review_id)
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Place review not found",
            )
        if row.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not own this review",
            )

        if "body" in body.model_fields_set and body.body is not None:
            row.body = body.body
        if "rating" in body.model_fields_set:
            row.rating = body.rating
        row.updated_at = datetime.now(UTC)

        try:
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return self._to_review_response(row)

    async def report_review(
        self,
        place_review_id: UUID,
        body: CreateReviewReportRequest,
        reporter_user_id: str,
    ) -> ReviewReportResponse:
        review_result = await self.db.execute(
            select(PlaceReviewModel).where(PlaceReviewModel.place_review_id == place_review_id)
        )
        if review_result.scalar_one_or_none() is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Place review not found",
            )

        existing_result = await self.db.execute(
            select(ReviewReportModel).where(
                ReviewReportModel.place_review_id == place_review_id,
                ReviewReportModel.reporter_user_id == reporter_user_id,
            )
        )
        if existing_result.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You have already reported this review",
            )

        now = datetime.now(UTC)
        report = ReviewReportModel(
            review_report_id=uuid4(),
            place_review_id=place_review_id,
            reporter_user_id=reporter_user_id,
            reason=body.reason,
            detail=body.detail,
            status=ReviewReportStatus.OPEN.value,
            created_at=now,
            resolved_at=None,
        )
        try:
            self.db.add(report)
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You have already reported this review",
            ) from None
        except Exception:
            await self.db.rollback()
            raise
        return self._to_report_response(report)

    async def moderate_review(
        self,
        place_review_id: UUID,
        body: ModerateReviewRequest,
        moderator_user_id: str,
    ) -> PlaceReviewResponse:
        result = await self.db.execute(
            select(PlaceReviewModel).where(PlaceReviewModel.place_review_id == place_review_id)
        )
        review = result.scalar_one_or_none()
        if review is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Place review not found",
            )

        previous_status = review.status
        target_status = _MODERATION_TARGET_STATUS[body.action]
        now = datetime.now(UTC)
        review.status = target_status
        review.updated_at = now

        moderation_log = ReviewModerationLogModel(
            review_moderation_log_id=uuid4(),
            place_review_id=review.place_review_id,
            moderator_user_id=moderator_user_id,
            action=body.action,
            reason=body.reason,
            created_at=now,
        )
        audit_log = AuditAccessLogModel(
            audit_access_log_id=uuid4(),
            actor_user_id=moderator_user_id,
            subject_user_id=review.user_id,
            action=f"moderate_review:{body.action}",
            resource_type="place_reviews",
            resource_id=str(review.place_review_id),
            outcome=AuditOutcome.ALLOWED.value,
            metadata_json={
                "destination_id": review.destination_id,
                "previous_status": previous_status,
                "new_status": target_status,
                "has_reason": body.reason is not None,
            },
            created_at=now,
        )
        try:
            self.db.add(moderation_log)
            self.db.add(audit_log)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return self._to_review_response(review)

    async def list_moderation_logs(
        self,
        place_review_id: UUID,
        actor_user_id: str,
    ) -> ModerationLogListResponse:
        review_result = await self.db.execute(
            select(PlaceReviewModel).where(PlaceReviewModel.place_review_id == place_review_id)
        )
        review = review_result.scalar_one_or_none()
        if review is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Place review not found",
            )

        logs_result = await self.db.execute(
            select(ReviewModerationLogModel)
            .where(ReviewModerationLogModel.place_review_id == place_review_id)
            .order_by(
                ReviewModerationLogModel.created_at.asc(),
                ReviewModerationLogModel.review_moderation_log_id.asc(),
            )
        )
        rows = logs_result.scalars().all()

        audit_log = AuditAccessLogModel(
            audit_access_log_id=uuid4(),
            actor_user_id=actor_user_id,
            subject_user_id=review.user_id,
            action="list_review_moderation_logs",
            resource_type="review_moderation_logs",
            resource_id=str(place_review_id),
            outcome=AuditOutcome.ALLOWED.value,
            metadata_json={
                "destination_id": review.destination_id,
                "result_count": len(rows),
            },
            created_at=datetime.now(UTC),
        )
        try:
            self.db.add(audit_log)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return ModerationLogListResponse(items=[self._to_moderation_log_response(r) for r in rows])

    async def list_reports(
        self,
        actor_user_id: str,
        *,
        status_filter: ReviewReportStatusType | None = None,
        place_review_id: UUID | None = None,
    ) -> ReviewReportListResponse:
        stmt = select(ReviewReportModel)
        if status_filter is not None:
            stmt = stmt.where(ReviewReportModel.status == status_filter)
        if place_review_id is not None:
            stmt = stmt.where(ReviewReportModel.place_review_id == place_review_id)
        stmt = stmt.order_by(
            ReviewReportModel.created_at.asc(),
            ReviewReportModel.review_report_id.asc(),
        )
        result = await self.db.execute(stmt)
        rows = result.scalars().all()

        audit_log = AuditAccessLogModel(
            audit_access_log_id=uuid4(),
            actor_user_id=actor_user_id,
            subject_user_id=None,
            action="list_review_reports",
            resource_type="review_reports",
            resource_id=str(place_review_id) if place_review_id is not None else None,
            outcome=AuditOutcome.ALLOWED.value,
            metadata_json={
                "status_filter": status_filter,
                "result_count": len(rows),
            },
            created_at=datetime.now(UTC),
        )
        try:
            self.db.add(audit_log)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return ReviewReportListResponse(items=[self._to_report_response(row) for row in rows])

    async def update_report_status(
        self,
        review_report_id: UUID,
        body: UpdateReviewReportStatusRequest,
        actor_user_id: str,
    ) -> ReviewReportResponse:
        result = await self.db.execute(
            select(ReviewReportModel).where(ReviewReportModel.review_report_id == review_report_id)
        )
        report = result.scalar_one_or_none()
        if report is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Review report not found",
            )

        previous_status = report.status
        now = datetime.now(UTC)
        report.status = body.status
        report.resolved_at = (
            now
            if body.status in {ReviewReportStatus.RESOLVED.value, ReviewReportStatus.REJECTED.value}
            else None
        )

        audit_log = AuditAccessLogModel(
            audit_access_log_id=uuid4(),
            actor_user_id=actor_user_id,
            subject_user_id=report.reporter_user_id,
            action="update_review_report_status",
            resource_type="review_reports",
            resource_id=str(report.review_report_id),
            outcome=AuditOutcome.ALLOWED.value,
            metadata_json={
                "place_review_id": str(report.place_review_id),
                "previous_status": previous_status,
                "new_status": body.status,
            },
            created_at=now,
        )
        try:
            self.db.add(audit_log)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return self._to_report_response(report)

    @staticmethod
    def _to_review_response(row: PlaceReviewModel) -> PlaceReviewResponse:
        return PlaceReviewResponse(
            place_review_id=row.place_review_id,
            user_id=row.user_id,
            destination_id=row.destination_id,
            poi_id=row.poi_id,
            rating=row.rating,
            body=row.body,
            status=cast(PlaceReviewStatusType, row.status),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    @staticmethod
    def _to_report_response(row: ReviewReportModel) -> ReviewReportResponse:
        return ReviewReportResponse(
            review_report_id=row.review_report_id,
            place_review_id=row.place_review_id,
            reporter_user_id=row.reporter_user_id,
            reason=cast(ReviewReportReasonType, row.reason),
            detail=row.detail,
            status=cast(ReviewReportStatusType, row.status),
            created_at=row.created_at,
            resolved_at=row.resolved_at,
        )

    @staticmethod
    def _to_moderation_log_response(row: ReviewModerationLogModel) -> ModerationLogResponse:
        return ModerationLogResponse(
            review_moderation_log_id=row.review_moderation_log_id,
            place_review_id=row.place_review_id,
            moderator_user_id=row.moderator_user_id,
            action=cast(ModerationActionType, row.action),
            reason=row.reason,
            created_at=row.created_at,
        )
