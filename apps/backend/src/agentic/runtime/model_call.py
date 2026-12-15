# Gọi structured model, validate output và ghi model_call cho từng attempt, không chứa prompt.
import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from time import perf_counter
from typing import Any, Generic

from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.messages.utils import count_tokens_approximately
from langchain_core.tools import BaseTool

from src.agentic.model.contract import Output, ToolCallingModelProvider
from src.agentic.model.factory import model_attempt_observer
from src.agentic.model.structured_output import (
    StructuredOutputError,
    parse_structured_output,
    provider_metadata,
    usage_metadata,
)
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.runtime.errors import map_model_error
from src.agentic.tools.shared.contract import ToolError

MODEL_CONFIG_VERSION = "1.0.0"


@dataclass(frozen=True, slots=True)
class StructuredModelCall(Generic[Output]):
    output: Output
    usage: dict[str, object]


@dataclass(frozen=True, slots=True)
class ChatModelCall:
    text: str
    usage: dict[str, object]


def _extract_message_text(message: object) -> str:
    if isinstance(message, AIMessage):
        text = message.text.strip()
        if text:
            return text
    raise ToolError("invalid_data", "model")


def _prompt_metadata(
    runtime: AgentRuntime,
    messages: Sequence[BaseMessage],
    operation: str,
    round_number: int | None = None,
) -> dict[str, object]:
    metadata: dict[str, object] = {
        "provider": runtime.model_provider,
        "model": runtime.model_name,
        "model_config_version": MODEL_CONFIG_VERSION,
        "operation": operation,
        "round": round_number,
        "prompt_chars": sum(len(str(message.content)) for message in messages),
        "prompt_tokens": count_tokens_approximately(list(messages), chars_per_token=2.5),
        "prompt_token_source": "estimated",
    }
    limits = getattr(runtime.model, "call_limits", None)
    if callable(limits):
        metadata.update(limits())
    return metadata


async def invoke_chat_model(
    runtime: AgentRuntime, messages: Sequence[BaseMessage], *, node: str
) -> ChatModelCall:
    started = perf_counter()
    metadata = _prompt_metadata(runtime, messages, "generate")
    recorded = False
    text = ""
    usage: dict[str, object] = {}

    async def record_attempt(
        attempt: int, attempt_started: float, raw_result: object, error: BaseException | None
    ) -> None:
        nonlocal recorded, text, usage
        recorded = True
        usage = usage_metadata(raw_result)
        output_error = None
        if error is None:
            try:
                text = _extract_message_text(raw_result)
            except ToolError as caught:
                output_error = caught
                error = caught
        safe_error = (
            map_model_error(error)
            if isinstance(error, Exception)
            else ToolError("unavailable", "model")
            if error is not None
            else None
        )
        await runtime.trace.record(
            node=node,
            event_type="model_call",
            started=attempt_started,
            status="error" if safe_error else "success",
            metadata={
                **metadata,
                **usage,
                **provider_metadata(raw_result, runtime.model_provider),
                "attempt": attempt,
                "retry_count": attempt - 1,
                "code": safe_error.code if safe_error else None,
                "retryable": safe_error.retryable if safe_error else None,
            },
        )
        if output_error is not None:
            raise output_error

    observer_token = model_attempt_observer.set(record_attempt)
    try:
        result = await runtime.model.chat().ainvoke(list(messages))
        if not recorded:
            await record_attempt(1, started, result, None)
    except (Exception, asyncio.CancelledError) as error:
        if not recorded:
            await record_attempt(1, started, None, error)
        if isinstance(error, asyncio.CancelledError):
            raise
        raise map_model_error(error) from None
    finally:
        model_attempt_observer.reset(observer_token)
    return ChatModelCall(text, usage)


