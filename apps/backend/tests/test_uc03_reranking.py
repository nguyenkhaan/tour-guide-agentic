import asyncio
import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, Mock, patch

from src.agentic.tools.retrieve_knowledge.contract import RetrieveKnowledgeRequest
from src.agentic.tools.retrieve_knowledge.hybrid import (
    HYBRID_MODE,
    get_retrieval_mode,
    retrieval_configuration,
)
from src.agentic.tools.retrieve_knowledge.reranker import (
    RERANK_MODE,
    CudaCrossEncoder,
    capture_reranking,
    get_reranker,
    rank_hits,
)
from src.agentic.tools.shared.contract import ToolError
from tests import test_uc03_hybrid_retrieval as hybrid_tests

evidence = hybrid_tests.evidence


class RerankingTests(unittest.TestCase):
    def test_public_loader_uses_shared_lock_and_preserves_failures(self):
        subject = CudaCrossEncoder()
        subject._lock = MagicMock()
        with patch.object(subject, "_load") as load:
            subject.ensure_loaded()
            load.assert_called_once()
            subject._lock.__enter__.assert_called_once()
            subject._lock.__exit__.assert_called_once()
        with patch.object(
            subject, "_load", side_effect=ToolError("unavailable", "knowledge_reranker")
        ):
            with self.assertRaises(ToolError):
                subject.ensure_loaded()

    def test_concurrent_requests_share_one_instance(self):
        module = "src.agentic.tools.retrieve_knowledge.reranker"
        with patch(f"{module}._instance", None), patch(f"{module}.CudaCrossEncoder") as factory:
            with ThreadPoolExecutor(max_workers=8) as pool:
                instances = list(pool.map(lambda _: get_reranker(), range(16)))
            factory.assert_called_once()
            self.assertTrue(all(instance is instances[0] for instance in instances))

    def test_modes_configuration_and_lazy_dependencies(self):
        with patch.dict(os.environ, {"RAG_RETRIEVAL_MODE": RERANK_MODE}):
            self.assertEqual(get_retrieval_mode(), RERANK_MODE)
        self.assertEqual(
            retrieval_configuration("dense"), {"mode": "dense", "top_k": 5, "dense_candidates": 5}
        )
        config = retrieval_configuration(RERANK_MODE)
        self.assertEqual((config["top_k"], config["rrf_candidates"]), (5, 20))
        self.assertEqual(config["reranker"]["device"], "cuda:0")
        self.assertNotIn("reranker", retrieval_configuration(HYBRID_MODE))
        with patch.dict(sys.modules, {"torch": None, "transformers": None}):
            self.assertEqual(CudaCrossEncoder().rerank("query", []), ())

    def test_rank_preserves_payload_and_uses_stable_ties(self):
        hits = [evidence(i, f"Fact {i}") for i in range(1, 9)]
        scores = [0.0] * 7 + [10.0]
        output = rank_hits(hits, scores)
        self.assertEqual(output[0].chunk_id, hits[-1].chunk_id)
        self.assertEqual(len(output), 5)
        self.assertEqual(
            output[0].model_dump(exclude={"score"}), hits[-1].model_dump(exclude={"score"})
        )
        self.assertEqual(rank_hits(hits[:2][::-1], [1.0, 1.0])[0].chunk_id, hits[0].chunk_id)
        self.assertEqual(len(rank_hits(hits[:2], [0.1, 0.2])), 2)
        for invalid in ([1.0], [float("nan")] * 8, [float("inf")] * 8):
            with self.assertRaises(ToolError):
                rank_hits(hits, invalid)

    def test_no_cuda_or_missing_dependency_fails_without_fallback(self):
        for torch in (Mock(cuda=Mock(is_available=Mock(return_value=False))), None):
            with patch.dict(sys.modules, {"torch": torch}):
                with capture_reranking() as records:
                    with self.assertRaises(ToolError) as caught:
                        CudaCrossEncoder().rerank("History", [evidence(1, "History")])
            self.assertEqual(
                (caught.exception.code, caught.exception.source),
                ("unavailable", "knowledge_reranker"),
            )
            self.assertEqual(records[0]["status"], "error")

    def test_gpu_batches_eval_mode_and_reuse(self):
        torch = MagicMock()
        torch.cuda.is_available.return_value = True
        torch.cuda.get_device_name.return_value = "synthetic GPU"
        torch.__version__ = "synthetic"
        torch.inference_mode.return_value.__enter__ = Mock()
        torch.inference_mode.return_value.__exit__ = Mock(return_value=False)
        tokenizer = Mock()

        def tokenize(pairs, **kwargs):
            if not kwargs.get("return_tensors"):
                return {"input_ids": [[0, 1]] * len(pairs)}
            return Mock(to=Mock(return_value={"input_ids": "synthetic CUDA tensor"}))

        tokenizer.side_effect = tokenize
        model = Mock()
        model.return_value.logits.view.return_value.float.return_value.cpu.return_value.tolist.side_effect = [
            [1.0] * 4,
            [9.0],
            [0.0],
        ]
        transformers = Mock(__version__="synthetic")
        transformers.AutoTokenizer.from_pretrained.return_value = tokenizer
        transformers.AutoModelForSequenceClassification.from_pretrained.return_value = model
        with patch.dict(sys.modules, {"torch": torch, "transformers": transformers}):
            reranker = CudaCrossEncoder()
            with capture_reranking() as records:
                output = reranker.rerank("History", [evidence(i, "History") for i in range(1, 6)])
                reranker.rerank("History", [evidence(6, "History")])
        self.assertEqual(output[0].chunk_id, evidence(5, "History").chunk_id)
        self.assertEqual([record["cold_start"] for record in records], [True, False])
        transformers.AutoModelForSequenceClassification.from_pretrained.assert_called_once()
        model.to.assert_called_once_with("cuda:0")
        model.eval.assert_called_once()
        self.assertEqual(model.call_count, 3)

    def test_observation_copies_to_thread_and_resets(self):
        async def work():
            with capture_reranking() as records:
                with patch.object(
                    CudaCrossEncoder,
                    "_load",
                    side_effect=ToolError("unavailable", "knowledge_reranker"),
                ):
                    try:
                        await asyncio.to_thread(
                            CudaCrossEncoder().rerank, "History", [evidence(1, "History")]
                        )
                    except ToolError:
                        pass
                return records

        self.assertEqual(len(asyncio.run(work())), 1)
        with capture_reranking() as other:
            self.assertEqual(other, [])

    def test_eval_exports_observation_without_changing_score(self):
        from tests.test_uc03_narration_eval import adapter

        subject = adapter()
        record = {"status": "error", "configuration": {"device": "cuda:0"}}
        execution = Mock(actual={"reranking": [record]})
        with patch.object(
            subject, "_score_case", return_value=(["execution_failed"], {"recall_at_5": None})
        ):
            failures, scores = subject.score_case({}, execution, {})
        self.assertEqual(failures, ["execution_failed"])
        self.assertIsNone(scores["recall_at_5"])
        self.assertEqual(scores["reranking"], [record])


