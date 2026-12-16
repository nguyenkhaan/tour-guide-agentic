"""Operations service for proposals, non-sensitive system configs, and audit access logs."""

import asyncio
import importlib
import json
import logging
import re
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

import yaml
from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.audit_access_logs import AuditAccessLogModel
from src.models.base_model import AuditOutcome, OperatorProposalStatus, UserRole
from src.models.operator_proposals import OperatorProposalModel
from src.models.system_configs import SystemConfigModel
from src.models.trace_events import TraceEventModel
from src.modules.operations.operations_dto import (
    AdminTraceEventResponse,
    AdminTraceListResponse,
    AdminTraceRunGroup,
    AdminTraceStatusType,
    AuditAccessLogListResponse,
    AuditAccessLogResponse,
    AuditOutcomeType,
    CreateOperatorProposalRequest,
    EvalCaseCatalogItem,
    EvalCatalogResponse,
    EvalDashboardResponse,
    EvalJobCaseProgress,
    EvalJobCaseStatusType,
    EvalJobListResponse,
    EvalJobStatusResponse,
    EvalModeType,
    EvalSuiteCatalogItem,
    EvalSuiteSummary,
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
from src.services.destination_registry import DestinationRegistry

_MAX_TRACE_EVENTS_FETCH = 4000
_PRIMARY_TRACE_UCS: tuple[TraceUseCaseType, ...] = (
    "UC-01",
    "UC-02",
    "UC-03",
    "UC-04",
    "UC-06",
    "UC-07",
)
_TRACE_FEATURE_UC: dict[str, TraceUseCaseType] = {
    "trip_profile": "UC-01",
    "itinerary": "UC-02",
    "narration": "UC-03",
    "incident": "UC-04",
    "memory": "UC-07",
}
_REVIEW_NODES = frozenset({"local_expert", "budget_checker", "safety_reviewer"})
# UC-07 memory work runs inside other features' runs, so it is tagged by node/rule/tool.
_UC07_NODES = frozenset({"memory_read", "memory_write", "confirmed_save"})
_UC07_TOOLS = frozenset({"memory_read", "memory_write", "get_user_preferences"})


def _is_uc07_event(row: TraceEventModel) -> bool:
    payload = row.payload if isinstance(row.payload, dict) else {}
    rule = payload.get("rule")
    return (
        row.node in _UC07_NODES
        or (isinstance(rule, str) and rule.startswith("memory_"))
        or payload.get("tool_name") in _UC07_TOOLS
    )


def _classify_trace_event_ucs(row: TraceEventModel) -> list[TraceUseCaseType]:
    feature = row.feature or "unknown"
    primary = _TRACE_FEATURE_UC.get(feature)
    matched: list[TraceUseCaseType] = [primary] if primary is not None else []
    if feature == "itinerary" and (row.event_type == "review_finding" or row.node in _REVIEW_NODES):
        matched.append("UC-06")
    if "UC-07" not in matched and _is_uc07_event(row):
        matched.append("UC-07")
    return matched


def _non_negative_int(value: Any) -> int:
    return (
        int(value) if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0
    )


def _non_negative_float(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
        return float(value)
    return None


def _build_admin_trace_run(run_id: str, rows: list[TraceEventModel]) -> AdminTraceRunGroup:
    ordered = sorted(rows, key=lambda item: (item.created_at, str(item.event_id)))
    events: list[AdminTraceEventResponse] = []
    uc_set: set[TraceUseCaseType] = set()
    model_call_count = 0
    tool_call_count = 0
    error_count = 0
    has_unavailable = False
    total_input_tokens = 0
    total_output_tokens = 0
    total_cached_input_tokens = 0
    cost_sum = 0.0
    has_cost = False
    duration_sum_ms = 0.0

    trip_id = next((row.trip_id for row in ordered if row.trip_id is not None), None)
    user_id = next((row.user_id for row in ordered if row.user_id is not None), None)
    destination_id = next(
        (row.destination_id for row in ordered if row.destination_id is not None), None
    )

    for row in ordered:
        payload = dict(row.payload) if isinstance(row.payload, dict) else {}
        matched_ucs = _classify_trace_event_ucs(row)
        uc_set.update(matched_ucs)
        if row.event_type == "model_call":
            model_call_count += 1
        elif row.event_type == "tool_call":
            tool_call_count += 1

        event_status = payload.get("status")
        if event_status == "error" or row.event_type == "error":
            error_count += 1
        elif event_status == "unavailable":
            has_unavailable = True

        total_input_tokens += _non_negative_int(payload.get("input_tokens"))
        total_output_tokens += _non_negative_int(payload.get("output_tokens"))
        total_cached_input_tokens += _non_negative_int(payload.get("cached_input_tokens"))

        event_cost = _non_negative_float(payload.get("api_cost_usd"))
        if event_cost is not None:
            cost_sum += event_cost
            has_cost = True

        event_duration = _non_negative_float(payload.get("duration_ms"))
        if event_duration is not None:
            duration_sum_ms += event_duration

        events.append(
            AdminTraceEventResponse(
                event_id=row.event_id,
                run_id=row.run_id,
                trip_id=row.trip_id,
                user_id=row.user_id,
                destination_id=row.destination_id,
                node=row.node,
                event_type=row.event_type,
                payload=payload,
                created_at=row.created_at,
                expires_at=row.expires_at,
                matched_use_cases=matched_ucs,
            )
        )

    use_cases: list[TraceUseCaseType] = [uc for uc in _PRIMARY_TRACE_UCS if uc in uc_set]
    if not use_cases:
        use_cases = ["other"]

    started_at = ordered[0].created_at
    ended_at = ordered[-1].created_at
    wall_ms = max(0.0, (ended_at - started_at).total_seconds() * 1000.0)
    total_duration_ms = round(wall_ms if wall_ms > 0 else duration_sum_ms, 3)

    run_status: AdminTraceStatusType = "success"
    if error_count > 0:
        run_status = "error"
    elif has_unavailable:
        run_status = "unavailable"

    return AdminTraceRunGroup(
        run_id=run_id,
        trip_id=trip_id,
        user_id=user_id,
        destination_id=destination_id,
        use_cases=use_cases,
        started_at=started_at,
        ended_at=ended_at,
        total_duration_ms=total_duration_ms,
        event_count=len(events),
        model_call_count=model_call_count,
        tool_call_count=tool_call_count,
        error_count=error_count,
        total_input_tokens=total_input_tokens,
        total_output_tokens=total_output_tokens,
        total_cached_input_tokens=total_cached_input_tokens,
        total_api_cost_usd=round(cost_sum, 8) if has_cost else None,
        status=run_status,
        events=events,
    )


def _matches_trace_search(run: AdminTraceRunGroup, needle: str) -> bool:
    haystack = [
        run.run_id,
        str(run.trip_id) if run.trip_id else "",
        run.user_id or "",
        run.destination_id or "",
        *(event.node for event in run.events),
        *(str(event.payload.get("tool_name") or "") for event in run.events),
        *(str(event.payload.get("rule") or "") for event in run.events),
    ]
    return any(needle in value.lower() for value in haystack if value)


_CAMEL_BOUNDARY_RE = re.compile(r"([a-z0-9])([A-Z])")
REPO_ROOT = Path(__file__).resolve().parents[5]
EVAL_RESULTS_DIR = REPO_ROOT / "evals" / "results"
EVAL_SUITES_FILE = REPO_ROOT / "evals" / "suites.json"
EVAL_SCRIPTS_DIR = REPO_ROOT / "scripts"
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


def _load_eval_harness() -> tuple[Any, Any, Any, Any, Any]:
    scripts_dir = str(EVAL_SCRIPTS_DIR)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    adapters_mod = importlib.import_module("eval_harness.adapters")
    contract_mod = importlib.import_module("eval_harness.contract")
    metrics_mod = importlib.import_module("eval_harness.metrics")
    registry_mod = importlib.import_module("eval_harness.registry")
    runner_mod = importlib.import_module("eval_harness.runner")
    return adapters_mod, contract_mod, metrics_mod, registry_mod, runner_mod


def _load_latest_report_as_job() -> EvalJobStatusResponse | None:
    paths = list(EVAL_RESULTS_DIR.glob("*.json"))
    if not paths:
        return None
    try:
        latest_path, report = max(
            ((path, json.loads(path.read_text(encoding="utf-8"))) for path in paths),
            key=lambda item: datetime.fromisoformat(item[1]["finished_at"]),
        )
        if report.get("schema_version") != "1.0.0":
            return None
        cases: list[EvalJobCaseProgress] = []
        latencies: list[float] = []
        total_tokens = 0
        total_cost = 0.0
        has_cost = False
        passed_cases = 0
        failed_cases = 0
        error_cases = 0
        for suite in report.get("suites", []):
            suite_id = str(suite["suite_id"])
            uc = str(suite["uc"])
            for case in suite.get("cases", []):
                raw_status = str(case.get("status", "error"))
                case_status: EvalJobCaseStatusType = (
                    cast(EvalJobCaseStatusType, raw_status)
                    if raw_status in {"pass", "fail", "error", "skipped"}
                    else "error"
                )
                if case_status == "pass":
                    passed_cases += 1
                elif case_status == "fail":
                    failed_cases += 1
                elif case_status == "error":
                    error_cases += 1
                tokens = case.get("tokens")
                if isinstance(tokens, int) and not isinstance(tokens, bool):
                    total_tokens += tokens
                else:
                    tokens = None
                cost = case.get("cost_usd")
                if isinstance(cost, int | float) and not isinstance(cost, bool):
                    total_cost += float(cost)
                    has_cost = True
                    cost_val: float | None = float(cost)
                else:
                    cost_val = None
                latency = case.get("latency_ms")
                latency_val: float | None
                if isinstance(latency, int | float) and not isinstance(latency, bool):
                    parsed_latency = float(latency)
                    latencies.append(parsed_latency)
                    latency_val = parsed_latency
                else:
                    latency_val = None
                cases.append(
                    EvalJobCaseProgress(
                        suite_id=suite_id,
                        uc=uc,
                        case_id=str(case["case_id"]),
                        destination_id=case.get("destination_id"),
                        status=case_status,
                        tokens=tokens,
                        cost_usd=cost_val,
                        latency_ms=latency_val,
                        run_id=case.get("run_id"),
                        failures=[str(item) for item in case.get("failures", [])],
                    )
                )
        raw_mode = report.get("mode")
        mode: EvalModeType = "offline" if raw_mode == "offline" else "live"
        return EvalJobStatusResponse(
            job_id="latest-file",
            status="completed",
            mode=mode,
            suite_id=None,
            started_at=str(report.get("started_at") or report["finished_at"]),
            finished_at=str(report["finished_at"]),
            total_cases=len(cases),
            completed_cases=len(cases),
            passed_cases=passed_cases,
            failed_cases=failed_cases,
            error_cases=error_cases,
            total_tokens=total_tokens,
            total_cost_usd=round(total_cost, 6) if has_cost else None,
            mean_latency_ms=round(sum(latencies) / len(latencies), 3) if latencies else None,
            report_file=latest_path.name,
            cases=cases,
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


logger = logging.getLogger(__name__)

_ACTIVE_EVAL_RUN_STATUSES = frozenset({"queued", "running"})
EVAL_CANCELLED_REASON = "cancelled_by_operator"
EVAL_INTERRUPTED_REASON = "interrupted_by_restart"


class _EvalCancelled(Exception):
    """Raised inside the worker thread to stop a run an operator cancelled."""


def _terminate_open_cases(job: dict[str, Any], reason: str) -> None:
    """Close unfinished cases with the same mapping the database cancel applies."""
    finished_at = datetime.now(UTC).isoformat()
    for entry in job["cases"]:
        if entry["status"] == "pending":
            entry["status"] = "skipped"
            entry["finished_at"] = finished_at
        elif entry["status"] == "running":
            entry["status"] = "error"
            entry["failures"] = [reason]
            entry["finished_at"] = finished_at


class EvalJobManager:
    """In-memory background runner for admin-triggered eval suites and single cases."""

    MAX_HISTORY = 20

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._order: list[str] = []
        self._cancel_events: dict[str, threading.Event] = {}

    def reset(self) -> None:
        with self._lock:
            for event in self._cancel_events.values():
                event.set()
            self._jobs.clear()
            self._order.clear()
            self._cancel_events.clear()

    def list_catalog(self) -> EvalCatalogResponse:
        try:
            document = json.loads(EVAL_SUITES_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE, "Eval suite catalog is unavailable"
            ) from error
        suites: list[EvalSuiteCatalogItem] = []
        for raw in document.get("suites", []):
            fixture_path = REPO_ROOT / str(raw["fixture"])
            cases: list[EvalCaseCatalogItem] = []
            if fixture_path.exists():
                try:
                    fixture_doc = json.loads(fixture_path.read_text(encoding="utf-8"))
                    for case in fixture_doc.get("cases", []):
                        case_id = case.get("case_id")
                        if isinstance(case_id, str) and case_id:
                            dest = case.get("destination_id")
                            cases.append(
                                EvalCaseCatalogItem(
                                    case_id=case_id,
                                    destination_id=dest if isinstance(dest, str) else None,
                                )
                            )
                except (OSError, ValueError, TypeError):
                    cases = []
            suites.append(
                EvalSuiteCatalogItem(
                    suite_id=str(raw["suite_id"]),
                    uc=str(raw["uc"]),
                    title=str(raw["title"]),
                    status="ready" if raw.get("status") == "ready" else "planned",
                    modes=[str(m) for m in raw.get("modes", [])],
                    min_cases=int(raw.get("min_cases", 1)),
                    cases=cases,
                )
            )
        return EvalCatalogResponse(suites=suites)

    async def start_run(self, request: StartEvalRunRequest) -> EvalJobStatusResponse:
        if request.case_ids is not None and request.suite_id is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "suite_id is required when case_ids is specified",
            )

        with self._lock:
            if any(job["status"] in {"queued", "running"} for job in self._jobs.values()):
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    "Another eval run is already in progress",
                )

        try:
            adapters_mod, _contract, _metrics, registry_mod, _runner = _load_eval_harness()
            all_specs = registry_mod.load_suites(EVAL_SUITES_FILE)
        except Exception as error:  # noqa: BLE001
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Eval harness is unavailable",
            ) from error

        selected_specs: list[Any]
        if request.suite_id is not None:
            matched = [s for s in all_specs if s.suite_id == request.suite_id]
            if not matched:
                raise HTTPException(
                    status.HTTP_404_NOT_FOUND, f"Unknown eval suite: {request.suite_id}"
                )
            spec = matched[0]
            if spec.status != "ready" or spec.adapter is None:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    f"Suite '{spec.suite_id}' is not ready",
                )
            if request.mode not in spec.modes:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    f"Suite '{spec.suite_id}' does not support mode '{request.mode}'",
                )
            if spec.adapter not in adapters_mod.ADAPTER_FACTORIES:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    f"Adapter '{spec.adapter}' is not registered",
                )
            selected_specs = [spec]
        else:
            selected_specs = [
                s
                for s in all_specs
                if s.status == "ready"
                and s.adapter is not None
                and request.mode in s.modes
                and s.adapter in adapters_mod.ADAPTER_FACTORIES
            ]
            if not selected_specs:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    f"No ready eval suites support mode '{request.mode}'",
                )

        execution_plan: list[tuple[Any, list[dict[str, Any]]]] = []
        case_entries: list[dict[str, Any]] = []
        for spec in selected_specs:
            adapter = adapters_mod.ADAPTER_FACTORIES[spec.adapter](spec, request.mode)
            try:
                loaded_cases = adapter.load_cases()
            except Exception as error:  # noqa: BLE001
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    f"Failed to load cases for suite '{spec.suite_id}'",
                ) from error
            if request.case_ids is not None:
                case_by_id = {c["case_id"]: c for c in loaded_cases}
                unknown = [cid for cid in request.case_ids if cid not in case_by_id]
                if unknown:
                    raise HTTPException(
                        status.HTTP_422_UNPROCESSABLE_CONTENT,
                        f"Unknown case_id(s) for suite '{spec.suite_id}': {', '.join(unknown)}",
                    )
                chosen_cases = [case_by_id[cid] for cid in request.case_ids]
            else:
                chosen_cases = loaded_cases
            execution_plan.append((spec, chosen_cases))
            for case in chosen_cases:
                case_entries.append(
                    {
                        "suite_id": spec.suite_id,
                        "uc": spec.uc,
                        "case_id": case["case_id"],
                        "destination_id": case.get("destination_id"),
                        "status": "pending",
                        "tokens": None,
                        "cost_usd": None,
                        "latency_ms": None,
                        "run_id": None,
                        "failures": [],
                        "started_at": None,
                        "finished_at": None,
                    }
                )

        job_id = str(uuid4())
        started_at = datetime.now(UTC)
        job_state: dict[str, Any] = {
            "job_id": job_id,
            "status": "queued",
            "mode": request.mode,
            "suite_id": request.suite_id,
            "requested_case_ids": list(request.case_ids or []),
            "started_at": started_at.isoformat(),
            "finished_at": None,
            "total_cases": len(case_entries),
            "completed_cases": 0,
            "passed_cases": 0,
            "failed_cases": 0,
            "error_cases": 0,
            "total_tokens": 0,
            "total_cost_usd": None,
            "mean_latency_ms": None,
            "current_suite_id": None,
            "current_case_id": None,
            "report_file": None,
            "error": None,
            "cases": case_entries,
        }

        cancel_event = threading.Event()
        with self._lock:
            self._jobs[job_id] = job_state
            self._cancel_events[job_id] = cancel_event
            self._order.insert(0, job_id)
            while len(self._order) > self.MAX_HISTORY:
                evicted = self._order.pop()
                self._jobs.pop(evicted, None)
                self._cancel_events.pop(evicted, None)
            snapshot = self._snapshot_locked(job_id)

        try:
            await _save_eval_snapshot(snapshot)
        except Exception:
            with self._lock:
                self._jobs.pop(job_id, None)
                self._cancel_events.pop(job_id, None)
                self._order.remove(job_id)
            raise
        loop = asyncio.get_running_loop()
        should_write_report = request.write_report and request.case_ids is None
        worker = threading.Thread(
            target=self._run_worker,
            args=(
                job_id,
                execution_plan,
                request.mode,
                started_at,
                should_write_report,
                loop,
                cancel_event,
            ),
            daemon=True,
            name=f"eval-job-{job_id[:8]}",
        )
        worker.start()
        return snapshot

    def _cancel_in_memory_locked(self, job_id: str, reason: str) -> None:
        job = self._jobs.get(job_id)
        if job is None or job["status"] not in _ACTIVE_EVAL_RUN_STATUSES:
            return
        event = self._cancel_events.get(job_id)
        if event is not None:
            event.set()
        job["status"] = "failed"
        job["error"] = reason
        job["current_suite_id"] = None
        job["current_case_id"] = None
        job["finished_at"] = datetime.now(UTC).isoformat()
        _terminate_open_cases(job, reason)
        self._recompute_aggregates_locked(job)

    async def cancel_run(self, job_id: str) -> EvalJobStatusResponse:
        """Stop one run: signal its worker, then close it in the database.

        The database update also closes runs left active by a dead process,
        so a stuck row can always be ended from the dashboard.
        """
        try:
            parsed_id = UUID(job_id)
        except ValueError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Eval run not found") from error
        with self._lock:
            self._cancel_in_memory_locked(str(parsed_id), EVAL_CANCELLED_REASON)
        await _fail_active_eval_runs(EVAL_CANCELLED_REASON, job_id=parsed_id)
        history = await _read_eval_history(str(parsed_id))
        if not history.items:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Eval run not found")
        return history.items[0]

    async def cancel_all(self) -> EvalJobListResponse:
        """Stop every queued or running eval, including orphaned database rows."""
        with self._lock:
            for job_id in list(self._jobs):
                self._cancel_in_memory_locked(job_id, EVAL_CANCELLED_REASON)
        stopped = {str(job_id) for job_id in await _fail_active_eval_runs(EVAL_CANCELLED_REASON)}
        if not stopped:
            return EvalJobListResponse(items=[])
        history = await _read_eval_history()
        return EvalJobListResponse(items=[item for item in history.items if item.job_id in stopped])

    def list_runs(self) -> EvalJobListResponse:
        with self._lock:
            items = [self._snapshot_locked(jid) for jid in self._order if jid in self._jobs]
            known_reports = {item.report_file for item in items if item.report_file}
        latest_file = _load_latest_report_as_job()
        if latest_file is not None and latest_file.report_file not in known_reports:
            items.append(latest_file)
        return EvalJobListResponse(items=items)

    def get_run(self, job_id: str) -> EvalJobStatusResponse:
        if job_id == "latest-file":
            latest_file = _load_latest_report_as_job()
            if latest_file is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Eval run not found")
            return latest_file
        with self._lock:
            if job_id not in self._jobs:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Eval run not found")
            return self._snapshot_locked(job_id)

    def _snapshot_locked(self, job_id: str) -> EvalJobStatusResponse:
        job = self._jobs[job_id]
        return EvalJobStatusResponse(
            job_id=job["job_id"],
            status=job["status"],
            mode=job["mode"],
            suite_id=job["suite_id"],
            requested_case_ids=list(job["requested_case_ids"]),
            started_at=job["started_at"],
            finished_at=job["finished_at"],
            total_cases=job["total_cases"],
            completed_cases=job["completed_cases"],
            passed_cases=job["passed_cases"],
            failed_cases=job["failed_cases"],
            error_cases=job["error_cases"],
            total_tokens=job["total_tokens"],
            total_cost_usd=job["total_cost_usd"],
            mean_latency_ms=job["mean_latency_ms"],
            current_suite_id=job["current_suite_id"],
            current_case_id=job["current_case_id"],
            report_file=job["report_file"],
            error=job["error"],
            cases=[EvalJobCaseProgress(**entry) for entry in job["cases"]],
        )

    def _recompute_aggregates_locked(self, job: dict[str, Any]) -> None:
        completed = 0
        passed = 0
        failed = 0
        errors = 0
        tokens = 0
        cost_sum = 0.0
        has_cost = False
        latencies: list[float] = []
        for entry in job["cases"]:
            st = entry["status"]
            if st in {"pass", "fail", "error", "skipped"}:
                completed += 1
            if st == "pass":
                passed += 1
            elif st == "fail":
                failed += 1
            elif st == "error":
                errors += 1
            if isinstance(entry["tokens"], int):
                tokens += entry["tokens"]
            if isinstance(entry["cost_usd"], int | float):
                cost_sum += float(entry["cost_usd"])
                has_cost = True
            if isinstance(entry["latency_ms"], int | float):
                latencies.append(float(entry["latency_ms"]))
        job["completed_cases"] = completed
        job["passed_cases"] = passed
        job["failed_cases"] = failed
        job["error_cases"] = errors
        job["total_tokens"] = tokens
        job["total_cost_usd"] = round(cost_sum, 6) if has_cost else None
        job["mean_latency_ms"] = round(sum(latencies) / len(latencies), 3) if latencies else None

    def _run_worker(
        self,
        job_id: str,
        execution_plan: list[tuple[Any, list[dict[str, Any]]]],
        mode: EvalModeType,
        started_at: datetime,
        should_write_report: bool,
        loop: asyncio.AbstractEventLoop,
        cancel_event: threading.Event,
    ) -> None:
        def ensure_not_cancelled() -> None:
            if cancel_event.is_set():
                raise _EvalCancelled

        def persist() -> None:
            with self._lock:
                ensure_not_cancelled()
                snapshot = self._snapshot_locked(job_id)
            asyncio.run_coroutine_threadsafe(_save_eval_snapshot(snapshot), loop).result()

        try:
            _adapters, _contract, _metrics, _registry, runner_mod = _load_eval_harness()
            with self._lock:
                job = self._jobs[job_id]
                job["status"] = "running"
            persist()

            suite_results: list[Any] = []
            case_cursor = 0

            for spec, cases in execution_plan:
                suite_start = case_cursor

                def on_case_start(case: dict[str, Any]) -> None:
                    nonlocal case_cursor
                    with self._lock:
                        ensure_not_cancelled()
                        job = self._jobs[job_id]
                        job["current_suite_id"] = spec.suite_id
                        job["current_case_id"] = case["case_id"]
                        entry = job["cases"][case_cursor]
                        entry["status"] = "running"
                        entry["started_at"] = datetime.now(UTC).isoformat()
                    case_cursor += 1
                    persist()

                def on_case_result(result: Any) -> None:
                    with self._lock:
                        ensure_not_cancelled()
                        job = self._jobs[job_id]
                        entry = job["cases"][case_cursor - 1]
                        entry["status"] = result.status
                        entry["tokens"] = result.tokens
                        entry["cost_usd"] = result.cost_usd
                        entry["latency_ms"] = result.latency_ms
                        entry["run_id"] = result.run_id
                        entry["failures"] = list(result.failures)
                        entry["finished_at"] = datetime.now(UTC).isoformat()
                        self._recompute_aggregates_locked(job)
                    persist()

                # The same runner as the CLI owns initialization, gold access,
                # scoring, exceptions, UC-specific gates and suite aggregation.
                result = runner_mod.run_suite(
                    spec,
                    mode,
                    case_ids=[case["case_id"] for case in cases],
                    on_case_start=on_case_start,
                    on_case_result=on_case_result,
                )
                if not result.cases:
                    # Preflight/not-ready failures occur before progress callbacks.
                    with self._lock:
                        ensure_not_cancelled()
                        job = self._jobs[job_id]
                        for offset in range(len(cases)):
                            entry = job["cases"][suite_start + offset]
                            entry["status"] = "error"
                            entry["failures"] = list(result.threshold_failures) or [
                                result.reason or result.status
                            ]
                            entry["finished_at"] = datetime.now(UTC).isoformat()
                        self._recompute_aggregates_locked(job)
                    case_cursor = suite_start + len(cases)
                    persist()
                if should_write_report:
                    suite_results.append(result)

            report_file: str | None = None
            if should_write_report and suite_results:
                report = runner_mod.build_report(
                    suite_results, mode, started_at, label="admin-dashboard"
                )
                out_path = EVAL_RESULTS_DIR / f"{started_at.strftime('%Y%m%d-%H%M%S')}-{mode}.json"
                runner_mod.write_report(report, out_path)
                report_file = out_path.name

            with self._lock:
                ensure_not_cancelled()
                job = self._jobs[job_id]
                job["status"] = "completed"
                job["current_suite_id"] = None
                job["current_case_id"] = None
                job["report_file"] = report_file
                job["finished_at"] = datetime.now(UTC).isoformat()
            persist()
        except _EvalCancelled:
            # cancel_run already closed the run in memory and in the database.
            return
        except Exception as error:  # noqa: BLE001
            with self._lock:
                failed_job = self._jobs.get(job_id)
                if failed_job is None or cancel_event.is_set():
                    return
                failed_job["status"] = "failed"
                failed_job["current_suite_id"] = None
                failed_job["current_case_id"] = None
                failed_job["error"] = type(error).__name__
                failed_job["finished_at"] = datetime.now(UTC).isoformat()
                _terminate_open_cases(failed_job, type(error).__name__)
                self._recompute_aggregates_locked(failed_job)
            try:
                persist()
            except Exception:
                logger.warning("Could not persist failed eval run %s", job_id, exc_info=True)


