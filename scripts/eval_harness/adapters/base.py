"""Base class every suite adapter extends. See adapters/_template.py for a filled-in example."""

from typing import Any

from eval_harness.contract import CaseExecution, CaseResult, Mode, SuiteSpec
from eval_harness.registry import read_json


class SuiteAdapter:
    """One adapter per suite.

    The runner calls, in this order, for every case:
      1. run_case(case)                         -> execute the real workflow; never read gold here
      2. score_case(case, execution, gold)      -> compare with gold, return failures + scores
    Then once per suite:
      3. summarize(results)                     -> UC-specific metrics (recall_at_5, ...)
    """

    def __init__(self, spec: SuiteSpec, mode: Mode) -> None:
        self.spec = spec
        self.mode = mode

    def load_cases(self) -> list[dict[str, Any]]:
        document = read_json(self.spec.fixture)
        cases = document["cases"]
        for case in cases:
            if case.get("synthetic") is not True:
                raise ValueError(f"Case {case.get('case_id')} must be labeled synthetic")
            if not case.get("case_id") or "destination_id" not in case:
                raise ValueError("Every case needs case_id and destination_id")
        return cases

    def load_gold(self, case_id: str) -> dict[str, Any]:
        document = read_json(self.spec.gold)
        record = document.get(case_id)
        if record is None:
            raise ValueError(f"Missing gold for {case_id}")
        if record.get("synthetic") is not True:
            raise ValueError(f"Gold for {case_id} must be labeled synthetic")
        return record

    def preflight(self) -> None:
        """Reject invalid suite configuration before any case execution."""

    def run_case(self, case: dict[str, Any]) -> CaseExecution:
        raise NotImplementedError

    def score_case(
        self, case: dict[str, Any], execution: CaseExecution, gold: dict[str, Any]
    ) -> tuple[list[str], dict[str, Any]]:
        """Return (failures, scores). Empty failures means the case passed."""
        raise NotImplementedError

    def summarize(self, results: list[CaseResult]) -> dict[str, Any]:
        """UC-specific suite metrics. Generic ones (pass_rate, latency, tokens) are added by the runner."""
        return {}
