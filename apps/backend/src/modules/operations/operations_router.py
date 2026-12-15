"""Operations HTTP endpoints for operator proposals, system configs, and audit access logs."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from src.error_models import ErrorEnvelope
from src.middlewares.auth_middleware import AuthenticatedUser, CurrentUser
from src.middlewares.role_middleware import role_middleware
from src.models.base_model import UserRole
from src.modules.operations.operations_dependency import get_operations_service
from src.modules.operations.operations_dto import (
    AdminTraceListResponse,
    AuditAccessLogListResponse,
    CreateOperatorProposalRequest,
    EvalCatalogResponse,
    EvalDashboardResponse,
    EvalJobListResponse,
    EvalJobStatusResponse,
    OperatorProposalListResponse,
    OperatorProposalResponse,
    OperatorProposalStatusType,
    ReviewOperatorProposalRequest,
    StartEvalRunRequest,
    SystemConfigListResponse,
    SystemConfigResponse,
    SystemConfigUpsertRequest,
    TraceUseCaseType,
)
from src.modules.operations.operations_service import OperationsService, _read_eval_history

router = APIRouter(prefix="/api")

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorEnvelope},
    403: {"model": ErrorEnvelope},
    404: {"model": ErrorEnvelope},
    409: {"model": ErrorEnvelope},
    422: {"model": ErrorEnvelope},
    503: {"model": ErrorEnvelope},
}


@router.get(
    "/admin/evals/latest",
    tags=["admin"],
    response_model=EvalDashboardResponse,
    responses=ERROR_RESPONSES,
)
async def latest_eval_report() -> EvalDashboardResponse:
    return OperationsService.latest_eval_report()


@router.get(
    "/admin/evals/catalog",
    tags=["admin"],
    response_model=EvalCatalogResponse,
    responses=ERROR_RESPONSES,
)
async def eval_catalog() -> EvalCatalogResponse:
    return OperationsService.eval_catalog()


@router.post(
    "/admin/evals/runs",
    tags=["admin"],
    response_model=EvalJobStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses=ERROR_RESPONSES,
)
async def start_eval_run(
    body: StartEvalRunRequest,
) -> EvalJobStatusResponse:
    return await OperationsService.start_eval_run(body)


@router.post(
    "/admin/evals/runs/cancel-all",
    tags=["admin"],
    response_model=EvalJobListResponse,
    responses=ERROR_RESPONSES,
)
async def cancel_all_eval_runs() -> EvalJobListResponse:
    """Stop every queued or running eval and return the runs that were stopped."""
    return await OperationsService.cancel_all_eval_runs()


@router.post(
    "/admin/evals/runs/{job_id}/cancel",
    tags=["admin"],
    response_model=EvalJobStatusResponse,
    responses=ERROR_RESPONSES,
)
async def cancel_eval_run(
    job_id: str,
) -> EvalJobStatusResponse:
    """Stop one eval run; an already finished run is returned unchanged."""
    return await OperationsService.cancel_eval_run(job_id)


@router.get(
    "/admin/evals/runs",
    tags=["admin"],
    response_model=EvalJobListResponse,
    responses=ERROR_RESPONSES,
)
async def list_eval_runs() -> EvalJobListResponse:
    return await _read_eval_history()


@router.get(
    "/admin/evals/runs/{job_id}",
    tags=["admin"],
    response_model=EvalJobStatusResponse,
    responses=ERROR_RESPONSES,
)
async def get_eval_run(
    job_id: str,
) -> EvalJobStatusResponse:
    history = await _read_eval_history(job_id)
    if not history.items:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Eval run not found")
    return history.items[0]


@router.get(
    "/admin/traces",
    tags=["admin"],
    response_model=AdminTraceListResponse,
    responses=ERROR_RESPONSES,
)
async def list_admin_traces(
    service: Annotated[OperationsService, Depends(get_operations_service)],
    uc: Annotated[TraceUseCaseType | None, Query()] = None,
    destination_id: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    search: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
    limit: Annotated[int, Query(ge=1, le=300)] = 100,
) -> AdminTraceListResponse:
    return await service.list_admin_traces(
        uc=uc,
        destination_id=destination_id,
        search=search,
        limit=limit,
    )


@router.post(
    "/operator/proposals",
    tags=["operator"],
    response_model=OperatorProposalResponse,
    status_code=status.HTTP_201_CREATED,
    responses=ERROR_RESPONSES,
)
async def create_operator_proposal(
    body: CreateOperatorProposalRequest,
    current_user: CurrentUser,
    service: Annotated[OperationsService, Depends(get_operations_service)],
) -> OperatorProposalResponse:
    return await service.create_proposal(body, current_user.user_id)


@router.get(
    "/operator/proposals",
    tags=["operator"],
    response_model=OperatorProposalListResponse,
    responses=ERROR_RESPONSES,
)
async def list_operator_proposals(
    current_user: CurrentUser,
    service: Annotated[OperationsService, Depends(get_operations_service)],
    status_filter: Annotated[OperatorProposalStatusType | None, Query(alias="status")] = None,
    destination_id: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
) -> OperatorProposalListResponse:
    return await service.list_proposals(
        user_id=current_user.user_id,
        role=current_user.role,
        status_filter=status_filter,
        destination_id=destination_id,
    )


@router.post(
    "/operator/proposals/{proposal_id}/review",
    tags=["operator"],
    response_model=OperatorProposalResponse,
    responses=ERROR_RESPONSES,
)
async def review_operator_proposal(
    proposal_id: UUID,
    body: ReviewOperatorProposalRequest,
    current_user: Annotated[
        AuthenticatedUser, Depends(role_middleware(UserRole.OPERATOR, UserRole.ADMIN))
    ],
    service: Annotated[OperationsService, Depends(get_operations_service)],
) -> OperatorProposalResponse:
    return await service.review_proposal(proposal_id, body, current_user.user_id)


@router.get(
    "/admin/configs",
    tags=["admin"],
    response_model=SystemConfigListResponse,
    responses=ERROR_RESPONSES,
)
async def list_system_configs(
    _admin_user: Annotated[AuthenticatedUser, Depends(role_middleware(UserRole.ADMIN))],
    service: Annotated[OperationsService, Depends(get_operations_service)],
) -> SystemConfigListResponse:
    return await service.list_configs()


@router.put(
    "/admin/configs/{config_key}",
    tags=["admin"],
    response_model=SystemConfigResponse,
    responses=ERROR_RESPONSES,
)
async def upsert_system_config(
    config_key: str,
    body: SystemConfigUpsertRequest,
    admin_user: Annotated[AuthenticatedUser, Depends(role_middleware(UserRole.ADMIN))],
    service: Annotated[OperationsService, Depends(get_operations_service)],
) -> SystemConfigResponse:
    return await service.upsert_config(config_key, body, admin_user.user_id)


@router.get(
    "/admin/audit-logs",
    tags=["admin"],
    response_model=AuditAccessLogListResponse,
    responses=ERROR_RESPONSES,
)
async def list_audit_access_logs(
    _admin_user: Annotated[AuthenticatedUser, Depends(role_middleware(UserRole.ADMIN))],
    service: Annotated[OperationsService, Depends(get_operations_service)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    actor_user_id: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
    subject_user_id: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
    resource_type: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    action: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
) -> AuditAccessLogListResponse:
    return await service.list_audit_logs(
        limit=limit,
        offset=offset,
        actor_user_id=actor_user_id,
        subject_user_id=subject_user_id,
        resource_type=resource_type,
        action=action,
    )
