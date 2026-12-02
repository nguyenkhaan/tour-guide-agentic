"""Copy this file to start a new suite adapter (example written for UC-03 narration).

Steps:
  1. cp scripts/eval_harness/adapters/_template.py scripts/eval_harness/adapters/uc03_narration.py
  2. Rename the class, implement run_case / score_case / summarize.
  3. Register the class in scripts/eval_harness/adapters/__init__.py (ADAPTER_FACTORIES).
  4. In evals/suites.json set "adapter" to that key and "status" to "ready".

Fixture case shape (evals/fixtures/uc03-narration.json):
  {"version": "1.0.0", "cases": [
    {"case_id": "uc03-da-lat-crazy-house-year-vi-v1", "destination_id": "da-lat",
     "synthetic": true, "version": "1.0.0",
     "input": {"question": "Biệt thự Hằng Nga được xây năm nào?", "language": "vi",
               "mode": "short"}}]}

Gold shape (evals/gold/uc03-narration.json), read only AFTER run_case:
  {"uc03-da-lat-crazy-house-year-vi-v1": {"version": "1.0.0", "synthetic": true,
    "expected": {"relevant_doc_ids": ["crazy-house.vi"], "answerable": true, "language": "vi"}}}
"""

from typing import Any

from eval_harness.adapters.base import SuiteAdapter
from eval_harness.contract import CaseExecution, CaseResult
from eval_harness.metrics import mean, rate, recall_at_k


class TemplateNarrationAdapter(SuiteAdapter):
    def run_case(self, case: dict[str, Any]) -> CaseExecution:
        # Call the real workflow here (e.g. the narration graph or POST /api/narration via TestClient).
        # Use the synthetic case input only. Do NOT open self.spec.gold in this method.
        # In live mode the configured AGENT_* model is used; in offline mode inject a scripted model.
        raise NotImplementedError("Implement run_case for this suite")

    def score_case(
        self, case: dict[str, Any], execution: CaseExecution, gold: dict[str, Any]
    ) -> tuple[list[str], dict[str, Any]]:
        expected = gold["expected"]
        actual = execution.actual
        failures: list[str] = []
        scores: dict[str, Any] = {}

        retrieved = actual.get("retrieved_doc_ids", [])
        scores["recall_at_5"] = recall_at_k(retrieved, expected.get("relevant_doc_ids", []), 5)
        scores["language_match"] = actual.get("language") == expected["language"]
        if not scores["language_match"]:
            failures.append("language_mismatch")
        if expected["answerable"] is False:
            scores["no_answer_correct"] = actual.get("insufficient_evidence") is True
            if not scores["no_answer_correct"]:
                failures.append("answered_without_evidence")
        return failures, scores

    def summarize(self, results: list[CaseResult]) -> dict[str, Any]:
        def count(key: str) -> tuple[int, int]:
            values = [r.scores[key] for r in results if key in r.scores]
            return sum(1 for value in values if value), len(values)

        return {
            "recall_at_5": mean(r.scores.get("recall_at_5") for r in results),
            "language_match_rate": rate(*count("language_match")),
            "no_answer_correct_rate": rate(*count("no_answer_correct")),
        }
