import math
import os
import unittest
from unittest.mock import Mock, patch
from uuid import UUID

import httpx
from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import ResponseHandlingException

from src.agentic.tools.retrieve_knowledge.contract import KnowledgeHit, RetrieveKnowledgeRequest
from src.agentic.tools.retrieve_knowledge.hybrid import (
    HYBRID_MODE,
    bm25_rank,
    get_retrieval_mode,
    reciprocal_rank_fusion,
    retrieval_configuration,
    tokenize,
)
from src.agentic.tools.retrieve_knowledge.tool import COLLECTION_NAME, RetrieveKnowledgeTool
from src.agentic.tools.shared.contract import ToolError
from src.services.destination_registry import DestinationRegistry


def evidence(index: int, text: str, destination: str = "da-lat", poi: str = "002") -> KnowledgeHit:
    return KnowledgeHit(
        destination_id=destination,
        poi_id=f"{destination}:poi:{poi}",
        chunk_id=f"{destination}:chunk:{UUID(int=index)}",
        doc_id=f"{destination}:doc:example:vi",
        title="Tài liệu",
        section="Lịch sử",
        text=text,
        lang="vi",
        source_id=f"src:{destination}:synthetic",
        source_url="https://example.invalid/history",
        license="CC0 1.0",
        retrieved_at="2026-12-07",
        source_start=0,
        source_end=len(text),
        collection_version="v1",
        score=0.0,
    )