async def _save_eval_snapshot(snapshot: EvalJobStatusResponse) -> None:
    from sqlalchemy import text

    from src.db import get_sessionmaker

    values = snapshot.model_dump(exclude={"cases"})
    values["job_id"] = UUID(snapshot.job_id)
    values["requested_case_ids"] = json.dumps(snapshot.requested_case_ids)
    for field in ("started_at", "finished_at"):
        values[field] = datetime.fromisoformat(values[field]) if values[field] else None
    async with get_sessionmaker()() as session:
        # A terminal row is final: a late write from a cancelled or dead worker
        # must never move it back to running. The row lock orders this check
        # against a concurrent cancel.
        existing = (
            (
                await session.execute(
                    text("SELECT status FROM eval_runs WHERE job_id = :job_id FOR UPDATE"),
                    {"job_id": values["job_id"]},
                )
            )
            .mappings()
            .all()
        )
        if existing and existing[0]["status"] not in _ACTIVE_EVAL_RUN_STATUSES:
            await session.rollback()
            return
        await session.execute(
            text("""INSERT INTO eval_runs
            (job_id,status,mode,suite_id,requested_case_ids,started_at,finished_at,report_file,error,current_suite_id,current_case_id)
            VALUES (:job_id,:status,:mode,:suite_id,CAST(:requested_case_ids AS jsonb),:started_at,:finished_at,:report_file,:error,:current_suite_id,:current_case_id)
            ON CONFLICT (job_id) DO UPDATE SET status=EXCLUDED.status, finished_at=EXCLUDED.finished_at,
            report_file=EXCLUDED.report_file, error=EXCLUDED.error, current_suite_id=EXCLUDED.current_suite_id,
            current_case_id=EXCLUDED.current_case_id"""),
            values,
        )
        for ordinal, case in enumerate(snapshot.cases):
            row = case.model_dump()
            row.update(job_id=values["job_id"], ordinal=ordinal, failures=json.dumps(case.failures))
            for field in ("started_at", "finished_at"):
                row[field] = datetime.fromisoformat(row[field]) if row[field] else None
            await session.execute(
                text("""INSERT INTO eval_run_cases
                (job_id,ordinal,suite_id,uc,case_id,destination_id,status,tokens,cost_usd,latency_ms,run_id,failures,started_at,finished_at)
                VALUES (:job_id,:ordinal,:suite_id,:uc,:case_id,:destination_id,:status,:tokens,:cost_usd,:latency_ms,:run_id,CAST(:failures AS jsonb),:started_at,:finished_at)
                ON CONFLICT (job_id,ordinal) DO UPDATE SET status=EXCLUDED.status,tokens=EXCLUDED.tokens,
                cost_usd=EXCLUDED.cost_usd,latency_ms=EXCLUDED.latency_ms,run_id=EXCLUDED.run_id,
                failures=EXCLUDED.failures,started_at=EXCLUDED.started_at,finished_at=EXCLUDED.finished_at"""),
                row,
            )
        await session.commit()


