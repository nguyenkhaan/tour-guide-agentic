# Khởi tạo chat model LangChain theo provider và model được chọn trong môi trường.
import asyncio
from collections.abc import Awaitable, Callable, Sequence
from contextvars import ContextVar
from dataclasses import replace
from time import perf_counter
from typing import Any, cast

from langchain.chat_models import init_chat_model
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import Runnable, RunnableLambda
from langchain_core.tools import BaseTool

from src.agentic.model.config import AgentModelConfig
from src.agentic.model.contract import ChatRunnable, Output, StructuredRunnable
from src.agentic.model.structured_output import StructuredOutputError, strict_json_schema
from src.agentic.model.token_counter import LangChainTokenCounter
from src.agentic.runtime.errors import map_model_error

# Provider hỗ trợ JSON Schema strict dùng json_schema; provider còn lại dùng tool calling mặc định.
STRICT_JSON_SCHEMA_PROVIDERS = frozenset({"openai", "openrouter"})
# ChatOpenRouter nhận timeout theo mili giây; OpenAI/Anthropic nhận theo giây.
MILLISECOND_TIMEOUT_PROVIDERS = frozenset({"openrouter"})
RETRY_DELAY_SECONDS = 1.0

AttemptObserver = Callable[[int, float, Any, BaseException | None], Awaitable[None]]
# Request-local observer keeps the model/fake provider interface unchanged.
model_attempt_observer: ContextVar[AttemptObserver | None] = ContextVar(
    "model_attempt_observer", default=None
)


def with_transient_retry[Input, Result](
    runnable: Runnable[Input, Result],
    *,
    max_retries: int,
    attempt_timeout_seconds: float | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    delay_seconds: float = RETRY_DELAY_SECONDS,
) -> Runnable[Input, Result]:
    """Bound every attempt by a hard timeout and retry only transient provider failures."""
    attempts = max_retries + 1

    async def invoke(value: Input) -> Result:
        observer = model_attempt_observer.get()
        for attempt in range(1, attempts + 1):
            started = perf_counter()
            failure: Exception | asyncio.CancelledError | None = None
            try:
                async with asyncio.timeout(attempt_timeout_seconds):
                    result = await runnable.ainvoke(value)
            except (Exception, asyncio.CancelledError) as error:
                failure = error
            else:
                if observer is not None:
                    await observer(attempt, started, result, None)
                return result
            if observer is not None:
                try:
                    await observer(attempt, started, None, failure)
                except BaseException:
                    if isinstance(failure, asyncio.CancelledError):
                        raise failure
                    raise
            if (
                isinstance(failure, asyncio.CancelledError)
                or attempt >= attempts
                or not map_model_error(failure).retryable
            ):
                raise failure
            await sleep(delay_seconds)
        raise RuntimeError("unreachable")

    return RunnableLambda(invoke, name="transient_retry")


class LangChainModelFactory:
    """Creates the selected provider model without workflow-specific branches."""

    def __init__(self, config: AgentModelConfig) -> None:
        self._config = config

    def call_limits(self) -> dict[str, int]:
        """Public execution limits only; credentials never enter trace metadata."""
        return {
            "timeout_ms": self._config.timeout_ms,
            "retry_limit": self._config.max_retries,
            "output_token_limit": self._config.max_output_tokens,
        }

    def with_minimum_timeout(self, timeout_ms: int) -> "LangChainModelFactory":
        """Copy only the attempt timeout; preserve model, tokens and retry policy."""
        if timeout_ms <= 0:
            raise ValueError("Timeout must be positive")
        return LangChainModelFactory(
            replace(self._config, timeout_ms=max(self._config.timeout_ms, timeout_ms))
        )

    def _timeout_option(self) -> float | int:
        if self._config.provider in MILLISECOND_TIMEOUT_PROVIDERS:
            return self._config.timeout_ms
        return self._config.timeout_ms / 1000

    def _chat_model(self) -> BaseChatModel:
        chat = cast(
            BaseChatModel,
            init_chat_model(
                model=self._config.model,
                model_provider=self._config.provider,
                api_key=self._config.api_key,
                temperature=self._config.temperature,
                max_tokens=self._config.max_output_tokens,
                timeout=self._timeout_option(),
                # Retry duy nhất nằm ở with_transient_retry để tổng số lần gọi không vượt quá hai.
                max_retries=0,
            ),
        )
        self._disable_sdk_retries(chat)
        return chat

    def _disable_sdk_retries(self, chat: BaseChatModel) -> None:
        # Với max_retries=0, SDK OpenRouter vẫn dùng retry mặc định (backoff tới 1 giờ).
        if self._config.provider != "openrouter":
            return
        from openrouter.utils import BackoffStrategy, RetryConfig

        client = getattr(chat, "client", None)
        configuration = getattr(client, "sdk_configuration", None)
        if configuration is None:
            raise RuntimeError("OpenRouter client does not expose its SDK configuration")
        configuration.retry_config = RetryConfig("none", BackoffStrategy(0, 0, 1.0, 0), False)

    def structured(self, schema: type[Output]) -> StructuredRunnable:
        chat = self._chat_model()
        options: dict[str, Any] = {"include_raw": True}
        target: type[Output] | dict[str, Any] = schema
        if self._config.provider in STRICT_JSON_SCHEMA_PROVIDERS:
            # Strict mode rejects Pydantic defaults/optional keys; parse_structured_output
            # validates the returned dict against the Pydantic schema afterwards.
            target = strict_json_schema(schema)
            options.update(method="json_schema", strict=True)
        runnable = chat.with_structured_output(target, **options)
        return with_transient_retry(
            runnable,
            max_retries=self._config.max_retries,
            attempt_timeout_seconds=self._config.timeout_ms / 1000,
        )

    def chat(self) -> ChatRunnable:
        return with_transient_retry(
            self._chat_model(),
            max_retries=self._config.max_retries,
            attempt_timeout_seconds=self._config.timeout_ms / 1000,
        )

    def token_counter(self) -> LangChainTokenCounter:
        """Count prompt tokens with the same chat model and provider that will answer."""
        return LangChainTokenCounter(self._chat_model(), provider=self._config.provider)

    def bind_tools(
        self, tools: Sequence[BaseTool | dict[str, Any]], *, tool_choice: str | None = None
    ) -> Runnable[Any, AIMessage]:
        chat = self._chat_model()
        bound = (
            chat.bind_tools(tools)
            if tool_choice is None
            else chat.bind_tools(tools, tool_choice=tool_choice)
        )

        async def invoke(value: Any) -> AIMessage:
            message = await bound.ainvoke(value)
            if not isinstance(message, AIMessage):
                raise StructuredOutputError("tool_message_shape_error")
            return message

        return with_transient_retry(
            RunnableLambda(invoke),
            max_retries=self._config.max_retries,
            attempt_timeout_seconds=self._config.timeout_ms / 1000,
        )


## Kết quả: mỗi lần gọi model dừng đúng AGENT_TIMEOUT_MS, SDK không tự retry, tổng số lần gọi tối đa hai.
