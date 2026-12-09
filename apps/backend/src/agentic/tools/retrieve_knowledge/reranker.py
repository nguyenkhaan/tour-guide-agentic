"""Pinned CUDA cross-encoder; heavy dependencies load only in configuration 3."""

import importlib
import math
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from threading import RLock
from time import perf_counter
from typing import Any

from src.agentic.tools.retrieve_knowledge.contract import KnowledgeHit
from src.agentic.tools.shared.contract import ToolError

RERANK_MODE = "hybrid_bm25_rrf_rerank"
MODEL_ID = "BAAI/bge-reranker-v2-m3"
MODEL_REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
BATCH_SIZE = 4
MAX_LENGTH = 1024
_records: ContextVar[list[dict[str, Any]] | None] = ContextVar("rerank_records", default=None)


def reranker_configuration() -> dict[str, object]:
    return {
        "model": MODEL_ID,
        "revision": MODEL_REVISION,
        "device": "cuda:0",
        "dtype": "float16",
        "batch_size": BATCH_SIZE,
        "max_length": MAX_LENGTH,
        "fields": ["title", "text"],
        "score": "raw_cross_encoder_logit",
        "truncation": "longest_first_for_reranking_only",
        "fallback": "none",
    }


@contextmanager
def capture_reranking() -> Iterator[list[dict[str, Any]]]:
    """Eval-only observation; context is copied into asyncio.to_thread, never shared."""
    records: list[dict[str, Any]] = []
    token = _records.set(records)
    try:
        yield records
    finally:
        _records.reset(token)


def rank_hits(
    hits: Sequence[KnowledgeHit], scores: Sequence[float], *, limit: int = 5
) -> tuple[KnowledgeHit, ...]:
    if len(hits) != len(scores) or not all(math.isfinite(score) for score in scores):
        raise ToolError("invalid_data", "knowledge_reranker")
    # Preserve the validated payload. Only score and ordering change.
    ranked = sorted(zip(hits, scores, strict=True), key=lambda item: (-item[1], item[0].chunk_id))
    return tuple(hit.model_copy(update={"score": score}) for hit, score in ranked[:limit])


class CudaCrossEncoder:
    def __init__(self) -> None:
        self._lock = RLock()
        self._torch: Any = None
        self._tokenizer: Any = None
        self._model: Any = None

    def ensure_loaded(self) -> None:
        """Validate the pinned cache and CUDA under the same inference lock."""
        with self._lock:
            self._load()

    def _load(self) -> bool:
        if self._model is not None:
            return False
        torch = importlib.import_module("torch")
        if not torch.cuda.is_available():
            raise ToolError("unavailable", "knowledge_reranker")
        transformers = importlib.import_module("transformers")
        common = {
            "revision": MODEL_REVISION,
            "trust_remote_code": False,
            "local_files_only": True,
        }
        tokenizer = transformers.AutoTokenizer.from_pretrained(MODEL_ID, **common)
        model = transformers.AutoModelForSequenceClassification.from_pretrained(
            MODEL_ID, dtype=torch.float16, use_safetensors=True, **common
        )
        model.to("cuda:0")
        model.eval()
        torch.cuda.synchronize()
        self._torch, self._tokenizer, self._model = torch, tokenizer, model
        return True

    def rerank(
        self, query: str, hits: Sequence[KnowledgeHit], *, limit: int = 5
    ) -> tuple[KnowledgeHit, ...]:
        if not hits:
            return ()
        started = perf_counter()
        record: dict[str, Any] = {
            "destination_id": hits[0].destination_id,
            "poi_id": hits[0].poi_id,
            "configuration": reranker_configuration(),
            "candidates": [hit.chunk_id for hit in hits],
        }
        try:
            # Bound simultaneous GPU memory use, including model initialization.
            with self._lock:
                load_started = perf_counter()
                cold = self._load()
                record["cold_start"] = cold
                record["load_ms"] = round((perf_counter() - load_started) * 1000, 3) if cold else 0
                torch = self._torch
                record["gpu"] = torch.cuda.get_device_name(0)
                record["torch_version"] = str(torch.__version__)
                record["transformers_version"] = str(
                    importlib.import_module("transformers").__version__
                )
                pairs = [(query, f"{hit.title}\n{hit.text}") for hit in hits]
                lengths = self._tokenizer(pairs, padding=False, truncation=False)["input_ids"]
                record["truncated_pairs"] = sum(len(ids) > MAX_LENGTH for ids in lengths)
                scores: list[float] = []
                inference_started = perf_counter()
                with torch.inference_mode():
                    for start in range(0, len(pairs), BATCH_SIZE):
                        inputs = self._tokenizer(
                            pairs[start : start + BATCH_SIZE],
                            padding=True,
                            truncation=True,
                            max_length=MAX_LENGTH,
                            return_tensors="pt",
                        ).to("cuda:0")
                        logits = self._model(**inputs, return_dict=True).logits
                        scores.extend(logits.view(-1).float().cpu().tolist())
                torch.cuda.synchronize()
                record["inference_ms"] = round((perf_counter() - inference_started) * 1000, 3)
                ranked = rank_hits(hits, scores, limit=limit)
                record["scores"] = scores
                record["selected"] = [hit.chunk_id for hit in ranked]
                record["status"] = "ok"
                return ranked
        except ToolError:
            record["status"] = "error"
            raise
        except Exception:
            # No CPU/hybrid fallback, raw provider errors or paths in public errors.
            record["status"] = "error"
            raise ToolError("unavailable", "knowledge_reranker") from None
        finally:
            record["latency_ms"] = round((perf_counter() - started) * 1000, 3)
            records = _records.get()
            if records is not None:
                records.append(record)


_instance: CudaCrossEncoder | None = None
_instance_lock = RLock()


def get_reranker() -> CudaCrossEncoder:
    global _instance
    with _instance_lock:
        if _instance is None:
            _instance = CudaCrossEncoder()
        return _instance
