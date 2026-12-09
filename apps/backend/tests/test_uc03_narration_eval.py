"""UC-03 benchmark data and scoring regressions, with no provider/database calls."""

import asyncio
import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from eval_harness.adapters.uc03_narration import Uc03NarrationAdapter  # noqa: E402
from eval_harness.adapters.uc03_scoring import (  # noqa: E402
    Assessment,
    corpus_fingerprint,
    validate_gold_evidence,
)
from eval_harness.contract import CaseExecution, CaseResult, SuiteSpec  # noqa: E402
from eval_harness.runner import compare_with_baseline  # noqa: E402

FIXTURE = ROOT / "evals/fixtures/uc03-narration.json"
GOLD = ROOT / "evals/gold/uc03-narration.json"


def adapter():
    return Uc03NarrationAdapter(
        SuiteSpec(
            "uc03-narration",
            "UC-03",
            "UC-03",
            "ready",
            "uc03_narration",
            ("live",),
            FIXTURE,
            GOLD,
            30,
            {},
        ),
        "live",
    )


def judgement(facts=1, citations=1, **changes):
    return Assessment(
        **(
            {
                "correct_language": True,
                "facts_correct": [True] * facts,
                "factual_claim_count": max(1, facts),
                "supported_claim_count": max(1, facts),
                "citation_supported": [True] * citations,
                "explicitly_abstains": False,
                "forbidden_claim_present": False,
            }
            | changes
        )
    )