class RerankingRetrievalTests(hybrid_tests.HybridRetrievalTests):
    async def test_reranker_sees_twenty_scoped_candidates_and_selects_outside_old_top5(self):
        for i in range(1, 26):
            self.seed(evidence(i, "History", poi="002"), [1.0, 0.0])
        self.seed(evidence(50, "History", destination="nha-trang"), [1.0, 0.0])
        self.seed(evidence(51, "History", poi="003"), [1.0, 0.0])
        request = RetrieveKnowledgeRequest(
            destination_id="da-lat", poi_id="da-lat:poi:002", query="History"
        )

        def rerank(query, hits, *, limit):
            self.assertEqual(len(hits), 20)
            self.assertTrue(
                all(hit.poi_id == request.poi_id and hit.destination_id == "da-lat" for hit in hits)
            )
            return rank_hits(hits, [float(i) for i in range(len(hits))], limit=limit)

        with patch("src.agentic.tools.retrieve_knowledge.tool.get_reranker") as factory:
            factory.return_value.rerank.side_effect = rerank
            old = await self.tool(HYBRID_MODE)(request)
            factory.assert_not_called()
            output = await self.tool(RERANK_MODE)(request)
        self.assertEqual(len(output.hits), 5)
        self.assertNotIn(output.hits[0].chunk_id, [hit.chunk_id for hit in old.hits])

    async def test_reranker_failure_is_not_hybrid_fallback(self):
        self.seed(evidence(1, "History"), [1.0, 0.0])
        with patch("src.agentic.tools.retrieve_knowledge.tool.get_reranker") as factory:
            factory.return_value.rerank.side_effect = ToolError("unavailable", "knowledge_reranker")
            with self.assertRaises(ToolError):
                await self.tool(RERANK_MODE)(
                    RetrieveKnowledgeRequest(destination_id="da-lat", query="History")
                )

    async def test_empty_collection_never_loads_reranker(self):
        with patch("src.agentic.tools.retrieve_knowledge.tool.get_reranker") as factory:
            output = await self.tool(RERANK_MODE)(
                RetrieveKnowledgeRequest(destination_id="da-lat", query="History")
            )
        self.assertEqual(output.hits, ())
        factory.assert_not_called()
