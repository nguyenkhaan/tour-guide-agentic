import argparse
import asyncio
import os
import sys
from pathlib import Path

import httpx
from pydantic import ValidationError

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from src.agentic.tools.retrieve_knowledge.contract import RetrieveKnowledgeRequest
from src.agentic.tools.retrieve_knowledge.tool import RetrieveKnowledgeTool
from src.agentic.tools.shared.contract import ToolError
from src.core.qdrant import get_qdrant_client
from src.core.setting import get_settings
from src.services.destination_registry import DestinationRegistry
from src.services.rag_embedding import GeminiEmbedder


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", required=True)
    parser.add_argument("--poi")
    parser.add_argument("--query", required=True)
    args = parser.parse_args()
    settings = get_settings()
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key or not settings.qdrant_url or not settings.qdrant_api_key:
        print("Configure GEMINI_API_KEY, QDRANT_URL and QDRANT_API_KEY.", file=sys.stderr)
        return 1

    client = None
    try:
        request = RetrieveKnowledgeRequest(
            destination_id=args.destination, query=args.query, poi_id=args.poi
        )
        client = get_qdrant_client(settings)
        with httpx.Client(timeout=10) as http:
            tool = RetrieveKnowledgeTool(
                DestinationRegistry(),
                GeminiEmbedder(http, key).embed_query,
                client,
                collection_name=settings.qdrant_collection_name,
                collection_version=settings.qdrant_collection_version,
            )
            result = asyncio.run(tool(request))
        print(result.model_dump_json(indent=2, ensure_ascii=not sys.stdout.isatty()))
        return 0
    except ToolError as error:
        print(f"{error.source}: {error.code}; retryable={error.retryable}", file=sys.stderr)
    except (ValidationError, ValueError, OSError):
        print("Invalid retrieval arguments or configuration.", file=sys.stderr)
    finally:
        if client is not None:
            client.close()
    return 1


if __name__ == "__main__":
    sys.exit(main())
