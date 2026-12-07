"""Optional BM25 + reciprocal-rank fusion over the same scoped Qdrant payloads."""

import math
import os
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Sequence

from src.agentic.tools.retrieve_knowledge.contract import KnowledgeHit
from src.agentic.tools.retrieve_knowledge.reranker import RERANK_MODE, reranker_configuration

HYBRID_MODE = "hybrid_bm25_rrf"
CANDIDATE_LIMIT = 20
BM25_K1 = 1.5
BM25_B = 0.75
RRF_K = 60


def get_retrieval_mode() -> str:
    mode = os.getenv("RAG_RETRIEVAL_MODE", "dense").strip() or "dense"
    if mode not in {"dense", HYBRID_MODE, RERANK_MODE}:
        raise ValueError("Unsupported RAG_RETRIEVAL_MODE")
    return mode


def retrieval_configuration(mode: str) -> dict[str, object]:
    return {
        "mode": mode,
        "top_k": 5,
        "dense_candidates": CANDIDATE_LIMIT if mode in {HYBRID_MODE, RERANK_MODE} else 5,
        **(
            {
                "bm25_candidates": CANDIDATE_LIMIT,
                "bm25_k1": BM25_K1,
                "bm25_b": BM25_B,
                "rrf_k": RRF_K,
                "tokenizer": "unicode_words_casefold_accentfold_v1",
                "bm25_fields": ["title", "text"],
                "lexical_corpus": "scoped_qdrant_payloads",
            }
            if mode in {HYBRID_MODE, RERANK_MODE}
            else {}
        ),
        **(
            {"rrf_candidates": CANDIDATE_LIMIT, "reranker": reranker_configuration()}
            if mode == RERANK_MODE
            else {}
        ),
    }


def tokenize(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKD", text.casefold()).replace("đ", "d")
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    return re.findall(r"[^\W_]+", normalized, flags=re.UNICODE)


def bm25_rank(query: str, hits: Sequence[KnowledgeHit]) -> list[KnowledgeHit]:
    terms = sorted(set(tokenize(query)))
    if not hits or not terms:
        return []
    documents = [Counter(tokenize(f"{hit.title} {hit.text}")) for hit in hits]
    lengths = [sum(document.values()) for document in documents]
    average_length = sum(lengths) / len(documents)
    if not average_length:
        return []
    frequencies: Counter[str] = Counter()
    for document in documents:
        frequencies.update(document.keys())
    scored = []
    for hit, document, length in zip(hits, documents, lengths, strict=True):
        score = 0.0
        for term in terms:
            frequency = document[term]
            if not frequency:
                continue
            # Positive Robertson/Lucene IDF; no relevance labels or gold enter ranking.
            idf = math.log1p((len(documents) - frequencies[term] + 0.5) / (frequencies[term] + 0.5))
            denominator = frequency + BM25_K1 * (1 - BM25_B + BM25_B * length / average_length)
            score += idf * frequency * (BM25_K1 + 1) / denominator
        if score > 0:
            scored.append(hit.model_copy(update={"score": score}))
    return sorted(scored, key=lambda hit: (-hit.score, hit.chunk_id))[:CANDIDATE_LIMIT]


def reciprocal_rank_fusion(
    dense: Sequence[KnowledgeHit], lexical: Sequence[KnowledgeHit], *, limit: int = 5
) -> tuple[KnowledgeHit, ...]:
    scores: dict[str, float] = defaultdict(float)
    evidence: dict[str, KnowledgeHit] = {}
    for ranking in (dense, lexical):
        seen: set[str] = set()
        for rank, hit in enumerate(ranking, 1):
            if hit.chunk_id in seen:
                continue
            seen.add(hit.chunk_id)
            if hit.chunk_id in evidence:
                left = evidence[hit.chunk_id].model_dump(exclude={"score"})
                if left != hit.model_dump(exclude={"score"}):
                    raise ValueError("Conflicting evidence for one chunk ID")
            evidence[hit.chunk_id] = hit
            scores[hit.chunk_id] += 1 / (RRF_K + rank)
    ordered = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))[:limit]
    return tuple(evidence[key].model_copy(update={"score": scores[key]}) for key in ordered)