async def _fail_active_eval_runs(reason: str, *, job_id: UUID | None = None) -> list[UUID]:
    """Move queued/running runs to ``failed`` and close their unfinished cases.

    Returns the ids of the runs that were still active. Terminal runs are left
    untouched, so calling this again is harmless.
    """
    from sqlalchemy import text

    from src.db import get_sessionmaker

    params: dict[str, Any] = {"reason": reason}
    job_filter = ""
    if job_id is not None:
        params["job_id"] = job_id
        job_filter = " AND job_id = :job_id"
    async with get_sessionmaker()() as session:
        rows = (
            (
                await session.execute(
                    text(
                        "UPDATE eval_runs SET status = 'failed', finished_at = now(), "
                        "error = :reason, current_suite_id = NULL, current_case_id = NULL "
                        "WHERE status IN ('queued', 'running')" + job_filter + " RETURNING job_id"
                    ),
                    params,
                )
            )
            .mappings()
            .all()
        )
        stopped = [row["job_id"] for row in rows]
        if stopped:
            await session.execute(
                text(
                    "UPDATE eval_run_cases SET "
                    "status = CASE WHEN status = 'pending' THEN 'skipped' ELSE 'error' END, "
                    "failures = CASE WHEN status = 'running' "
                    "THEN CAST(:failures AS jsonb) ELSE failures END, "
                    "finished_at = now() "
                    "WHERE job_id = ANY(:job_ids) AND status IN ('pending', 'running')"
                ),
                {"job_ids": stopped, "failures": json.dumps([reason])},
            )
        await session.commit()
    return stopped


