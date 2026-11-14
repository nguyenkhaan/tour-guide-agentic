import argparse
import asyncio
import sys
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.tools.retrieve_knowledge.tool import public_query
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.events import TraceEvent
from src.modules.narration.narration_dependency import NarrationConfigurationError, narration_graph
from src.modules.narration.narration_dto import NarrationRequest
from src.services.destination_registry import DestinationRegistry


async def run(request: NarrationRequest) -> int:
    destinations = DestinationRegistry()
    destinations.get(request.destination_id)
    question = public_query(request.question)
    context = AuthenticatedRunContext(
        user_id="narration-smoke", trip_id=None, destination_id=request.destination_id
    )
    events: list[TraceEvent] = []

    async def record(event: TraceEvent) -> None:
        events.append(event)

    async with AsyncSession() as session:
        runtime = create_agent_runtime(context=context, session=session, trace_sink=record)
        async with narration_graph(runtime, destinations) as graph:
            result = await graph.run(question, request.poi_id, request.language, request.mode)
    print(result.model_dump_json(indent=2, ensure_ascii=not sys.stdout.isatty()))
    for event in events:
        if event.payload.status == "error":
            reason = event.payload.decision or event.payload.code
            print(f"{event.node}: {reason}", file=sys.stderr)
    print(f"Trace events: {len(events)}", file=sys.stderr)
    return int(result.status == "provider_unavailable")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", required=True)
    parser.add_argument("--poi")
    parser.add_argument("--query", required=True)
    parser.add_argument("--language", required=True, choices=["vi", "en"])
    parser.add_argument("--mode", default="short", choices=["short", "detailed"])
    args = parser.parse_args()
    try:
        return asyncio.run(
            run(
                NarrationRequest(
                    destination_id=args.destination,
                    poi_id=args.poi,
                    question=args.query,
                    language=args.language,
                    mode=args.mode,
                )
            )
        )
    except (ValueError, NarrationConfigurationError):
        print("Check narration arguments and backend provider settings.", file=sys.stderr)
    except ToolError as error:
        print(f"{error.source}: {error.code}; retryable={error.retryable}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
