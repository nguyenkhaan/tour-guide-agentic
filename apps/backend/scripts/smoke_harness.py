# Chạy thử harness LangGraph với model/tool thật cho từng destination và in trace đã lọc theo thứ tự.
import argparse
import asyncio
import json
import logging
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from src.agentic.model.config import get_agent_model_config  # noqa: E402
from src.agentic.model.factory import LangChainModelFactory  # noqa: E402
from src.agentic.runtime.context import AuthenticatedRunContext  # noqa: E402
from src.agentic.runtime.dependencies import AgentRuntime  # noqa: E402
from src.agentic.tools.shared.contract import ToolError  # noqa: E402
from src.agentic.trace.event_recorder import TraceRecorder  # noqa: E402
from src.agentic.trace.events import TraceEvent  # noqa: E402
from src.agentic.workflows.harness.graph import (  # noqa: E402
    build_harness_workflow,
    get_harness_resources,
)
from src.services.destination_registry import DestinationRegistry  # noqa: E402

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("harness_smoke")

EXPECTED_ORDER = ["skill_call", "tool_call", "tool_call", "model_call"]


async def run_destination(destination_id: str, forecast_date: str) -> bool:
    config = get_agent_model_config()
    context = AuthenticatedRunContext(
        user_id="smoke-user",
        trip_id=uuid4(),
        destination_id=destination_id,
    )
    events: list[TraceEvent] = []

    async def memory_sink(event: TraceEvent) -> None:
        events.append(event)

    runtime = AgentRuntime(
        context=context,
        model=LangChainModelFactory(config),
        trace=TraceRecorder(context, memory_sink),
        model_provider=config.provider,
        model_name=config.model,
    )
    resources = get_harness_resources()
    workflow = build_harness_workflow(runtime, resources.tools, resources.skills)

    error: ToolError | None = None
    result = None
    try:
        result = await workflow.run(datetime.fromisoformat(forecast_date).date())
    except ToolError as caught:
        error = caught

    ordered = sorted(events, key=lambda event: event.timestamp)
    order = [event.event_type for event in ordered]
    passed = error is None and order == EXPECTED_ORDER
    print(
        json.dumps(
            {
                "destination_id": destination_id,
                "run_id": str(context.run_id),
                "provider": config.provider,
                "model": config.model,
                "status": "pass" if passed else "fail",
                "error": error.as_dict() if error else None,
                "result": result.model_dump(mode="json") if result else None,
                "trace": [
                    {
                        "event_type": event.event_type,
                        "node": event.node,
                        **event.payload.model_dump(
                            mode="json",
                            exclude_none=True,
                            include={
                                "status",
                                "code",
                                "tool_name",
                                "skill_name",
                                "data_status",
                                "input_tokens",
                                "output_tokens",
                                "token_source",
                            },
                        ),
                    }
                    for event in ordered
                ],
            },
            ensure_ascii=False,
        )
    )
    return passed


async def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the P1 harness against the configured model and real tools."
    )
    parser.add_argument(
        "--destination",
        action="append",
        help="destination_id to run; defaults to every enabled destination",
    )
    parser.add_argument(
        "--date",
        default=(datetime.now(UTC) + timedelta(days=1)).date().isoformat(),
        help="forecast date (YYYY-MM-DD) inside the Open-Meteo horizon",
    )
    args = parser.parse_args()
    destinations = args.destination or [
        item.destination_id for item in DestinationRegistry().catalog()
    ]
    try:
        get_agent_model_config()
    except ValueError as error:
        logger.error("Agent model configuration is invalid: %s", error)
        return 2
    results = [await run_destination(item, args.date) for item in destinations]
    return 0 if results and all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