async def recover_interrupted_eval_runs() -> list[UUID]:
    """Close runs left active by a previous process.

    Eval workers are threads of a single backend process (see ``main.py``), so
    at startup no queued or running row has a live worker behind it.
    """
    return await _fail_active_eval_runs(EVAL_INTERRUPTED_REASON)


async def _read_eval_history(job_id: str | None = None) -> EvalJobListResponse:
    from sqlalchemy import text

    from src.db import get_sessionmaker

    async with get_sessionmaker()() as session:
        params: dict[str, Any] = {}
        where = ""
        if job_id is not None:
            try:
                params["job_id"] = UUID(job_id)
            except ValueError:
                return EvalJobListResponse(items=[])
            where = " WHERE job_id = :job_id"
        runs = (
            (
                await session.execute(
                    text(
                        "SELECT * FROM eval_runs" + where + " ORDER BY started_at DESC, job_id DESC"
                    ),
                    params,
                )
            )
            .mappings()
            .all()
        )
        if not runs:
            return EvalJobListResponse(items=[])
        rows = (
            (
                await session.execute(
                    text("SELECT * FROM eval_run_cases" + where + " ORDER BY ordinal"), params
                )
            )
            .mappings()
            .all()
        )
    cases_by_job: dict[UUID, list[EvalJobCaseProgress]] = {}
    for row in rows:
        data = dict(row)
        for field in ("started_at", "finished_at"):
            data[field] = data[field].isoformat() if data[field] else None
        cases_by_job.setdefault(data.pop("job_id"), []).append(
            EvalJobCaseProgress(**{k: v for k, v in data.items() if k != "ordinal"})
        )
    items = []
    for run in runs:
        data = dict(run)
        case_list = cases_by_job.get(data["job_id"], [])
        for field in ("started_at", "finished_at"):
            data[field] = data[field].isoformat() if data[field] else None
        costs = [case.cost_usd for case in case_list if case.cost_usd is not None]
        latencies = [case.latency_ms for case in case_list if case.latency_ms is not None]
        items.append(
            EvalJobStatusResponse(
                **{**data, "job_id": str(data["job_id"])},
                cases=case_list,
                total_cases=len(case_list),
                completed_cases=sum(
                    c.status in ("pass", "fail", "error", "skipped") for c in case_list
                ),
                passed_cases=sum(c.status == "pass" for c in case_list),
                failed_cases=sum(c.status == "fail" for c in case_list),
                error_cases=sum(c.status == "error" for c in case_list),
                total_tokens=sum(c.tokens or 0 for c in case_list),
                total_cost_usd=round(sum(costs), 6) if costs else None,
                mean_latency_ms=round(sum(latencies) / len(latencies), 3) if latencies else None,
            )
        )
    return EvalJobListResponse(items=items)


