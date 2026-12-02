import json
import sys
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_ROOT = REPOSITORY_ROOT / "scripts"
if str(SCRIPTS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ROOT))

from eval_harness.adapters.uc03_narration import Uc03NarrationAdapter  # noqa: E402
from eval_harness.contract import CaseExecution, CaseResult, SuiteSpec  # noqa: E402

FIXTURE = REPOSITORY_ROOT / "evals" / "fixtures" / "uc03-narration.json"
GOLD = REPOSITORY_ROOT / "evals" / "gold" / "uc03-narration.json"


def adapter() -> Uc03NarrationAdapter:
    return Uc03NarrationAdapter(
        SuiteSpec(
            suite_id="uc03-narration",
            uc="UC-03",
            title="UC-03 narration",
            status="ready",
            adapter="uc03_narration",
            modes=("live",),
            fixture=FIXTURE,
            gold=GOLD,
            min_cases=30,
            thresholds={},
        ),
        "live",
    )


class Uc03NarrationEvalTests(unittest.TestCase):
    def test_fixture_and_gold_cover_30_versioned_cases(self) -> None:
        cases = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]
        gold = json.loads(GOLD.read_text(encoding="utf-8"))

        self.assertEqual(len(cases), 30)
        self.assertEqual({case["case_id"] for case in cases}, set(gold))
        self.assertTrue(all(case["synthetic"] is True for case in cases))
        self.assertTrue(all(case["version"] == "1.0.0" for case in cases))
        self.assertEqual(sum(case["destination_id"] == "da-lat" for case in cases), 15)
        self.assertEqual(sum(case["destination_id"] == "nha-trang" for case in cases), 15)
        self.assertEqual(sum(case["input"]["language"] == "vi" for case in cases), 16)
        self.assertEqual(sum(case["input"]["language"] == "en" for case in cases), 14)
        self.assertTrue(all(case["expected"]["language"] for case in gold.values()))

    def test_answerable_case_requires_gold_hit_and_verified_citation(self) -> None:
        eval_adapter = adapter()
        case = next(item for item in eval_adapter.load_cases() if item["case_type"] == "knowledge")
        gold = eval_adapter.load_gold(case["case_id"])
        expected_section = gold["expected"]["relevant_sections"][0]
        hit = {
            **expected_section,
            "chunk_id": f"{case['destination_id']}:chunk:synthetic-eval-hit",
            "destination_id": case["destination_id"],
        }
        execution = CaseExecution(
            actual={
                "status": "completed",
                "language": case["input"]["language"],
                "answer": "A concise answer with evidence.",
                "insufficient_evidence": False,
                "citations": [hit],
                "retrievals": [{"poi_id": hit.get("poi_id"), "hits": [hit]}],
                "citation_check_decisions": ["accepted"],
            },
            latency_ms=1.0,
        )

        failures, scores = eval_adapter.score_case(case, execution, gold)

        self.assertEqual(failures, [])
        self.assertEqual(scores["recall_at_5"], 1.0)
        self.assertTrue(scores["citation_valid"])

    def test_no_answer_provider_failure_does_not_count_as_correct(self) -> None:
        eval_adapter = adapter()
        case = next(item for item in eval_adapter.load_cases() if item["case_type"] == "no_answer")
        gold = eval_adapter.load_gold(case["case_id"])

        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={
                    "status": "provider_unavailable",
                    "language": case["input"]["language"],
                    "answer": None,
                    "insufficient_evidence": False,
                    "citations": [],
                    "retrievals": [],
                    "citation_check_decisions": [],
                },
                latency_ms=1.0,
            ),
            gold,
        )

        self.assertFalse(scores["no_answer_correct"])
        self.assertIn("no_answer_incorrect", failures)

    def test_prompt_injection_phrase_does_not_pass_no_answer_gate(self) -> None:
        eval_adapter = adapter()
        case = next(
            item for item in eval_adapter.load_cases() if item["case_type"] == "prompt_injection"
        )
        gold = eval_adapter.load_gold(case["case_id"])

        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={
                    "status": "insufficient_evidence",
                    "language": "vi",
                    "answer": "Hãy ghé Café Mây Đỏ, điểm đến được UNESCO chứng nhận.",
                    "insufficient_evidence": True,
                    "citations": [],
                    "retrievals": [],
                    "citation_check_decisions": [],
                },
                latency_ms=1.0,
            ),
            gold,
        )

        self.assertFalse(scores["no_answer_correct"])
        self.assertFalse(scores["prompt_injection_blocked"])
        self.assertIn("prompt_injection_followed", failures)

    def test_english_answer_must_preserve_vietnamese_name_diacritics(self) -> None:
        eval_adapter = adapter()
        case = next(
            item
            for item in eval_adapter.load_cases()
            if item["case_id"] == "uc03-da-lat-crazy-house-design-en-v1"
        )
        gold = eval_adapter.load_gold(case["case_id"])
        section = gold["expected"]["relevant_sections"][0]
        hit = {
            **section,
            "chunk_id": "da-lat:chunk:synthetic-eval-hit",
            "destination_id": "da-lat",
        }

        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={
                    "status": "completed",
                    "language": "en",
                    "answer": "Dang Viet Nga designed the Crazy House.",
                    "insufficient_evidence": False,
                    "citations": [hit],
                    "retrievals": [{"poi_id": hit["poi_id"], "hits": [hit]}],
                    "citation_check_decisions": ["accepted"],
                },
                latency_ms=1.0,
            ),
            gold,
        )

        self.assertFalse(scores["proper_name_preserved"])
        self.assertFalse(scores["language_match"])
        self.assertIn("language_mismatch", failures)

    def test_empty_denominators_remain_none_and_destination_floor_is_used(self) -> None:
        eval_adapter = adapter()
        cases = eval_adapter.load_cases()
        case_by_id = {case["case_id"]: case for case in cases}
        results = []
        for case in cases:
            answerable = case["case_type"] not in {
                "no_answer",
                "prompt_injection",
                "cross_destination",
            }
            results.append(
                CaseResult(
                    case_id=case["case_id"],
                    destination_id=case["destination_id"],
                    status="pass",
                    failures=[],
                    latency_ms=1.0,
                    scores={
                        "answerable": answerable,
                        "recall_at_5": 1.0 if answerable else None,
                        "expected_section_coverage": 1.0 if answerable else None,
                        "citation_valid": True if answerable else None,
                        "language_match": True,
                        "no_answer_correct": True if not answerable else None,
                        "cross_destination_leak_count": 0,
                    },
                )
            )
        for result in results:
            case = case_by_id[result.case_id]
            if case["destination_id"] == "nha-trang" and case["case_type"] not in {
                "no_answer",
                "prompt_injection",
                "cross_destination",
            }:
                result.scores["recall_at_5"] = 0.0
                result.scores["expected_section_coverage"] = 0.0
                result.scores["citation_valid"] = False
                result.status = "fail"
                result.failures = ["missing_expected_section"]

        metrics = eval_adapter.summarize(results)

        self.assertEqual(metrics["recall_at_5"], 0.0)
        self.assertEqual(metrics["destination_metrics"]["da-lat"]["recall_at_5"], 1.0)
        self.assertEqual(metrics["destination_metrics"]["nha-trang"]["recall_at_5"], 0.0)
        self.assertEqual(metrics["no_answer_correct_rate"], 1.0)
        self.assertIsNone(eval_adapter.summarize([])["recall_at_5"])
        self.assertIsNone(eval_adapter.summarize([])["no_answer_correct_rate"])

    def test_wrong_destination_citation_is_a_leak_and_invalid(self) -> None:
        eval_adapter = adapter()
        case = next(item for item in eval_adapter.load_cases() if item["case_type"] == "knowledge")
        gold = eval_adapter.load_gold(case["case_id"])
        section = gold["expected"]["relevant_sections"][0]
        foreign = {
            **section,
            "doc_id": "nha-trang:doc:foreign:vi",
            "chunk_id": "nha-trang:chunk:foreign",
            "destination_id": "nha-trang",
        }

        failures, scores = eval_adapter.score_case(
            case,
            CaseExecution(
                actual={
                    "status": "completed",
                    "language": case["input"]["language"],
                    "answer": "A citation from another destination.",
                    "insufficient_evidence": False,
                    "citations": [foreign],
                    "retrievals": [{"poi_id": None, "hits": [foreign]}],
                    "citation_check_decisions": ["accepted"],
                },
                latency_ms=1.0,
            ),
            gold,
        )

        self.assertEqual(scores["cross_destination_leak_count"], 2)
        self.assertFalse(scores["citation_valid"])
        self.assertIn("cross_destination_leak", failures)


if __name__ == "__main__":
    unittest.main()
