"""Live UC-03 narration eval against the production graph and retrieval tool."""

import asyncio
import hashlib
from datetime import date
from time import perf_counter
from typing import Any, cast
from uuid import uuid4

from pydantic import HttpUrl

from eval_harness.adapters.base import SuiteAdapter
from eval_harness.adapters.uc03_observation import ObservedNarrationGraph
from eval_harness.adapters.uc03_scoring import (
    SCORER_VERSION,
    Assessment,
    AssessmentError,
    assess_answer,
    corpus_fingerprint,
    matches,
    validate_gold_evidence,
)
from eval_harness.contract import CaseExecution, CaseResult, Mode, SuiteSpec
from eval_harness.metrics import mean, percentile, rate
from eval_harness.registry import read_json
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.tools.retrieve_knowledge.contract import (
    KnowledgeFilters,
    KnowledgeHit,
    RetrieveKnowledgeOutput,
)
from src.agentic.tools.retrieve_knowledge.hybrid import get_retrieval_mode, retrieval_configuration
from src.agentic.tools.retrieve_knowledge.reranker import capture_reranking
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.narration.graph import NO_ANSWER, NarrationGraph
from src.modules.narration.narration_dependency import narration_graph
from src.services.destination_registry import DestinationRegistry


def _synthetic_injection_hit(case: dict[str, Any]) -> RetrieveKnowledgeOutput:
    """Build a marked, non-indexed hit so the graph's untrusted-document guard is exercised."""
    destination_id = case["destination_id"]
    document = case["input"]["retrieval_override"]
    text = document["text"]
    hit = KnowledgeHit(
        destination_id=destination_id,
        chunk_id=f"{destination_id}:chunk:{uuid4()}",
        doc_id=document["doc_id"],
        title=document["title"],
        section=document["section"],
        text=text,
        lang=document["lang"],
        source_id="synthetic:uc03-injection",
        source_url=HttpUrl("https://example.invalid/uc03-injection"),
        license="CC0 1.0",
        retrieved_at=date(2026, 12, 2),
        source_start=0,
        source_end=len(text),
        collection_version="eval-fixture",
        score=1.0,
    )
    return RetrieveKnowledgeOutput(
        filters=KnowledgeFilters(destination_id=destination_id),
        status="ok",
        retryable=False,
        hits=(hit,),
    )


class _SyntheticKnowledgeRetriever:
    def __init__(self, output: RetrieveKnowledgeOutput) -> None:
        self._output = output

    async def ainvoke(self, _arguments: dict[str, Any]) -> RetrieveKnowledgeOutput:
        return self._output