_EVAL_JOB_MANAGER = EvalJobManager()


class OperationsService:
    @staticmethod
    def eval_catalog() -> EvalCatalogResponse:
        return _EVAL_JOB_MANAGER.list_catalog()

    @staticmethod
    async def start_eval_run(request: StartEvalRunRequest) -> EvalJobStatusResponse:
        return await _EVAL_JOB_MANAGER.start_run(request)

    @staticmethod
    async def cancel_eval_run(job_id: str) -> EvalJobStatusResponse:
        return await _EVAL_JOB_MANAGER.cancel_run(job_id)

    @staticmethod
    async def cancel_all_eval_runs() -> EvalJobListResponse:
        return await _EVAL_JOB_MANAGER.cancel_all()

    @staticmethod
    def list_eval_runs() -> EvalJobListResponse:
        return _EVAL_JOB_MANAGER.list_runs()

    @staticmethod
    def get_eval_run(job_id: str) -> EvalJobStatusResponse:
        return _EVAL_JOB_MANAGER.get_run(job_id)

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

    async def list_admin_traces(
        self,
        *,
        uc: TraceUseCaseType | None = None,
        destination_id: str | None = None,
        search: str | None = None,
        limit: int = 100,
    ) -> AdminTraceListResponse:
        stmt = (
            select(TraceEventModel)
            .where(TraceEventModel.expires_at > func.now())
            .order_by(TraceEventModel.created_at.desc(), TraceEventModel.event_id.desc())
            .limit(_MAX_TRACE_EVENTS_FETCH)
        )
        result = await self.db.execute(stmt)
        rows = list(result.scalars().all())
        # The newest-events window can push older UC-07 runs out; fetch those runs separately.
        uc07_run_ids = (
            select(TraceEventModel.run_id)
            .where(
                TraceEventModel.expires_at > func.now(),
                or_(
                    TraceEventModel.feature == "memory",
                    TraceEventModel.node.in_(_UC07_NODES),
                    TraceEventModel.payload["rule"].astext.like("memory\\_%"),
                    TraceEventModel.payload["tool_name"].astext.in_(_UC07_TOOLS),
                ),
            )
            .distinct()
        )
        uc07_stmt = (
            select(TraceEventModel)
            .where(
                TraceEventModel.expires_at > func.now(),
                TraceEventModel.run_id.in_(uc07_run_ids),
            )
            .order_by(TraceEventModel.created_at.desc(), TraceEventModel.event_id.desc())
            .limit(_MAX_TRACE_EVENTS_FETCH)
        )
        seen = {row.event_id for row in rows}
        for row in (await self.db.execute(uc07_stmt)).scalars().all():
            if row.event_id not in seen:
                seen.add(row.event_id)
                rows.append(row)

        grouped: dict[str, list[TraceEventModel]] = {}
        for row in rows:
            grouped.setdefault(row.run_id, []).append(row)

        all_runs = [_build_admin_trace_run(run_id, items) for run_id, items in grouped.items()]
        all_runs.sort(key=lambda item: (item.ended_at, item.run_id), reverse=True)

        if destination_id:
            all_runs = [run for run in all_runs if run.destination_id == destination_id]
        if search and search.strip():
            needle = search.strip().lower()
            all_runs = [run for run in all_runs if _matches_trace_search(run, needle)]

        uc_counts: dict[str, int] = {
            "all": len(all_runs),
            **{item: 0 for item in _PRIMARY_TRACE_UCS},
            "other": 0,
        }
        for run in all_runs:
            for tag in run.use_cases:
                uc_counts[tag] = uc_counts.get(tag, 0) + 1

        filtered = [run for run in all_runs if uc is None or uc in run.use_cases]
        capped = filtered[:limit]
        return AdminTraceListResponse(
            runs=capped,
            uc_counts=uc_counts,
            total_runs=len(filtered),
            total_events=sum(run.event_count for run in capped),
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
