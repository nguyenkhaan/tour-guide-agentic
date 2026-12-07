import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx
from dotenv import load_dotenv
from langchain_core.documents import Document

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from src.services.destination_registry import DestinationRegistry
from src.services.rag_corpus import load_corpus, split_document
from src.services.rag_embedding import EMBEDDING_MODEL, VECTOR_SIZE, EmbeddingError, GeminiEmbedder


def _write_embeddings(
    path: Path, chunks: list[Document], vectors: list[list[float]], collection_version: str = "v2"
) -> None:
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False
        ) as output:
            temporary = Path(output.name)
            for chunk, vector in zip(chunks, vectors, strict=True):
                record = {
                    **chunk.metadata,
                    "schema_version": 1,
                    "point_id": chunk.id,
                    "embedding_model": EMBEDDING_MODEL,
                    "vector_size": VECTOR_SIZE,
                    "collection_version": collection_version,
                    "text": chunk.page_content,
                    "vector": vector,
                }
                output.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--document", action="append", default=[])
    parser.add_argument("--show-chunks", action="store_true")
    parser.add_argument("--embed", action="store_true")
    parser.add_argument("--output", type=Path, help="Write complete embeddings to a JSONL file")
    parser.add_argument("--collection-version", default="v2")
    args = parser.parse_args()
    if args.output is not None and (not args.embed or args.output.suffix.lower() != ".jsonl"):
        parser.error("--output requires --embed and a .jsonl path")
    selected = frozenset(args.document)
    try:
        corpus = load_corpus(DestinationRegistry(), selected)
    except (OSError, ValueError):
        print("Cannot load destination manifests or corpus inventory.", file=sys.stderr)
        return 1
    missing = selected.difference(document.id for document in corpus.documents)
    if missing:
        print(
            f"Requested documents are missing or ineligible: {', '.join(sorted(missing))}",
            file=sys.stderr,
        )
    for path, reason in corpus.skipped.items():
        print(f"Skipped {path}: {reason}")
    chunks = []
    for document in corpus.documents:
        document_chunks = split_document(document)
        if not document_chunks:
            print(f"Skipped {document.id}: no narration sections")
            if document.id in selected:
                return 1
            continue
        chunks.extend(document_chunks)
        print(f"{document.id}: {len(document_chunks)} chunks")
        if args.show_chunks:
            for chunk in document_chunks:
                print(f"[{chunk.metadata['chunk_id']}] {chunk.metadata['section']}")
                print(chunk.page_content)
    if missing or not chunks:
        return 1
    print(f"{len(chunks)} chunks ready")
    if not args.embed:
        return 0

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or not api_key.strip():
        print("Configure GEMINI_API_KEY in apps/backend/.env.", file=sys.stderr)
        return 1
    if args.output is not None:
        try:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            if args.output.is_dir():
                raise IsADirectoryError
        except OSError:
            print("Cannot prepare the embedding output path.", file=sys.stderr)
            return 1
    try:
        with httpx.Client(timeout=10.0) as http:
            vectors = GeminiEmbedder(http, api_key.strip()).embed(chunks)
    except EmbeddingError as error:
        print(error, file=sys.stderr)
        return 1
    if args.output is not None:
        try:
            _write_embeddings(args.output, chunks, vectors, args.collection_version)
        except (OSError, ValueError):
            print("Cannot write the embedding output file.", file=sys.stderr)
            return 1
        print(f"Saved {len(vectors)} embeddings to {args.output.resolve()}")
    else:
        for chunk, vector in zip(chunks, vectors, strict=True):
            print(f"[{chunk.metadata['chunk_id']}] first 5 values: {vector[:5]}")
    print(f"Created {len(vectors)} embeddings with {VECTOR_SIZE} dimensions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