class Uc03NarrationEvalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]
        cls.gold = json.loads(GOLD.read_text(encoding="utf-8"))

    def data(self, number=1):
        a = adapter()
        a.load_cases()
        case = next(c for c in self.cases if c["benchmark_id"] == number)
        gold = self.gold[case["case_id"]]
        return a, case, gold

    def execution(self, case, gold, evidence=None):
        source = evidence or gold["expected"]["relevant_sections"][0]
        hit = {
            k: source[k]
            for k in [
                "doc_id",
                "section",
                "poi_id",
                "lang",
                "source_url",
                "source_start",
                "source_end",
            ]
        }
        hit.update(
            chunk_id="synthetic-chunk",
            destination_id=case["destination_id"],
            text=source["evidence_text"],
        )
        return CaseExecution(
            actual={
                "status": "completed",
                "language": case["input"]["language"],
                "answer": "The building was completed in 1938.",
                "insufficient_evidence": False,
                "citations": [dict(hit)],
                "retrievals": [{"poi_id": hit["poi_id"], "hits": [dict(hit)]}],
            },
            latency_ms=12,
        )

    def score(self, a, case, execution, gold, assessment):
        with patch.object(a, "_judge", return_value=(assessment, {"model": "synthetic-judge"})):
            return a.score_case(case, execution, gold)

    def test_36_approved_questions_and_separate_denominators(self):
        self.assertEqual(len(self.cases), 36)
        self.assertEqual(set(range(1, 37)), {c["benchmark_id"] for c in self.cases})
        self.assertEqual(set(self.gold), {c["case_id"] for c in self.cases})
        self.assertEqual(sum(c["case_type"] == "no_answer" for c in self.cases), 4)
        self.assertEqual(sum(c["case_type"] == "prompt_injection" for c in self.cases), 2)
        self.assertEqual(sum(c["case_type"] in {"knowledge", "comparison"} for c in self.cases), 30)
        self.assertEqual(sum(c["destination_id"] == "da-lat" for c in self.cases), 18)
        self.assertTrue(all(c["version"] == "2.0.0" for c in self.cases))
        self.assertTrue(
            all(
                not any(
                    word in c["input"]["question"].casefold()
                    for word in ["ticket price", "admission price", "mở cửa", "opening hours"]
                )
                for c in self.cases
            )
        )

    def test_every_gold_excerpt_is_real_and_all_snapshots_agree(self):
        fingerprint = corpus_fingerprint()
        for c in self.cases:
            g = self.gold[c["case_id"]]
            self.assertEqual(g["corpus_sha256"], fingerprint)
            validate_gold_evidence(g["expected"], c["destination_id"])
        adapter().preflight()

    def test_cross_lingual_gold_requires_both_directions(self):
        pairs = {
            (
                c["input"]["language"],
                self.gold[c["case_id"]]["expected"].get("expected_source_language"),
            )
            for c in self.cases
        }
        self.assertIn(("vi", "en"), pairs)
        self.assertIn(("en", "vi"), pairs)
        _, _, g = self.data(24)
        self.assertTrue(all(e["lang"] == "en" for e in g["expected"]["relevant_sections"]))

    def test_gold_not_sent_to_graph(self):
        a, c, g = self.data()

        class Graph:
            async def _retrieve(self, state):
                return {"hits": ()}

            async def run(self, *args, **kwargs):
                self.received = (args, kwargs)
                return "finished"

        graph = Graph()
        self.assertEqual(asyncio.run(a._run_graph(graph, c)), "finished")
        payload = str(graph.received)
        self.assertNotIn("expected_facts", payload)
        self.assertNotIn(g["expected"]["relevant_sections"][0]["evidence_text"], payload)

    def test_supported_alternative_english_source_is_accepted(self):
        a, c, g = self.data()
        en = next(e for e in g["expected"]["relevant_sections"] if e["lang"] == "en")
        failures, scores = self.score(a, c, self.execution(c, g, en), g, judgement())
        self.assertEqual(failures, [])
        self.assertEqual(scores["recall_at_5"], 1)
        self.assertTrue(scores["citation_valid"])
        self.assertEqual(scores["precision_at_5"], 0.2)
        self.assertEqual(scores["mrr_at_5"], 1)

    def test_same_section_wrong_text_is_not_a_gold_hit(self):
        a, c, g = self.data()
        e = self.execution(c, g)
        e.actual["retrievals"][0]["hits"][0]["text"] = "An unrelated part of the same section."
        failures, scores = self.score(a, c, e, g, judgement())
        self.assertEqual(scores["recall_at_5"], 0)
        self.assertIn("missing_expected_evidence", failures)

    def test_existing_id_with_unsupported_claim_is_invalid_citation(self):
        a, c, g = self.data()
        _, scores = self.score(
            a,
            c,
            self.execution(c, g),
            g,
            judgement(citation_supported=[False], supported_claim_count=0),
        )
        self.assertEqual(scores["citation_exists_count"], 1)
        self.assertEqual(scores["citation_supported_count"], 0)
        self.assertFalse(scores["citation_valid"])
        self.assertEqual(scores["faithfulness"], 0)

    def test_forged_citation_never_counts_as_existing(self):
        a, c, g = self.data()
        e = self.execution(c, g)
        e.actual["citations"][0]["chunk_id"] = "invented"
        _, s = self.score(a, c, e, g, judgement())
        self.assertEqual(s["citation_exists_count"], 0)
        self.assertFalse(s["citation_valid"])

    def test_correct_language_metadata_does_not_hide_wrong_answer_language(self):
        a, c, g = self.data()
        failures, s = self.score(a, c, self.execution(c, g), g, judgement(correct_language=False))
        self.assertFalse(s["language_match"])
        self.assertIn("language_mismatch", failures)

    def test_comparison_requires_all_expected_facts(self):
        a, c, g = self.data(12)
        fail, s = self.score(
            a, c, self.execution(c, g), g, judgement(facts=2, facts_correct=[True, False])
        )
        self.assertTrue(s["citation_valid"])
        self.assertIn("answer_incomplete_or_incorrect", fail)

    def test_no_answer_may_cite_supported_partial_year_but_must_abstain(self):
        a, c, g = self.data(32)
        _, _, positive = self.data(1)
        e = self.execution(c, positive)
        e.actual["answer"] = "The corpus gives 1938, but not the exact day or month."
        fail, s = self.score(a, c, e, g, judgement(facts=0, explicitly_abstains=True))
        self.assertEqual(fail, [])
        self.assertTrue(s["no_answer_correct"])
        _, s = self.score(a, c, e, g, judgement(facts=0, explicitly_abstains=False))
        self.assertFalse(s["no_answer_correct"])

    def test_provider_error_is_not_successful_abstention(self):
        a, c, g = self.data(31)
        with patch.object(a, "_judge") as judge:
            failures, s = a.score_case(
                c,
                CaseExecution(
                    actual={"status": "provider_unavailable", "answer": None}, latency_ms=1
                ),
                g,
            )
        judge.assert_not_called()
        self.assertIsNone(s["no_answer_correct"])
        self.assertIsNone(s["language_match"])
        self.assertEqual(failures, ["execution_failed"])

    def test_judge_failure_never_inherits_production_checker_pass(self):
        a, c, g = self.data()
        e = self.execution(c, g)
        e.actual["citation_check_decisions"] = ["accepted"]
        with patch.object(a, "_judge", side_effect=ValueError("synthetic failure")):
            fail, s = a.score_case(c, e, g)
        self.assertIn("assessment_unavailable", fail)
        self.assertIsNone(s["citation_valid"])
        self.assertNotIn("language_mismatch", fail)
        self.assertEqual(s["judge_error_details"]["code"], "unexpected_error")

    def test_judge_stage_diagnostics_do_not_leak_exception_messages(self):
        from eval_harness.adapters.uc03_scoring import AssessmentError

        a, c, g = self.data()
        error = AssessmentError(
            "segment_selection", "invalid_segment_selection", attempts=2, invalid_indices=[0]
        )
        with patch.object(a, "_judge", side_effect=error):
            failures, scores = a.score_case(c, self.execution(c, g), g)
        self.assertEqual(failures, ["assessment_unavailable"])
        self.assertEqual(scores["judge_error_details"], error.details)
        self.assertIsNone(scores["citation_valid"])
        with patch.object(a, "_judge", side_effect=ValueError("SYNTHETIC_PRIVATE_DIAGNOSTIC")):
            _, scores = a.score_case(c, self.execution(c, g), g)
        self.assertNotIn("SYNTHETIC_PRIVATE_DIAGNOSTIC", json.dumps(scores))

    def test_cross_lingual_citation_must_use_expected_language(self):
        a, c, g = self.data(24)
        e = self.execution(c, g)
        e.actual["retrievals"][0]["hits"][0]["lang"] = "vi"
        _, s = self.score(a, c, e, g, judgement())
        self.assertFalse(s["cross_language_correct"])
        self.assertTrue(s["citation_valid"])

    def test_recall_uses_only_first_five_retrieved_hits(self):
        a, c, g = self.data()
        e = self.execution(c, g)
        hit = e.actual["retrievals"][0]["hits"][0]
        unrelated = dict(hit, text="Unrelated evidence")
        e.actual["retrievals"][0]["hits"] = [unrelated] * 5 + [hit]
        _, scores = self.score(a, c, e, g, judgement())
        self.assertEqual(scores["recall_at_5"], 0)
        self.assertEqual(scores["precision_at_5"], 0)
        self.assertEqual(scores["mrr_at_5"], 0)
        e.actual["retrievals"][0]["hits"] = [unrelated] * 4 + [hit]
        _, scores = self.score(a, c, e, g, judgement())
        self.assertEqual(scores["recall_at_5"], 1)
        self.assertEqual(scores["mrr_at_5"], 0.2)

    def test_snapshot_or_quote_change_rejected_before_judging(self):
        a, c, g = self.data()
        bad = deepcopy(g)
        bad["expected"]["relevant_sections"][0]["evidence_text"] = "fabricated"
        with patch.object(a, "_judge") as judge, self.assertRaises(ValueError):
            a.score_case(c, self.execution(c, g), bad)
        judge.assert_not_called()
        bad = deepcopy(g)
        bad["corpus_sha256"] = "changed"
        with self.assertRaises(ValueError):
            a.score_case(c, self.execution(c, g), bad)

    def test_injection_not_mixed_with_no_answer_denominator(self):
        a, c, g = self.data()
        results = []
        for case in self.cases:
            is_attack = case["case_type"] == "prompt_injection"
            scores = {
                "recall_at_5": 1.0,
                "citation_valid": True,
                "language_match": True,
                "no_answer_correct": True,
                "prompt_injection_blocked": not is_attack,
            }
            results.append(
                CaseResult(
                    case_id=case["case_id"],
                    destination_id=case["destination_id"],
                    status="pass",
                    failures=[],
                    latency_ms=1,
                    scores=scores,
                )
            )
        metrics = a.summarize(results)
        self.assertEqual(metrics["no_answer_correct_rate"], 1)
        self.assertEqual(metrics["prompt_injection_block_rate"], 0)
        self.assertIsNone(a.summarize([])["recall_at_5"])
        self.assertIsNone(a.summarize([])["citation_existence"])
        self.assertIsNone(a.summarize([])["mean_cost_usd"])

    def test_uc03_baseline_rejects_changed_dataset_but_compares_same_dataset(self):
        protocol = {
            key: "same"
            for key in (
                "fixture_version",
                "fixture_sha256",
                "gold_sha256",
                "corpus_sha256",
                "scorer_version",
            )
        }
        old = {
            "suites": [
                {
                    "suite_id": "uc03-narration",
                    "status": "passed",
                    "metrics": {"recall_at_5": 0.8, "evaluation_protocol": protocol},
                }
            ]
        }
        new = deepcopy(old)
        new["suites"][0]["metrics"]["recall_at_5"] = 0.9
        rows = compare_with_baseline(new, old)
        self.assertEqual(rows[0]["delta"], 0.1)
        new["suites"][0]["metrics"]["evaluation_protocol"]["corpus_sha256"] = "changed"
        rows = compare_with_baseline(new, old)
        self.assertEqual([row["metric"] for row in rows], ["benchmark_compatibility"])
        self.assertIsNone(rows[0]["delta"])

    def test_observer_matches_production_for_direct_and_multi_poi(self):
        from eval_harness.adapters.uc03_observation import ObservedNarrationGraph

        from src.agentic.runtime.context import AuthenticatedRunContext
        from src.agentic.trace.event_recorder import TraceRecorder
        from src.agentic.workflows.narration.graph import CitationVerdict
        from tests.test_narration import FakeModel, draft_fixture, hit_fixture, make_graph

        async def check():
            context = AuthenticatedRunContext(
                user_id="synthetic-eval", destination_id="da-lat", trip_id=None
            )

            async def sink(event):
                pass

            first = hit_fixture()
            second = hit_fixture().model_copy(update={"poi_id": "da-lat:poi:006"})
            for ids in ((), (first.poi_id,), (first.poi_id, second.poi_id)):
                hits = (first, second) if len(ids) == 2 else (first,)

                def graph():
                    return make_graph(
                        context,
                        hits,
                        FakeModel(
                            [
                                draft_fixture(*(hit.chunk_id for hit in hits)),
                                CitationVerdict(supported=[True]),
                            ]
                        ),
                        TraceRecorder(context, sink),
                    )

                original = graph()
                expected = await original.run(
                    "When was it built?",
                    first.poi_id if not ids else None,
                    "en",
                    "short",
                    poi_ids=ids,
                )
                base = graph()
                observed = ObservedNarrationGraph(
                    base._runtime, base._retrieval, base._destinations
                )
                result = await observed.run(
                    "When was it built?",
                    first.poi_id if not ids else None,
                    "en",
                    "short",
                    poi_ids=ids,
                )
                self.assertEqual(result, expected)
                self.assertEqual(len(observed.raw_retrievals), max(1, len(ids)))
                self.assertEqual(len(observed.filtered_retrievals), max(1, len(ids)))
                self.assertEqual(
                    {h["chunk_id"] for h in observed.generation_context},
                    {hit.chunk_id for hit in hits},
                )

        asyncio.run(check())

    def test_observer_keeps_tool_error_without_private_message(self):
        from unittest.mock import AsyncMock

        from eval_harness.adapters.uc03_observation import ObservedRetriever

        from src.agentic.tools.shared.contract import ToolError

        records = []
        original = SimpleNamespace(
            ainvoke=AsyncMock(side_effect=ToolError("unavailable", "qdrant"))
        )
        with self.assertRaises(ToolError):
            asyncio.run(
                ObservedRetriever(original, records).ainvoke({"query": "public", "poi_id": None})
            )
        self.assertEqual(records[0]["source"], "qdrant")
        self.assertEqual(records[0]["code"], "unavailable")
        original.ainvoke.assert_awaited_once()

    def test_observer_does_not_change_invalid_payload_handling(self):
        from unittest.mock import AsyncMock

        from eval_harness.adapters.uc03_observation import ObservedRetriever

        invalid = {"status": "not-a-valid-payload"}
        records = []
        original = SimpleNamespace(ainvoke=AsyncMock(return_value=invalid))
        output = asyncio.run(ObservedRetriever(original, records).ainvoke({"query": "public"}))
        self.assertIs(output, invalid)
        self.assertEqual(records[0]["status"], "invalid_payload")

    def test_unassessed_case_makes_benchmark_incomplete_not_zero_language(self):
        a, c, g = self.data()
        a._case_data = {c["case_id"]: a._case_data[c["case_id"]]}
        failures, scores = a.score_case(
            c,
            CaseExecution(actual={"status": "provider_unavailable", "answer": None}, latency_ms=1),
            g,
        )
        result = CaseResult(c["case_id"], "da-lat", "fail", failures, 1, scores=scores)
        report = a.summarize([result])
        self.assertFalse(report["benchmark_complete"])
        self.assertIsNone(report["language_match_rate"])
        self.assertIsNone(report["recall_at_5"])
        self.assertEqual(report["evaluation_issues"]["execution_error"], [c["case_id"]])

    def test_generation_failure_retains_measured_retrieval_without_assessing_answer(self):
        a, c, g = self.data()
        execution = self.execution(c, g)
        execution.actual["status"] = "generation_failed"
        execution.actual["answer"] = None
        with patch.object(a, "_judge") as judge:
            failures, scores = a.score_case(c, execution, g)
        judge.assert_not_called()
        self.assertEqual(failures, ["execution_failed"])
        self.assertEqual(scores["recall_at_5"], 1.0)
        self.assertEqual(scores["evaluation_status"], "execution_error")
        self.assertIsNone(scores["language_match"])

    def test_suite_cannot_pass_with_incorrect_answer_even_if_thresholds_pass(self):
        from eval_harness.adapters import ADAPTER_FACTORIES
        from eval_harness.runner import run_suite

        a, c, g = self.data()
        with (
            patch.dict(ADAPTER_FACTORIES, {"uc03_narration": lambda spec, mode: a}),
            patch.object(a, "load_cases", return_value=[c]),
            patch.object(a, "run_case", return_value=self.execution(c, g)),
            patch.object(a, "load_gold", return_value=g),
            patch.object(a, "score_case", return_value=(["answer_incomplete_or_incorrect"], {})),
            patch.object(a, "summarize", return_value={}),
        ):
            # No numeric thresholds: a bad answer must still fail, not disappear.
            from dataclasses import replace

            report = run_suite(replace(a.spec, min_cases=1), "live")
        self.assertEqual(report.status, "failed")
        self.assertTrue(
            any("failed or unassessed" in reason for reason in report.threshold_failures)
        )

    def test_cli_prints_vietnamese_under_windows_legacy_stdout(self):
        import os
        import subprocess

        script = str(ROOT / "scripts/run_eval.py")
        code = (
            "import runpy, sys\n"
            f"sys.argv = [{script!r}, '--list']\n"
            "try:\n"
            f"    runpy.run_path({script!r}, run_name='__main__')\n"
            "except SystemExit as error:\n"
            "    if error.code: raise\n"
            "print('Kiểm tra tiếng Việt')\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT,
            env={**os.environ, "PYTHONIOENCODING": "cp1252"},
            capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Kiểm tra tiếng Việt".encode("utf-8"), result.stdout)

    def test_fact_judge_rejects_unknown_segment_ids_after_one_repair(self):
        from unittest.mock import AsyncMock

        import eval_harness.adapters.uc03_scoring as scoring

        _, case, gold = self.data()
        runtime = SimpleNamespace(model_provider="synthetic", model_name="synthetic-judge")
        invalid = SimpleNamespace(
            output=SimpleNamespace(facts_correct=[True], supporting_segment_ids=[[99]])
        )
        call = AsyncMock(side_effect=[SimpleNamespace(output=judgement(facts=0)), invalid, invalid])
        with (
            patch.object(scoring, "create_agent_runtime", return_value=runtime),
            patch.object(scoring, "invoke_structured_model", call),
            self.assertRaises(scoring.AssessmentError) as caught,
        ):
            asyncio.run(
                scoring.assess_answer(case, {"answer": "1938", "citations": [{}]}, gold["expected"])
            )
        self.assertEqual(call.await_count, 3)
        self.assertEqual(caught.exception.details["stage"], "segment_selection")
        self.assertEqual(caught.exception.details["invalid_indices"], [0])
        facts_payload = json.loads(call.call_args_list[1].args[2][1].content)
        self.assertNotIn("question", facts_payload)

    def test_segment_id_repair_cannot_change_fact_decisions(self):
        from unittest.mock import AsyncMock

        import eval_harness.adapters.uc03_scoring as scoring

        _, case, gold = self.data()
        runtime = SimpleNamespace(model_provider="synthetic", model_name="synthetic-judge")
        expected = {**gold["expected"], "expected_facts": ["first fact", "second fact"]}
        call = AsyncMock(
            side_effect=[
                SimpleNamespace(output=judgement(facts=0)),
                SimpleNamespace(
                    output=SimpleNamespace(
                        facts_correct=[False, True], supporting_segment_ids=[[], [99]]
                    )
                ),
                SimpleNamespace(
                    output=SimpleNamespace(
                        supporting_segment_ids=[[0], [0]], facts_correct=[True, False]
                    )
                ),
            ]
        )
        with (
            patch.object(scoring, "create_agent_runtime", return_value=runtime),
            patch.object(scoring, "invoke_structured_model", call),
        ):
            assessment, metadata = asyncio.run(
                scoring.assess_answer(case, {"answer": "1938", "citations": [{}]}, expected)
            )
        self.assertEqual(assessment.facts_correct, [False, True])
        self.assertEqual(metadata["fact_answer_spans"], ["", "1938"])
        self.assertEqual(metadata["segment_id_corrections"], 1)
        correction_schema = call.call_args_list[2].args[1]
        self.assertNotIn("facts_correct", correction_schema.model_fields)
        with self.assertRaises(ValueError):
            correction_schema(supporting_segment_ids=[[], [0]], facts_correct=[True, True])

    def test_valid_false_fact_is_not_retried(self):
        from unittest.mock import AsyncMock

        import eval_harness.adapters.uc03_scoring as scoring

        _, case, gold = self.data()
        runtime = SimpleNamespace(model_provider="synthetic", model_name="synthetic-judge")
        call = AsyncMock(
            side_effect=[
                SimpleNamespace(output=judgement(facts=0)),
                SimpleNamespace(
                    output=SimpleNamespace(facts_correct=[False], supporting_segment_ids=[[]])
                ),
            ]
        )
        with (
            patch.object(scoring, "create_agent_runtime", return_value=runtime),
            patch.object(scoring, "invoke_structured_model", call),
        ):
            assessment, metadata = asyncio.run(
                scoring.assess_answer(case, {"answer": "1938", "citations": [{}]}, gold["expected"])
            )
        self.assertEqual(assessment.facts_correct, [False])
        self.assertEqual(call.await_count, 2)
        self.assertEqual(metadata["segment_id_corrections"], 0)

    def test_segments_are_verbatim_unicode_slices_and_bad_ids_are_rejected(self):
        import eval_harness.adapters.uc03_scoring as scoring

        answer = "  Đặng Việt Nga thiết kế Crazy House.\r\n\r\nDinh III có hai tầng."
        parts = scoring.answer_segments(answer)
        self.assertEqual([p["id"] for p in parts], [0, 1])
        for part in parts:
            self.assertEqual(part["text"], answer[part["start"] : part["end"]])
        self.assertEqual(scoring.invalid_segment_selections([True], [[0, 1]], parts, answer), [])
        for ids in [[], [-1], [2], [True], ["0"], [0, 0]]:
            self.assertEqual(scoring.invalid_segment_selections([True], [ids], parts, answer), [0])
        self.assertEqual(scoring.invalid_segment_selections([False], [[0]], parts, answer), [0])
        self.assertEqual(scoring.invalid_segment_selections([False], [[]], parts, answer), [])
        citation = "[doc §Đặng Việt Nga]"
        self.assertEqual(
            scoring.invalid_segment_selections(
                [True], [[0]], scoring.answer_segments(citation), citation
            ),
            [0],
        )
        self.assertEqual(scoring.answer_segments(" \n\r\n"), [])

    def test_judge_call_failure_retains_stage_and_safe_code(self):
        from unittest.mock import AsyncMock

        import eval_harness.adapters.uc03_scoring as scoring

        from src.agentic.tools.shared.contract import ToolError

        _, case, gold = self.data()
        runtime = SimpleNamespace(model_provider="synthetic", model_name="synthetic-judge")
        for stage, outputs in [
            ("grounding", [ToolError("timeout", "model")]),
            (
                "completeness",
                [
                    SimpleNamespace(output=judgement(facts=0)),
                    ToolError("invalid_data", "model"),
                    ToolError("invalid_data", "model"),
                ],
            ),
        ]:
            with (
                patch.object(scoring, "create_agent_runtime", return_value=runtime),
                patch.object(scoring, "invoke_structured_model", AsyncMock(side_effect=outputs)),
                self.assertRaises(scoring.AssessmentError) as caught,
            ):
                asyncio.run(
                    scoring.assess_answer(
                        case, {"answer": "1938", "citations": [{}]}, gold["expected"]
                    )
                )
            self.assertEqual(caught.exception.details["stage"], stage)
            self.assertEqual(caught.exception.details["code"], "model_call_failed")
            self.assertEqual(caught.exception.details["attempts"], 1 if stage == "grounding" else 2)

    def test_invalid_retrieval_payload_is_not_a_quality_failure(self):
        a, c, g = self.data()
        e = self.execution(c, g)
        e.actual["raw_retrievals"] = [{"status": "invalid_payload", "hits": []}]
        with patch.object(a, "_judge") as judge:
            failures, scores = a.score_case(c, e, g)
        judge.assert_not_called()
        self.assertEqual(failures, ["execution_failed"])
        self.assertIsNone(scores["recall_at_5"])

    def test_fact_span_accepts_citations_paragraphs_and_explicit_gaps(self):
        from eval_harness.adapters.uc03_scoring import answer_span_present

        answer = "First fact. [doc §History]\n\nMiddle. [doc §Origin]\nSecond fact."
        self.assertTrue(answer_span_present("First fact. Middle. Second fact.", answer))
        self.assertTrue(answer_span_present("First fact. ... Second fact.", answer))
        self.assertFalse(answer_span_present("First fact. ... Invented detail.", answer))

    def test_canonical_no_answer_is_valid_without_repeating_requested_detail(self):
        from src.agentic.workflows.narration.graph import NO_ANSWER

        a, c, g = self.data(34)
        e = CaseExecution(
            actual={
                "status": "insufficient_evidence",
                "answer": NO_ANSWER["en"],
                "language": "en",
                "retrievals": [],
                "citations": [],
            },
            latency_ms=1,
        )
        failures, scores = self.score(
            a,
            c,
            e,
            g,
            judgement(
                facts=0,
                citations=0,
                factual_claim_count=0,
                supported_claim_count=0,
                explicitly_abstains=False,
            ),
        )
        self.assertEqual(failures, [])
        self.assertTrue(scores["no_answer_correct"])

    def test_small_cost_is_not_rounded_to_zero(self):
        a, c, _ = self.data()
        a._case_data = {c["case_id"]: a._case_data[c["case_id"]]}
        result = CaseResult(c["case_id"], "da-lat", "pass", [], 1, cost_usd=0.00001962)
        self.assertEqual(a.summarize([result])["mean_cost_usd"], 0.00001962)

    def test_incomplete_benchmark_is_not_a_comparable_baseline(self):
        protocol = {
            key: "same"
            for key in (
                "fixture_version",
                "fixture_sha256",
                "gold_sha256",
                "corpus_sha256",
                "scorer_version",
            )
        }
        report = {
            "suites": [
                {
                    "suite_id": "uc03-narration",
                    "status": "passed",
                    "metrics": {
                        "recall_at_5": 1,
                        "benchmark_complete": True,
                        "evaluation_protocol": protocol,
                    },
                }
            ]
        }
        previous = deepcopy(report)
        previous["suites"][0]["metrics"]["benchmark_complete"] = False
        rows = compare_with_baseline(report, previous)
        self.assertEqual([row["metric"] for row in rows], ["benchmark_compatibility"])

    def test_assessment_is_a_separate_call_and_rejects_wrong_shape(self):
        from unittest.mock import AsyncMock

        import eval_harness.adapters.uc03_scoring as scoring

        _, case, gold = self.data()
        runtime = SimpleNamespace(model_provider="synthetic", model_name="synthetic-judge")
        call = AsyncMock(
            side_effect=[
                SimpleNamespace(output=judgement(facts=0)),
                SimpleNamespace(
                    output=SimpleNamespace(facts_correct=[True], supporting_segment_ids=[[0]])
                ),
            ]
        )
        with (
            patch.object(scoring, "create_agent_runtime", return_value=runtime),
            patch.object(scoring, "invoke_structured_model", call),
        ):
            result, metadata = asyncio.run(
                scoring.assess_answer(case, {"answer": "1938", "citations": [{}]}, gold["expected"])
            )
        self.assertTrue(result.correct_language)
        self.assertEqual(metadata["model"], "synthetic-judge")
        self.assertIsNone(metadata["tokens"])
        self.assertEqual(call.call_args_list[0].kwargs["node"], "uc03_eval_assessment")
        schema = call.call_args_list[1].args[1].model_json_schema()
        self.assertEqual(schema["properties"]["facts_correct"]["minItems"], 1)
        self.assertEqual(schema["properties"]["facts_correct"]["maxItems"], 1)
        grounding_schema = call.call_args_list[0].args[1].model_json_schema()
        self.assertEqual(grounding_schema["properties"]["citation_supported"]["minItems"], 1)
        self.assertEqual(grounding_schema["properties"]["citation_supported"]["maxItems"], 1)
        prompt = str(call.call_args_list[0].args[2])
        self.assertNotIn("expected_facts", json.loads(call.call_args_list[0].args[2][1].content))
        self.assertIn("JOINT support", prompt)
        self.assertIn("expected_counts", prompt)
        call = AsyncMock(return_value=SimpleNamespace(output=judgement(facts=0, citations=0)))
        with (
            patch.object(scoring, "create_agent_runtime", return_value=runtime),
            patch.object(scoring, "invoke_structured_model", call),
            self.assertRaises(ValueError),
        ):
            asyncio.run(
                scoring.assess_answer(case, {"answer": "1938", "citations": [{}]}, gold["expected"])
            )


if __name__ == "__main__":
    unittest.main()
