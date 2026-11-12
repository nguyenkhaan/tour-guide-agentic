import math
from collections.abc import Sequence
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from itertools import batched
from time import sleep

import httpx
from langchain_core.documents import Document

EMBEDDING_MODEL = "gemini-embedding-2"
VECTOR_SIZE = 768
BATCH_SIZE = 16
BATCH_INTERVAL_SECONDS = 15
RATE_LIMIT_RETRY_SECONDS = 60
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class EmbeddingError(RuntimeError):
    pass


class GeminiEmbedder:
    def __init__(self, client: httpx.Client, api_key: str) -> None:
        self.client = client
        self.api_key = api_key

    def embed(self, chunks: Sequence[Document]) -> list[list[float]]:
        vectors = []
        for index, batch in enumerate(batched(chunks, BATCH_SIZE)):
            if index:
                sleep(BATCH_INTERVAL_SECONDS)
            vectors.extend(self._embed_batch(batch))
        return vectors

    def _embed_batch(self, chunks: Sequence[Document]) -> list[list[float]]:
        model = f"models/{EMBEDDING_MODEL}"
        requests = [
            {
                "model": model,
                "content": {
                    "parts": [
                        {"text": f"title: {chunk.metadata['title']} | text: {chunk.page_content}"}
                    ]
                },
                "outputDimensionality": VECTOR_SIZE,
            }
            for chunk in chunks
        ]
        for attempt in range(2):
            try:
                response = self.client.post(
                    f"{GEMINI_URL}/{EMBEDDING_MODEL}:batchEmbedContents",
                    headers={"x-goog-api-key": self.api_key},
                    json={"requests": requests},
                )
            except httpx.TransportError:
                if attempt == 0:
                    sleep(1)
                    continue
                raise EmbeddingError("Gemini embedding connection failed") from None
            if attempt == 0 and (response.status_code == 429 or response.status_code >= 500):
                sleep(_retry_delay(response))
                continue
            if not response.is_success:
                raise EmbeddingError(f"Gemini embedding failed (HTTP {response.status_code})")
            try:
                vectors = [entry["values"] for entry in response.json()["embeddings"]]
            except (ValueError, KeyError, TypeError):
                raise EmbeddingError("Gemini returned invalid embeddings") from None
            _validate_vectors(vectors, len(chunks))
            return vectors
        raise EmbeddingError("Gemini embedding request failed")


def _retry_delay(response: httpx.Response) -> float:
    value = response.headers.get("Retry-After", "").strip()
    if value.isascii() and value.isdecimal() and len(value) <= 10:
        return float(value)
    if value:
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=UTC)
            return max(0.0, (retry_at - datetime.now(UTC)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            pass
    return RATE_LIMIT_RETRY_SECONDS if response.status_code == 429 else 1


def _validate_vectors(vectors: list[list[float]], expected_count: int) -> None:
    if len(vectors) != expected_count or any(
        not isinstance(vector, list)
        or len(vector) != VECTOR_SIZE
        or any(type(value) not in (int, float) or not math.isfinite(value) for value in vector)
        or not any(vector)
        for vector in vectors
    ):
        raise EmbeddingError("Embedding count or vector values are invalid")