class HybridRankingTests(unittest.TestCase):
    def test_vietnamese_numbers_and_case_are_normalized(self):
        self.assertEqual(tokenize("ĐÀ LẠT 1938"), ["da", "lat", "1938"])
        self.assertEqual(tokenize("đa\u0300 la\u0323t"), tokenize("đà lạt"))

    def test_bm25_numeric_formula_and_no_match(self):
        first, second = evidence(1, "alpha alpha"), evidence(2, "beta beta")
        result = bm25_rank("alpha", [first, second])
        self.assertEqual([hit.chunk_id for hit in result], [first.chunk_id])
        self.assertAlmostEqual(result[0].score, math.log(2) * 2 * 2.5 / (2 + 1.5))
        self.assertEqual(bm25_rank("absent", [first, second]), [])
        self.assertEqual(bm25_rank("", []), [])

    def test_rrf_promotes_agreement_deduplicates_and_preserves_evidence(self):
        first, second, third = [evidence(i, f"fact {i}") for i in (1, 2, 3)]
        result = reciprocal_rank_fusion([first, second, third], [second, third])
        self.assertEqual(result[0].chunk_id, second.chunk_id)
        self.assertAlmostEqual(result[0].score, 1 / 62 + 1 / 61)
        self.assertEqual(len(result), 3)
        self.assertEqual(
            result[0].model_dump(exclude={"score"}), second.model_dump(exclude={"score"})
        )
        self.assertEqual(len(reciprocal_rank_fusion([first, first], [first])), 1)
        self.assertEqual(len(reciprocal_rank_fusion([first, second], [], limit=1)), 1)

    def test_conflicting_payload_for_same_id_is_rejected(self):
        first = evidence(1, "first")
        with self.assertRaises(ValueError):
            reciprocal_rank_fusion([first], [first.model_copy(update={"text": "other"})])

    def test_mode_is_opt_in_and_invalid_mode_is_rejected(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(get_retrieval_mode(), "dense")
        with patch.dict(os.environ, {"RAG_RETRIEVAL_MODE": "typo"}):
            with self.assertRaises(ValueError):
                get_retrieval_mode()
        with patch.dict(os.environ, {"RAG_RETRIEVAL_MODE": ""}):
            self.assertEqual(get_retrieval_mode(), "dense")
        with patch.dict(os.environ, {"RAG_RETRIEVAL_MODE": HYBRID_MODE}):
            self.assertEqual(get_retrieval_mode(), HYBRID_MODE)
            config = retrieval_configuration(get_retrieval_mode())
            self.assertEqual(
                (config["top_k"], config["dense_candidates"], config["rrf_k"]), (5, 20, 60)
            )


class HybridRetrievalTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = QdrantClient(":memory:")
        self.addCleanup(self.client.close)
        self.client.create_collection(
            COLLECTION_NAME,
            vectors_config=models.VectorParams(size=2, distance=models.Distance.COSINE),
        )
        self.embed = Mock(return_value=[1.0, 0.0])

    def seed(self, hit, vector):
        self.client.upsert(
            COLLECTION_NAME,
            [
                models.PointStruct(
                    id=hit.chunk_id.rsplit(":", 1)[-1],
                    vector=vector,
                    payload=hit.model_dump(mode="json", exclude={"score"}),
                )
            ],
        )

    def tool(self, mode="dense"):
        return RetrieveKnowledgeTool(
            DestinationRegistry(), self.embed, self.client, retrieval_mode=mode
        )

    async def test_hybrid_recovers_lexical_hit_outside_dense_candidates(self):
        target = evidence(1, "Satyavarman rebuilt the sanctuary.")
        self.seed(target, [0.0, 1.0])
        for index in range(10, 35):
            self.seed(evidence(index, "Thông tin khác."), [1.0, 0.0])
        request = RetrieveKnowledgeRequest(destination_id="da-lat", query="Satyavarman")
        baseline = await self.tool()(request)
        self.assertNotIn(target.chunk_id, [hit.chunk_id for hit in baseline.hits])
        hybrid = await self.tool(HYBRID_MODE)(request)
        self.assertIn(target.chunk_id, [hit.chunk_id for hit in hybrid.hits])
        self.assertLessEqual(len(hybrid.hits), 5)

    async def test_filters_pagination_and_cross_language_use_same_collection(self):
        for index in range(1, 259):
            self.seed(evidence(index, "Bia ký Satyavarman."), [1.0, 0.0])
        self.seed(evidence(300, "Satyavarman", "nha-trang"), [1.0, 0.0])
        self.seed(evidence(301, "Satyavarman", poi="003"), [1.0, 0.0])
        with patch.object(self.client, "scroll", wraps=self.client.scroll) as scroll:
            result = await self.tool(HYBRID_MODE)(
                RetrieveKnowledgeRequest(
                    destination_id="da-lat", poi_id="da-lat:poi:002", query="Who was Satyavarman?"
                )
            )
        self.assertEqual(scroll.call_count, 2)
        self.assertTrue(
            all(
                hit.destination_id == "da-lat"
                and hit.poi_id == "da-lat:poi:002"
                and hit.lang == "vi"
                for hit in result.hits
            )
        )

    async def test_dense_never_scrolls_and_hybrid_does_not_write_or_embed_documents(self):
        self.seed(evidence(1, "Ga Đà Lạt năm 1938."), [1.0, 0.0])
        request = RetrieveKnowledgeRequest(destination_id="da-lat", query="Ga năm nào?")
        with (
            patch.object(self.client, "scroll", wraps=self.client.scroll) as scroll,
            patch.object(self.client, "upsert", side_effect=AssertionError("read only")),
        ):
            await self.tool()(request)
            scroll.assert_not_called()
            await self.tool(HYBRID_MODE)(request)
        self.assertEqual(self.embed.call_count, 2)

    async def test_invalid_scrolled_evidence_fails_closed(self):
        self.seed(evidence(1, "History."), [1.0, 0.0])
        foreign = evidence(2, "History.", "nha-trang")
        record = models.Record(
            id=str(UUID(int=2)), payload=foreign.model_dump(mode="json", exclude={"score"})
        )
        with patch.object(self.client, "scroll", return_value=([record], None)):
            with self.assertRaises(ToolError):
                await self.tool(HYBRID_MODE)(
                    RetrieveKnowledgeRequest(destination_id="da-lat", query="History")
                )

    async def test_private_query_never_reaches_either_search(self):
        with patch.object(self.client, "scroll") as scroll:
            with self.assertRaises(ToolError):
                await self.tool(HYBRID_MODE)(
                    RetrieveKnowledgeRequest(
                        destination_id="da-lat", query="My medical history: private"
                    )
                )
        self.embed.assert_not_called()
        scroll.assert_not_called()

    async def test_lexical_outage_is_an_error_not_a_silent_dense_fallback(self):
        self.seed(evidence(1, "History."), [1.0, 0.0])
        with patch.object(
            self.client,
            "scroll",
            side_effect=ResponseHandlingException(httpx.ConnectError("synthetic unavailable")),
        ):
            with self.assertRaises(ToolError) as caught:
                await self.tool(HYBRID_MODE)(
                    RetrieveKnowledgeRequest(destination_id="da-lat", query="History")
                )
        self.assertEqual(caught.exception.source, "qdrant")
        self.assertTrue(caught.exception.retryable)

    async def test_empty_hybrid_collection_returns_no_evidence(self):
        result = await self.tool(HYBRID_MODE)(
            RetrieveKnowledgeRequest(destination_id="da-lat", query="History")
        )
        self.assertEqual((result.status, result.hits), ("no_evidence", ()))
