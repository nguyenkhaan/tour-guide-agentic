"""Data shapes shared by the registry, adapters and report writer."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

Mode = Literal["offline", "live"]
CaseStatus = Literal["pass", "fail", "error"]
SuiteStatus = Literal["passed", "failed", "not_ready", "skipped"]


@dataclass(frozen=True)
class SuiteSpec:
    suite_id: str
    uc: str
    title: str
    status: Literal["ready", "planned"]
    adapter: str | None
    modes: tuple[str, ...]
    fixture: Path
    gold: Path
    min_cases: int
    thresholds: dict[str, dict[str, float]]


@dataclass
class CaseExecution:
    """What an adapter observed while running one case. Must be produced without reading gold."""

    actual: dict[str, Any]
    latency_ms: float
    run_id: str | None = None
    execution_kind: str | None = None
    trace_event_count: int | None = None
    tokens: int | None = None
    cost_usd: float | None = None
    error: str | None = None


@dataclass
class CaseResult:
    case_id: str
    destination_id: str | None
    status: CaseStatus
    failures: list[str]
    latency_ms: float
    run_id: str | None = None
    execution_kind: str | None = None
    trace_event_count: int | None = None
    tokens: int | None = None
    cost_usd: float | None = None
    error: str | None = None
    # Per-case values an adapter wants summarize() to aggregate (e.g. {"recall_at_5": 1.0}).
    scores: dict[str, Any] = field(default_factory=dict)


@dataclass
class SuiteResult:
    suite_id: str
    uc: str
    title: str
    status: SuiteStatus
    reason: str | None
    min_cases: int
    thresholds: dict[str, dict[str, float]]
    metrics: dict[str, Any] = field(default_factory=dict)
    threshold_failures: list[str] = field(default_factory=list)
    cases: list[CaseResult] = field(default_factory=list)
