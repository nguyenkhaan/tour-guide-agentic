"""Community HTTP endpoints for place reviews, reports, and moderation."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import AuthenticatedUser, CurrentUser
from src.middlewares.role_middleware import role_middleware
from src.models.base_model import UserRole
from src.modules.community.community_dependency import get_community_service
from src.modules.community.community_dto import (
    CreatePlaceReviewRequest,
    CreateReviewReportRequest,
    ModerateReviewRequest,
    ModerationLogListResponse,
    PlaceReviewListResponse,
    PlaceReviewResponse,
    ReviewReportListResponse,
    ReviewReportResponse,
    ReviewReportStatusType,
    UpdatePlaceReviewRequest,
    UpdateReviewReportStatusRequest,
)
from src.modules.community.community_service import CommunityService

router = APIRouter(prefix="/api")

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorEnvelope},
    403: {"model": ErrorEnvelope},
    404: {"model": ErrorEnvelope},
    409: {"model": ErrorEnvelope},
    422: {"model": ErrorEnvelope},
    503: {"model": ErrorEnvelope},
}

PUBLIC_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    422: {"model": ErrorEnvelope},
    503: {"model": ErrorEnvelope},
}


@router.post(
    "/reviews",
    tags=["reviews"],
    response_model=PlaceReviewResponse,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
)
async def create_place_review(
    body: CreatePlaceReviewRequest,
    current_user: CurrentUser,
    service: Annotated[CommunityService, Depends(get_community_service)],
) -> PlaceReviewResponse:
    return await service.create_review(body, current_user.user_id)


@router.get(
    "/reviews/me",
    tags=["reviews"],
    response_model=PlaceReviewListResponse,
    responses=ERROR_RESPONSES,
)
async def list_my_place_reviews(
    current_user: CurrentUser,
    service: Annotated[CommunityService, Depends(get_community_service)],
    destination_id: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
) -> PlaceReviewListResponse:
    return await service.list_my_reviews(current_user.user_id, destination_id=destination_id)


@router.get(
    "/reviews/public",
    tags=["reviews"],
    response_model=PlaceReviewListResponse,
    responses=PUBLIC_ERROR_RESPONSES,
)
async def list_public_place_reviews(
    destination_id: Annotated[str, Query(min_length=1, max_length=64)],
    poi_id: Annotated[str, Query(min_length=1, max_length=128)],
    service: Annotated[CommunityService, Depends(get_community_service)],
) -> PlaceReviewListResponse:
    return await service.list_public_reviews(destination_id=destination_id, poi_id=poi_id)


@router.patch(
    "/reviews/{place_review_id}",
    tags=["reviews"],
    response_model=PlaceReviewResponse,
    responses=ERROR_RESPONSES,
)
async def update_place_review(
    place_review_id: UUID,
    body: UpdatePlaceReviewRequest,
    current_user: CurrentUser,
    service: Annotated[CommunityService, Depends(get_community_service)],
) -> PlaceReviewResponse:
    return await service.update_review(place_review_id, body, current_user.user_id)


@router.post(
    "/reviews/{place_review_id}/reports",
    tags=["reviews"],
    response_model=ReviewReportResponse,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
)
async def create_review_report(
    place_review_id: UUID,
    body: CreateReviewReportRequest,
    current_user: CurrentUser,
    service: Annotated[CommunityService, Depends(get_community_service)],
) -> ReviewReportResponse:
    return await service.report_review(place_review_id, body, current_user.user_id)


@router.post(
    "/moderation/reviews/{place_review_id}",
    tags=["moderation"],
    response_model=PlaceReviewResponse,
    responses=ERROR_RESPONSES,
)
async def moderate_place_review(
    place_review_id: UUID,
    body: ModerateReviewRequest,
    current_user: Annotated[
        AuthenticatedUser, Depends(role_middleware(UserRole.OPERATOR, UserRole.ADMIN))
    ],
    service: Annotated[CommunityService, Depends(get_community_service)],
) -> PlaceReviewResponse:
    return await service.moderate_review(place_review_id, body, current_user.user_id)


@router.get(
    "/moderation/reviews/{place_review_id}/logs",
    tags=["moderation"],
    response_model=ModerationLogListResponse,
    responses=ERROR_RESPONSES,
)
async def list_review_moderation_logs(
    place_review_id: UUID,
    current_user: Annotated[
        AuthenticatedUser, Depends(role_middleware(UserRole.OPERATOR, UserRole.ADMIN))
    ],
    service: Annotated[CommunityService, Depends(get_community_service)],
) -> ModerationLogListResponse:
    return await service.list_moderation_logs(place_review_id, current_user.user_id)


@router.get(
    "/moderation/reports",
    tags=["moderation"],
    response_model=ReviewReportListResponse,
    responses=ERROR_RESPONSES,
)
async def list_review_reports(
    current_user: Annotated[
        AuthenticatedUser, Depends(role_middleware(UserRole.OPERATOR, UserRole.ADMIN))
    ],
    service: Annotated[CommunityService, Depends(get_community_service)],
    status_filter: Annotated[ReviewReportStatusType | None, Query(alias="status")] = None,
    place_review_id: UUID | None = None,
) -> ReviewReportListResponse:
    return await service.list_reports(
        current_user.user_id,
        status_filter=status_filter,
        place_review_id=place_review_id,
    )


@router.patch(
    "/moderation/reports/{review_report_id}",
    tags=["moderation"],
    response_model=ReviewReportResponse,
    responses=ERROR_RESPONSES,
)
async def update_review_report_status(
    review_report_id: UUID,
    body: UpdateReviewReportStatusRequest,
    current_user: Annotated[
        AuthenticatedUser, Depends(role_middleware(UserRole.OPERATOR, UserRole.ADMIN))
    ],
    service: Annotated[CommunityService, Depends(get_community_service)],
) -> ReviewReportResponse:
    return await service.update_report_status(review_report_id, body, current_user.user_id)