async def invoke_structured_model(
    runtime: AgentRuntime,
    schema: type[Output],
    messages: Sequence[BaseMessage],
    *,
    node: str,
    operation: str = "generate",
    round_number: int | None = None,
) -> StructuredModelCall[Output]:
    started = perf_counter()
    metadata = _prompt_metadata(runtime, messages, operation, round_number)
    recorded = False
    output: Output | None = None
    usage: dict[str, object] = {}

    async def record_attempt(
        attempt: int, attempt_started: float, raw_result: Any, error: BaseException | None
    ) -> None:
        nonlocal recorded, output, usage
        recorded = True
        usage = usage_metadata(raw_result)
        parse_error: Exception | None = None
        if error is None:
            try:
                output = parse_structured_output(raw_result, schema)
            except Exception as caught:
                parse_error = caught
                error = caught
        safe_error = None
        if isinstance(error, Exception):
            safe_error = map_model_error(error)
        elif error is not None:
            safe_error = ToolError("unavailable", "model")
        await runtime.trace.record(
            node=node,
            event_type="model_call",
            started=attempt_started,
            status="error" if error is not None else "success",
            metadata={
                **metadata,
                **usage,
                **provider_metadata(raw_result, runtime.model_provider),
                "attempt": attempt,
                "retry_count": attempt - 1,
                "code": safe_error.code if safe_error else None,
                "retryable": safe_error.retryable if safe_error else None,
                "rule": error.reason if isinstance(error, StructuredOutputError) else None,
            },
        )
        if parse_error is not None:
            raise parse_error

    observer_token = model_attempt_observer.set(record_attempt)
    try:
        raw_result = await runtime.model.structured(schema).ainvoke(list(messages))
        if not recorded:
            await record_attempt(1, started, raw_result, None)
    except (Exception, asyncio.CancelledError) as error:
        if not recorded:
            await record_attempt(1, started, None, error)
        if isinstance(error, asyncio.CancelledError):
            raise
        raise map_model_error(error) from None
    finally:
        model_attempt_observer.reset(observer_token)
    assert output is not None
    return StructuredModelCall(output=output, usage=usage)


@dataclass(frozen=True, slots=True)
class ToolModelCall:
    message: AIMessage
    tool_calls: tuple[dict[str, Any], ...]
    usage: dict[str, object]


async def invoke_tool_calling_model(
    runtime: AgentRuntime,
    tools: Sequence[BaseTool | dict[str, Any]],
    messages: Sequence[BaseMessage],
    *,
    node: str,
    operation: str = "tool_select",
    round_number: int | None = None,
    tool_choice: str | None = None,
) -> ToolModelCall:
    started = perf_counter()
    metadata = _prompt_metadata(runtime, messages, operation, round_number)
    recorded = False
    usage: dict[str, object] = {}

    async def record_attempt(
        attempt: int, attempt_started: float, raw_result: Any, error: BaseException | None
    ) -> None:
        nonlocal recorded, usage
        recorded = True
        wrapped = {"raw": raw_result}
        usage = usage_metadata(wrapped)
        safe_error = (
            map_model_error(error)
            if isinstance(error, Exception)
            else (ToolError("unavailable", "model") if error is not None else None)
        )
        await runtime.trace.record(
            node=node,
            event_type="model_call",
            started=attempt_started,
            status="error" if error is not None else "success",
            metadata={
                **metadata,
                **usage,
                **provider_metadata(wrapped, runtime.model_provider),
                "attempt": attempt,
                "retry_count": attempt - 1,
                "code": safe_error.code if safe_error else None,
                "retryable": safe_error.retryable if safe_error else None,
            },
        )

    observer_token = model_attempt_observer.set(record_attempt)
    try:
        if not isinstance(runtime.model, ToolCallingModelProvider):
            raise ToolError("invalid_data", "model")
        message = await runtime.model.bind_tools(tools, tool_choice=tool_choice).ainvoke(
            list(messages)
        )
        if not isinstance(message, AIMessage):
            raise ToolError("invalid_data", "model")
        if not recorded:
            await record_attempt(1, started, message, None)
    except (Exception, asyncio.CancelledError) as error:
        if not recorded:
            await record_attempt(1, started, None, error)
        if isinstance(error, asyncio.CancelledError):
            raise
        raise map_model_error(error) from None
    finally:
        model_attempt_observer.reset(observer_token)
    return ToolModelCall(message, tuple(dict(call) for call in message.tool_calls), usage)


## Kết quả: trả output đã kiểm schema và usage; lỗi provider thành ToolError an toàn, luôn có model_call trace.
