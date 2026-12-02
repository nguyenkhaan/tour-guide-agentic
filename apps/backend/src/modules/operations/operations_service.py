"""Operations service for proposals, non-sensitive system configs, and audit access logs."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

import yaml
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.audit_access_logs import AuditAccessLogModel
from src.models.base_model import AuditOutcome, OperatorProposalStatus, UserRole
from src.models.operator_proposals import OperatorProposalModel
from src.models.system_configs import SystemConfigModel
from src.modules.operations.operations_dto import (
    AuditAccessLogListResponse,
    AuditAccessLogResponse,
    AuditOutcomeType,
    CreateOperatorProposalRequest,
    EvalDashboardResponse,
    EvalSuiteSummary,
    OperatorProposalListResponse,
    OperatorProposalResponse,
    OperatorProposalStatusType,
    ReviewOperatorProposalRequest,
    SystemConfigListResponse,
    SystemConfigResponse,
    SystemConfigUpsertRequest,
)
from src.services.destination_registry import DestinationRegistry

_CAMEL_BOUNDARY_RE = re.compile(r"([a-z0-9])([A-Z])")
EVAL_RESULTS_DIR = Path(__file__).resolve().parents[5] / "evals" / "results"
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

_FORBIDDEN_SINGLE_TOKENS: frozenset[str] = frozenset(
    {
        "secret",
        "secrets",
        "password",
        "passwords",
        "passwd",
        "pwd",
        "token",
        "tokens",
        "credential",
        "credentials",
        "apikey",
        "secretkey",
        "privatekey",
        "accesskey",
        "supabasekey",
        "jwt",
        "retention",
        "decisions",
        "rls",
        "dsn",
    }
)

_FORBIDDEN_ADJACENT_PAIRS: frozenset[tuple[str, str]] = frozenset(
    {
        ("api", "key"),
        ("secret", "key"),
        ("private", "key"),
        ("access", "key"),
        ("signing", "key"),
        ("encryption", "key"),
        ("auth", "key"),
        ("supabase", "key"),
        ("supabase", "url"),
        ("database", "url"),
        ("connection", "string"),
        ("service", "role"),
        ("service", "account"),
        ("locked", "policy"),
        ("security", "policy"),
        ("product", "policy"),
        ("policy", "override"),
        ("override", "policy"),
        ("auth", "policy"),
        ("approval", "policy"),
        ("safety", "policy"),
        ("bypass", "approval"),
        ("skip", "approval"),
        ("disable", "auth"),
        ("disable", "audit"),
        ("disable", "isolation"),
        ("disable", "guardrail"),
        ("disable", "safety"),
        ("eval", "threshold"),
    }
)

_SENSITIVE_VALUE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"-----BEGIN ([A-Z0-9 ]+ )?PRIVATE KEY-----"),
    re.compile(r"(?i)\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://\S+"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._-]{12,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    re.compile(
        r"\b(?:sk-[A-Za-z0-9_-]{12,}|AIza[0-9A-Za-z_-]{16,}|ghp_[A-Za-z0-9]{16,}|sb_secret_[A-Za-z0-9_-]{8,})\b"
    ),
    re.compile(
        r"(?i)\b(?:api_?key|secret(?:_?key)?|password|passwd|pwd|token|credential|jwt_?secret|supabase_?key)\s*[:=]\s*\S+"
    ),
    re.compile(
        r"(?i)\b(?:jwt_?secret|supabase_?(?:secret_)?key|gemini_?api_?key|openrouteservice_?api_?key|qdrant_?api_?key|agent_?api_?key|database_?url|retention_?days|decisions\.md|locked_?policy|policy_?override|bypass_?approval|disable_?audit|disable_?auth|disable_?isolation)\b"
    ),
)


def _tokenize_identifier(name: str) -> list[str]:
    spaced = _CAMEL_BOUNDARY_RE.sub(r"\1_\2", name)
    return [part for part in _NON_ALNUM_RE.split(spaced.lower()) if part]


def _check_identifier_safety(name: str, context_label: str) -> str | None:
    tokens = _tokenize_identifier(name)
    for token in tokens:
        if token in _FORBIDDEN_SINGLE_TOKENS:
            return f"{context_label} contains forbidden secret or locked policy term: {name!r}"
    for first, second in zip(tokens, tokens[1:], strict=False):
        if (first, second) in _FORBIDDEN_ADJACENT_PAIRS:
            return f"{context_label} contains forbidden secret or locked policy term: {name!r}"
    return None


def _check_value_safety(value: Any, path: str) -> str | None:
    if isinstance(value, str):
        for pattern in _SENSITIVE_VALUE_PATTERNS:
            if pattern.search(value):
                return f"forbidden secret or locked policy content at {path}"
        return None
    if isinstance(value, dict):
        for raw_key, nested_value in value.items():
            key_str = str(raw_key)
            key_error = _check_identifier_safety(key_str, f"field {path}.{key_str}")
            if key_error is not None:
                return key_error
            nested_error = _check_value_safety(nested_value, f"{path}.{key_str}")
            if nested_error is not None:
                return nested_error
        return None
    if isinstance(value, list):
        for idx, item in enumerate(value):
            item_error = _check_value_safety(item, f"{path}[{idx}]")
            if item_error is not None:
                return item_error
        return None
    return None


class OperationsService:
    @staticmethod
    def latest_eval_report() -> EvalDashboardResponse:
        paths = list(EVAL_RESULTS_DIR.glob("*.json"))
        if not paths:
            return EvalDashboardResponse()
        try:
            report = max(
                (json.loads(path.read_text(encoding="utf-8")) for path in paths),
                key=lambda item: datetime.fromisoformat(item["finished_at"]),
            )
            if report["schema_version"] != "1.0.0":
                raise ValueError("Unsupported eval report")
            suites = [
                EvalSuiteSummary(
                    suite_id=suite["suite_id"],
                    uc=suite["uc"],
                    title=suite["title"],
                    status=suite["status"],
                    metrics={
                        name: value
                        for name, value in suite.get("metrics", {}).items()
                        if isinstance(value, int | float) and not isinstance(value, bool)
                    },
                )
                for suite in report["suites"]
            ]
            return EvalDashboardResponse(
                finished_at=report["finished_at"],
                mode=report["mode"],
                cases_total=report["summary"]["cases_total"],
                cases_passed=report["summary"]["cases_passed"],
                suites=suites,
            )
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE, "Eval report is unavailable"
            ) from error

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

    async def create_proposal(
        self,
        body: CreateOperatorProposalRequest,
        submitted_by_user_id: str,
    ) -> OperatorProposalResponse:
        if body.destination_id is not None:
            self._validate_destination(body.destination_id)

        type_error = _check_identifier_safety(body.proposal_type, "proposal_type")
        if type_error is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Proposal rejected due to secret or locked policy rule: {type_error}",
            )

        payload_error = _check_value_safety(body.payload, "payload")
        if payload_error is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Proposal rejected due to secret or locked policy rule: {payload_error}",
            )

        now = datetime.now(UTC)
        row = OperatorProposalModel(
            operator_proposal_id=uuid4(),
            submitted_by_user_id=submitted_by_user_id,
            destination_id=body.destination_id,
            proposal_type=body.proposal_type,
            payload=body.payload,
            rationale=body.rationale,
            status=OperatorProposalStatus.PENDING.value,
            reviewed_by_user_id=None,
            created_at=now,
            reviewed_at=None,
        )
        try:
            self.db.add(row)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return self._to_proposal_response(row)

    async def list_proposals(
        self,
        *,
        user_id: str,
        role: str,
        status_filter: OperatorProposalStatusType | None = None,
        destination_id: str | None = None,
    ) -> OperatorProposalListResponse:
        if destination_id is not None:
            self._validate_destination(destination_id)

        is_privileged = role in {UserRole.OPERATOR.value, UserRole.ADMIN.value}
        stmt = select(OperatorProposalModel)
        if not is_privileged:
            stmt = stmt.where(OperatorProposalModel.submitted_by_user_id == user_id)
        if status_filter is not None:
            stmt = stmt.where(OperatorProposalModel.status == status_filter)
        if destination_id is not None:
            stmt = stmt.where(OperatorProposalModel.destination_id == destination_id)
        stmt = stmt.order_by(
            OperatorProposalModel.created_at.desc(),
            OperatorProposalModel.operator_proposal_id.desc(),
        )

        result = await self.db.execute(stmt)
        rows = result.scalars().all()

        if is_privileged:
            audit_log = AuditAccessLogModel(
                audit_access_log_id=uuid4(),
                actor_user_id=user_id,
                subject_user_id=None,
                action="list_operator_proposals",
                resource_type="operator_proposals",
                resource_id=None,
                outcome=AuditOutcome.ALLOWED.value,
                metadata_json={
                    "destination_id": destination_id,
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

        return OperatorProposalListResponse(items=[self._to_proposal_response(r) for r in rows])

    async def review_proposal(
        self,
        proposal_id: UUID,
        body: ReviewOperatorProposalRequest,
        reviewer_user_id: str,
    ) -> OperatorProposalResponse:
        result = await self.db.execute(
            select(OperatorProposalModel).where(
                OperatorProposalModel.operator_proposal_id == proposal_id
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Operator proposal not found",
            )
        if row.status != OperatorProposalStatus.PENDING.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Operator proposal is no longer pending",
            )

        now = datetime.now(UTC)
        row.status = body.action
        row.reviewed_by_user_id = reviewer_user_id
        row.reviewed_at = now

        audit_log = AuditAccessLogModel(
            audit_access_log_id=uuid4(),
            actor_user_id=reviewer_user_id,
            subject_user_id=row.submitted_by_user_id,
            action=f"review_operator_proposal:{body.action}",
            resource_type="operator_proposals",
            resource_id=str(row.operator_proposal_id),
            outcome=AuditOutcome.ALLOWED.value,
            metadata_json={
                "destination_id": row.destination_id,
                "proposal_type": row.proposal_type,
                "decision": body.action,
                "has_review_rationale": body.rationale is not None,
            },
            created_at=now,
        )
        try:
            self.db.add(audit_log)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return self._to_proposal_response(row)

    async def list_configs(self) -> SystemConfigListResponse:
        result = await self.db.execute(
            select(SystemConfigModel).order_by(SystemConfigModel.config_key.asc())
        )
        rows = result.scalars().all()
        return SystemConfigListResponse(items=[self._to_config_response(row) for row in rows])

    async def upsert_config(
        self,
        config_key: str,
        body: SystemConfigUpsertRequest,
        admin_user_id: str,
    ) -> SystemConfigResponse:
        if (
            not config_key.strip()
            or config_key != config_key.strip()
            or any(ch.isspace() for ch in config_key)
            or len(config_key) > 128
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid config_key",
            )

        key_error = _check_identifier_safety(config_key, "config_key")
        if key_error is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"System config rejected due to secret or locked policy rule: {key_error}",
            )

        value_error = _check_value_safety(body.value_json, "value_json")
        if value_error is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"System config rejected due to secret or locked policy rule: {value_error}",
            )

        result = await self.db.execute(
            select(SystemConfigModel).where(SystemConfigModel.config_key == config_key)
        )
        row = result.scalar_one_or_none()
        now = datetime.now(UTC)
        is_new = row is None
        if row is None:
            row = SystemConfigModel(
                config_key=config_key,
                value_json=body.value_json,
                description=body.description,
                updated_by_user_id=admin_user_id,
                updated_at=now,
            )
            self.db.add(row)
        else:
            row.value_json = body.value_json
            row.description = body.description
            row.updated_by_user_id = admin_user_id
            row.updated_at = now

        audit_log = AuditAccessLogModel(
            audit_access_log_id=uuid4(),
            actor_user_id=admin_user_id,
            subject_user_id=None,
            action="upsert_system_config",
            resource_type="system_configs",
            resource_id=config_key,
            outcome=AuditOutcome.ALLOWED.value,
            metadata_json={"config_key": config_key, "created": is_new},
            created_at=now,
        )
        try:
            self.db.add(audit_log)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return self._to_config_response(row)

    async def list_audit_logs(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        actor_user_id: str | None = None,
        subject_user_id: str | None = None,
        resource_type: str | None = None,
        action: str | None = None,
    ) -> AuditAccessLogListResponse:
        filters = []
        if actor_user_id is not None:
            filters.append(AuditAccessLogModel.actor_user_id == actor_user_id)
        if subject_user_id is not None:
            filters.append(AuditAccessLogModel.subject_user_id == subject_user_id)
        if resource_type is not None:
            filters.append(AuditAccessLogModel.resource_type == resource_type)
        if action is not None:
            filters.append(AuditAccessLogModel.action == action)

        count_stmt = select(func.count()).select_from(AuditAccessLogModel).where(*filters)
        total_result = await self.db.execute(count_stmt)
        total = int(total_result.scalar_one())

        items_stmt = (
            select(AuditAccessLogModel)
            .where(*filters)
            .order_by(
                AuditAccessLogModel.created_at.desc(),
                AuditAccessLogModel.audit_access_log_id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
        items_result = await self.db.execute(items_stmt)
        rows = items_result.scalars().all()
        return AuditAccessLogListResponse(
            items=[self._to_audit_log_response(row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    @staticmethod
    def _to_proposal_response(row: OperatorProposalModel) -> OperatorProposalResponse:
        return OperatorProposalResponse(
            operator_proposal_id=row.operator_proposal_id,
            submitted_by_user_id=row.submitted_by_user_id,
            destination_id=row.destination_id,
            proposal_type=row.proposal_type,
            payload=dict(row.payload),
            rationale=row.rationale,
            status=cast(OperatorProposalStatusType, row.status),
            reviewed_by_user_id=row.reviewed_by_user_id,
            created_at=row.created_at,
            reviewed_at=row.reviewed_at,
        )

    @staticmethod
    def _to_config_response(row: SystemConfigModel) -> SystemConfigResponse:
        return SystemConfigResponse(
            config_key=row.config_key,
            value_json=dict(row.value_json),
            description=row.description,
            updated_by_user_id=row.updated_by_user_id,
            updated_at=row.updated_at,
        )

    @staticmethod
    def _to_audit_log_response(row: AuditAccessLogModel) -> AuditAccessLogResponse:
        return AuditAccessLogResponse(
            audit_access_log_id=row.audit_access_log_id,
            actor_user_id=row.actor_user_id,
            subject_user_id=row.subject_user_id,
            action=row.action,
            resource_type=row.resource_type,
            resource_id=row.resource_id,
            outcome=cast(AuditOutcomeType, row.outcome),
            metadata=dict(row.metadata_json),
            created_at=row.created_at,
        )
