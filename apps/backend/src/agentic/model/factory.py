from typing import cast

from langchain.chat_models import init_chat_model
from langchain_core.language_models.chat_models import BaseChatModel

from src.agentic.model.config import AgentModelConfig
from src.agentic.model.contract import Output, StructuredRunnable


class LangChainModelFactory:
    """Creates the selected provider model without workflow-specific branches."""

    def __init__(self, config: AgentModelConfig) -> None:
        self._config = config

    def _chat_model(self) -> BaseChatModel:
        return cast(
            BaseChatModel,
            init_chat_model(
                model=self._config.model,
                model_provider=self._config.provider,
                api_key=self._config.api_key,
                temperature=self._config.temperature,
                max_tokens=self._config.max_output_tokens,
                timeout=self._config.timeout_ms / 1000,
                max_retries=0,
            ),
        )

    def structured(self, schema: type[Output]) -> StructuredRunnable:
        chat = self._chat_model()

        if self._config.provider in {"openrouter", "openai"}:
            runnable = chat.with_structured_output(
                schema,
                method="json_schema",
                strict=True,
                include_raw=True,
            )
        else:
            runnable = chat.with_structured_output(
                schema,
                include_raw=True,
            )

        return cast(
            StructuredRunnable,
            runnable.with_retry(
                stop_after_attempt=self._config.max_retries + 1,
            ),
        )
