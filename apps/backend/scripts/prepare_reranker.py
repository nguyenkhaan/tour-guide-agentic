"""Prepare the pinned public reranker cache; no Qdrant, embeddings or LLM calls."""

import argparse
import importlib
import json

from src.agentic.tools.retrieve_knowledge.reranker import (
    MODEL_ID,
    MODEL_REVISION,
    get_reranker,
    reranker_configuration,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download", action="store_true", help="Download pinned weights to HF cache"
    )
    args = parser.parse_args()
    torch = importlib.import_module("torch")
    if not torch.cuda.is_available():
        raise SystemExit("CUDA unavailable; install the rerank-gpu extra and a compatible driver")
    if args.download:
        hub = importlib.import_module("huggingface_hub")
        hub.snapshot_download(
            repo_id=MODEL_ID,
            revision=MODEL_REVISION,
            allow_patterns=[
                "config.json",
                "model.safetensors",
                "tokenizer.json",
                "tokenizer_config.json",
                "special_tokens_map.json",
                "sentencepiece.bpe.model",
            ],
            max_workers=2,
        )
    # Validate weights and CUDA initialization without generating any answer.
    reranker = get_reranker()
    with reranker._lock:
        reranker._load()
    print(json.dumps({"reranker": reranker_configuration(), "gpu": torch.cuda.get_device_name(0)}))


if __name__ == "__main__":
    main()