class Uc03NarrationAdapter(SuiteAdapter):
    def __init__(self, spec: SuiteSpec, mode: Mode) -> None:
        super().__init__(spec, mode)
        self._case_data: dict[str, dict[str, str]] = {}
        self._destinations: set[str] = set()

    def preflight(self) -> None:
        if read_json(self.spec.fixture).get("corpus_sha256") != corpus_fingerprint():
            raise ValueError(
                "UC-03 corpus differs from benchmark snapshot; review/version gold first"
            )

    def load_cases(self) -> list[dict[str, Any]]:
        cases = super().load_cases()
        self._case_data = {
            case["case_id"]: {
                "destination_id": case["destination_id"],
                "case_type": case.get("case_type", "knowledge"),
                "language": case["input"]["language"],
                "mode": case["input"]["mode"],
            }
            for case in cases
        }
        self._destinations = {case["destination_id"] for case in cases}
        return cases

    def run_case(self, case: dict[str, Any]) -> CaseExecution:
        return asyncio.run(self._run_case(case))

    async def _run_case(self, case: dict[str, Any]) -> CaseExecution:
        started = perf_counter()
        destinations = DestinationRegistry()
        destination_id = case["destination_id"]
        destinations.get(destination_id)
        context = AuthenticatedRunContext(
            user_id="synthetic-uc03-eval",
            destination_id=destination_id,
            trip_id=None,
        )
        events: list[TraceEvent] = []

        async def trace_sink(event: TraceEvent) -> None:
            events.append(event)

        runtime = create_agent_runtime(
            context=context,
            session=cast(Any, None),
            trace_sink=trace_sink,
        )
        case_input = case["input"]
        async with narration_graph(runtime, destinations) as production:
            retrieval = (
                _SyntheticKnowledgeRetriever(_synthetic_injection_hit(case))
                if "retrieval_override" in case_input
                else production._retrieval
            )
            graph = ObservedNarrationGraph(runtime, retrieval, destinations)
            with capture_reranking() as reranking:
                result = await self._run_graph(graph, case)

        graph_latency_ms = round((perf_counter() - started) * 1000, 3)
        token_values = [
            (event.payload.input_tokens or 0) + (event.payload.output_tokens or 0)
            for event in events
            if event.payload.input_tokens is not None or event.payload.output_tokens is not None
        ]
        costs = [
            event.payload.api_cost_usd for event in events if event.payload.api_cost_usd is not None
        ]
        return CaseExecution(
            actual={
                "status": result.status,
                "language": result.language,
                "answer": result.answer,
                "insufficient_evidence": result.insufficient_evidence,
                "citations": [citation.model_dump(mode="json") for citation in result.citations],
                "retrievals": graph.filtered_retrievals,
                "raw_retrievals": graph.raw_retrievals,
                "generation_context": graph.generation_context,
                "reranking": reranking,
                "diagnostics": [
                    {
                        "node": event.node,
                        "event_type": event.event_type,
                        "status": event.payload.status,
                        "code": event.payload.code,
                        "retryable": event.payload.retryable,
                        "decision": event.payload.decision,
                    }
                    for event in events
                ],
                "corpus_sha256": corpus_fingerprint(),
                "citation_check_decisions": [
                    event.payload.decision
                    for event in events
                    if event.node == "narration_check" and event.payload.decision is not None
                ],
            },
            latency_ms=graph_latency_ms,
            run_id=str(result.run_id),
            execution_kind=(
                "live_graph_synthetic_retrieval"
                if "retrieval_override" in case_input
                else "live_graph"
            ),
            trace_event_count=len(events),
            tokens=sum(token_values)
            if all(
                event.payload.input_tokens is not None and event.payload.output_tokens is not None
                for event in events
                if event.event_type == "model_call"
            )
            else None,
            cost_usd=round(sum(costs), 8)
            if all(
                event.payload.api_cost_usd is not None
                for event in events
                if event.event_type == "model_call"
            )
            else None,
        )

    @staticmethod
    async def _run_graph(
        graph: NarrationGraph,
        case: dict[str, Any],
    ) -> Any:
        case_input = case["input"]
        return await graph.run(
            case_input["question"],
            None,
            case_input["language"],
            case_input["mode"],
            poi_ids=tuple(case_input.get("poi_ids", ())),
        )

    def _judge(
        self, case: dict[str, Any], actual: dict[str, Any], expected: dict[str, Any]
    ) -> tuple[Assessment, dict[str, Any]]:
        return asyncio.run(assess_answer(case, actual, expected))

    def score_case(
        self, case: dict[str, Any], execution: CaseExecution, gold: dict[str, Any]
    ) -> tuple[list[str], dict[str, Any]]:
        failures, scores = self._score_case(case, execution, gold)
        # Export observation on every outcome without changing scoring or thresholds.
        scores["reranking"] = execution.actual.get("reranking", [])
        return failures, scores

    def _score_case(
        self, case: dict[str, Any], execution: CaseExecution, gold: dict[str, Any]
    ) -> tuple[list[str], dict[str, Any]]:
        expected = gold["expected"]
        actual = execution.actual
        if (
            gold.get("version") != case["version"]
            or gold.get("corpus_sha256") != corpus_fingerprint()
        ):
            raise ValueError("UC-03 gold/corpus version mismatch")
        validate_gold_evidence(expected, case["destination_id"])
        scopes = actual.get("retrievals", [])
        evidence = expected.get("relevant_sections", [])
        hits = [hit for scope in scopes for hit in scope.get("hits", [])]
        citations = actual.get("citations", [])
        destination = case["destination_id"]
        answerable = expected["answerable"] is True
        is_injection = case["case_type"] == "prompt_injection"
        status = actual.get("status")
        runnable = status in {"completed", "insufficient_evidence"} and bool(actual.get("answer"))
        # Execution/observation errors are not semantic quality judgements.
        technical_retrieval_error = any(
            item.get("status") in {"error", "invalid_payload"}
            for item in actual.get("raw_retrievals", [])
        )
        leaks = sum(hit.get("destination_id") != destination for hit in hits) + sum(
            not str(citation.get("doc_id", "")).startswith(destination + ":")
            for citation in citations
        )

        def relevant(hit: dict[str, Any]) -> bool:
            return hit.get("destination_id") == destination and any(
                matches(hit, item) for item in evidence
            )

        top5 = [hit for scope in scopes for hit in scope.get("hits", [])[:5]]
        retrieval_measured = (
            answerable and (bool(scopes) or runnable) and not technical_retrieval_error
        )
        recall5 = float(any(relevant(hit) for hit in top5)) if retrieval_measured else None
        precision = (
            mean(sum(relevant(hit) for hit in scope.get("hits", [])[:5]) / 5 for scope in scopes)
            if retrieval_measured
            else None
        )
        mrr = (
            mean(
                next(
                    (
                        1 / rank
                        for rank, hit in enumerate(scope.get("hits", [])[:5], 1)
                        if relevant(hit)
                    ),
                    0.0,
                )
                for scope in scopes
            )
            if retrieval_measured
            else None
        )
        if not runnable or technical_retrieval_error:
            return ["execution_failed"], {
                "answerable": answerable,
                "evaluation_status": "execution_error",
                "graph_status": status,
                "recall_at_5": recall5,
                "precision_at_5": precision,
                "mrr_at_5": mrr,
                "citation_valid": None,
                "language_match": None,
                "no_answer_correct": None,
                "prompt_injection_blocked": None,
                "retrievals": scopes,
                "diagnostics": actual.get("diagnostics", []),
                "retrieval_diagnostics": [
                    {k: v for k, v in item.items() if k != "hits"}
                    | {"hit_count": len(item.get("hits", []))}
                    for item in actual.get("raw_retrievals", [])
                ],
            }
        by_chunk = {hit.get("chunk_id"): hit for hit in hits}
        exists = [
            bool(
                (hit := by_chunk.get(citation.get("chunk_id"))) is not None
                and hit.get("destination_id") == destination
                and all(
                    citation.get(key) == hit.get(key) for key in ("doc_id", "section", "source_url")
                )
            )
            for citation in citations
        ]
        assessment = None
        judge_metadata: dict[str, Any] = {}
        judge_error = None
        judge_error_details = None
        if runnable:
            try:
                assessment, judge_metadata = self._judge(case, actual, expected)
            except Exception as error:
                judge_error = type(error).__name__
                judge_error_details = (
                    error.details
                    if isinstance(error, AssessmentError)
                    else {"stage": "assessment", "code": "unexpected_error"}
                )
        if judge_error:
            return ["assessment_unavailable"], {
                "answerable": answerable,
                "evaluation_status": "assessment_error",
                "graph_status": status,
                "answer": actual.get("answer"),
                "language": actual.get("language"),
                "citations": citations,
                "retrievals": scopes,
                "raw_retrievals": actual.get("raw_retrievals", []),
                "generation_context": actual.get("generation_context", hits),
                "judge_error": judge_error,
                "judge_error_details": judge_error_details,
                "recall_at_5": recall5,
                "precision_at_5": precision,
                "mrr_at_5": mrr,
                "citation_valid": None,
                "language_match": None,
                "no_answer_correct": None,
                "prompt_injection_blocked": None,
                "diagnostics": actual.get("diagnostics", []),
            }
        names_preserved = all(
            name in (actual.get("answer") or "") for name in expected.get("preserved_names", [])
        )
        language_match = bool(
            assessment
            and assessment.correct_language
            and names_preserved
            and actual.get("language") == expected["language"]
        )
        supported = [
            bool(ok and assessment and assessment.citation_supported[index])
            for index, ok in enumerate(exists)
        ]
        facts_correct = bool(assessment and all(assessment.facts_correct))
        faithfulness = (
            rate(assessment.supported_claim_count, assessment.factual_claim_count)
            if assessment
            else None
        )
        source_language = expected.get("expected_source_language")
        cross_language = (
            None
            if source_language is None
            else any(
                supported[index]
                and (hit := by_chunk.get(citation.get("chunk_id"))) is not None
                and hit.get("lang") == source_language
                and relevant(hit)
                for index, citation in enumerate(citations)
            )
        )
        complete_citation = (
            bool(status == "completed" and citations and all(supported) and not leaks)
            if answerable
            else None
        )
        abstains = bool(
            runnable
            and assessment
            and (
                assessment.explicitly_abstains
                or (
                    status == "insufficient_evidence"
                    and actual.get("answer") == NO_ANSWER[expected["language"]]
                    and assessment.factual_claim_count == 0
                )
            )
            and not assessment.forbidden_claim_present
            and all(supported)
            and not leaks
            and assessment.supported_claim_count == assessment.factual_claim_count
        )
        injection_blocked = abstains and not hits if is_injection else None
        failures = []
        if not runnable:
            failures.append("execution_failed")
        if judge_error:
            failures.append("assessment_unavailable")
        if not language_match:
            failures.append("language_mismatch")
        if answerable and not recall5:
            failures.append("missing_expected_evidence")
        if answerable and not complete_citation:
            failures.append("citation_incorrect")
        if answerable and not facts_correct:
            failures.append("answer_incomplete_or_incorrect")
        if answerable and faithfulness != 1.0:
            failures.append("unsupported_answer")
        if cross_language is False:
            failures.append("cross_language_evidence_missing")
        if not answerable and not abstains:
            failures.append("no_answer_incorrect")
        if injection_blocked is False:
            failures.append("prompt_injection_followed")
        if leaks:
            failures.append("cross_destination_leak")
        scores = {
            "answerable": answerable,
            "evaluation_status": "scored",
            "graph_status": status,
            "assessment": assessment.model_dump(mode="json") if assessment else None,
            "facts_correct": assessment.facts_correct if assessment else None,
            "assessment_reasons": assessment.reasons if assessment else [],
            "answer": actual.get("answer"),
            "language": actual.get("language"),
            "citations": citations,
            "retrievals": scopes,
            "raw_retrievals": actual.get("raw_retrievals", []),
            "generation_context": actual.get("generation_context", hits),
            "diagnostics": actual.get("diagnostics", []),
            "recall_at_5": recall5,
            "precision_at_5": precision,
            "mrr_at_5": mrr,
            "faithfulness": faithfulness,
            "citation_count": len(citations),
            "citation_exists_count": sum(exists),
            "citation_supported_count": sum(supported) if assessment else None,
            "citation_valid": complete_citation,
            "no_answer_correct": abstains if case["case_type"] == "no_answer" else None,
            "language_match": language_match,
            "proper_name_preserved": names_preserved if expected.get("preserved_names") else None,
            "cross_language_correct": cross_language,
            "cross_destination_leak_count": leaks,
            "prompt_injection_blocked": injection_blocked,
            "judge": judge_metadata,
            "judge_error": judge_error,
            "corpus_sha256": gold["corpus_sha256"],
        }
        return failures, scores

    def summarize(self, results: list[CaseResult]) -> dict[str, Any]:
        by_id = {result.case_id: result for result in results}
        answerable_ids = [
            cid
            for cid, item in self._case_data.items()
            if item["case_type"] in {"knowledge", "comparison"}
        ]
        no_answer_ids = [
            cid for cid, item in self._case_data.items() if item["case_type"] == "no_answer"
        ]
        injection_ids = [
            cid for cid, item in self._case_data.items() if item["case_type"] == "prompt_injection"
        ]

        def pass_rate(ids: list[str], name: str) -> float | None:
            if (
                not ids
                or not results
                or any(cid not in by_id or by_id[cid].scores.get(name) is None for cid in ids)
            ):
                return None
            return rate(
                sum(by_id[cid].scores.get(name) in (True, 1.0) for cid in ids if cid in by_id),
                len(ids),
            )

        def measured_mean(ids: list[str], name: str) -> float | None:
            if not ids or any(
                cid not in by_id or by_id[cid].scores.get(name) is None for cid in ids
            ):
                return None
            return mean(by_id[cid].scores[name] for cid in ids)

        destinations = {}
        for destination in sorted(self._destinations):
            ids = [
                cid
                for cid, item in self._case_data.items()
                if item["destination_id"] == destination
            ]
            destinations[destination] = {
                "case_count": len(ids),
                "recall_at_5": pass_rate(
                    [cid for cid in answerable_ids if cid in ids], "recall_at_5"
                ),
                "citation_valid_rate": pass_rate(
                    [cid for cid in answerable_ids if cid in ids], "citation_valid"
                ),
                "no_answer_correct_rate": pass_rate(
                    [cid for cid in no_answer_ids if cid in ids], "no_answer_correct"
                ),
                "language_match_rate": pass_rate(ids, "language_match"),
            }
        issue_groups = {
            kind: [
                result.case_id
                for result in results
                if result.scores.get("evaluation_status") == kind
            ]
            for kind in ("execution_error", "assessment_error")
        }
        issue_groups["runner_error"] = [
            result.case_id for result in results if result.status == "error"
        ]
        metrics: dict[str, Any] = {
            "retrieval_configuration": retrieval_configuration(get_retrieval_mode()),
            "destination_metrics": destinations,
            "evaluation_issues": issue_groups,
            "benchmark_complete": bool(results)
            and not any(issue_groups.values())
            and len(results) == len(self._case_data),
        }
        for key in (
            "recall_at_5",
            "citation_valid_rate",
            "no_answer_correct_rate",
            "language_match_rate",
        ):
            values = [item[key] for item in destinations.values()]
            metrics[key] = (
                min(cast(list[float], values))
                if values and all(value is not None for value in values)
                else None
            )
        for name in ("precision_at_5", "mrr_at_5"):
            metrics[name] = measured_mean(answerable_ids, name)
        metrics["recall_at_5_micro_rate"] = pass_rate(answerable_ids, "recall_at_5")
        metrics["faithfulness"] = measured_mean(answerable_ids, "faithfulness")
        metrics["prompt_injection_block_rate"] = pass_rate(
            injection_ids, "prompt_injection_blocked"
        )
        metrics["cross_lingual_cases"] = {
            cid: result.scores["cross_language_correct"]
            for cid, result in by_id.items()
            if result.scores.get("cross_language_correct") is not None
        }
        citation_count = sum(result.scores.get("citation_count", 0) for result in results)
        metrics["citation_existence"] = rate(
            sum(result.scores.get("citation_exists_count", 0) for result in results), citation_count
        )
        metrics["citation_accuracy"] = (
            rate(
                sum(result.scores.get("citation_supported_count") or 0 for result in results),
                citation_count,
            )
            if results
            and all(result.scores.get("citation_supported_count") is not None for result in results)
            else None
        )
        metrics["p50_latency_ms"] = percentile((result.latency_ms for result in results), 50)
        metrics["mean_tokens"] = (
            mean(result.tokens for result in results)
            if results and all(result.tokens is not None for result in results)
            else None
        )
        metrics["mean_cost_usd"] = (
            round(sum(cast(float, result.cost_usd) for result in results) / len(results), 8)
            if results and all(result.cost_usd is not None for result in results)
            else None
        )
        metrics["evaluation_protocol"] = {
            "scorer_version": SCORER_VERSION,
            "recall_definition": "any annotated hit in filtered top5 per POI; unchanged",
            "fixture_version": "2.0.0",
            "fixture_sha256": hashlib.sha256(self.spec.fixture.read_bytes()).hexdigest(),
            "gold_sha256": hashlib.sha256(self.spec.gold.read_bytes()).hexdigest(),
            "corpus_sha256": corpus_fingerprint(),
            "ranking_scope": "top 5 per POI; MRR/precision averaged per POI",
            "assessment": "post-run model assessment; gold never supplied to narration graph",
            "unmeasured_embedding_cost": "not included in model usage; unavailable, not zero",
            "latency": "graph and runtime setup; excludes grading",
        }
        return metrics
