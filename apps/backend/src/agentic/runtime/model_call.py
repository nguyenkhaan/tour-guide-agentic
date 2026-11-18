# Gọi structured model của runtime, validate output và ghi một model_call trace không chứa prompt.
from collections.abc import Sequence
from dataclasses import dataclass
from time import perf_counter
from typing import Generic

from langchain_core.messages import BaseMessage
from langchain_core.messages.utils import count_tokens_approximately

from src.agentic.model.contract import Output
from src.agentic.model.structured_output import (
    StructuredOutputError,
    parse_structured_output,
    provider_metadata,
    usage_metadata,
)
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.runtime.errors import map_model_error

MODEL_CONFIG_VERSION = "1.0.0"


@dataclass(frozen=True, slots=True)
class StructuredModelCall(Generic[Output]):
    output: Output
    usage: dict[str, object]


async def invoke_structured_model(
    runtime: AgentRuntime,
    schema: type[Output],
    messages: Sequence[BaseMessage],
    *,
    node: str,
    operation: str = "generate",
) -> StructuredModelCall[Output]:
    started = perf_counter()
    metadata: dict[str, object] = {
        "provider": runtime.model_provider,
        "model": runtime.model_name,
        "model_config_version": MODEL_CONFIG_VERSION,
        "operation": operation,
        "prompt_chars": sum(len(str(message.content)) for message in messages),
        "prompt_tokens": count_tokens_approximately(list(messages), chars_per_token=2.5),
        "prompt_token_source": "estimated",
    }
    limits = getattr(runtime.model, "call_limits", None)
    if callable(limits):
        metadata.update(limits())
    try:
        raw_result = await runtime.model.structured(schema).ainvoke(list(messages))
        output = parse_structured_output(raw_result, schema)
    except Exception as error:
        safe_error = map_model_error(error)
        await runtime.trace.record(
            node=node,
            event_type="model_call",
            started=started,
            status="error",
            metadata={
                **metadata,
                "code": safe_error.code,
                "retryable": safe_error.retryable,
                "token_source": "unavailable",
                "rule": error.reason if isinstance(error, StructuredOutputError) else None,
            },
        )
        raise safe_error from None
    usage = usage_metadata(raw_result)
    await runtime.trace.record(
        node=node,
        event_type="model_call",
        started=started,
        status="success",
        metadata={**metadata, **usage, **provider_metadata(raw_result, runtime.model_provider)},
    )
    return StructuredModelCall(output=output, usage=usage)


## Kết quả: trả output đã kiểm schema và usage; lỗi provider thành ToolError an toàn, luôn có model_call trace.
