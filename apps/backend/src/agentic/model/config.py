# Đọc và kiểm tra cấu hình provider/model agent từ biến môi trường backend.
from dataclasses import dataclass, field

from src.core.setting import (
    AGENT_API_KEY,
    AGENT_CONTEXT_WINDOW_TOKENS,
    AGENT_MAX_OUTPUT_TOKENS,
    AGENT_MAX_RETRIES,
    AGENT_MODEL,
    AGENT_MODEL_PROVIDER,
    AGENT_TEMPERATURE,
    AGENT_TIMEOUT_MS,
    SUPPORTED_PROVIDERS,
)


@dataclass(frozen=True)
class AgentModelConfig:
    provider: str
    model: str
    api_key: str = field(repr=False)
    timeout_ms: int
    max_retries: int
    temperature: float
    max_output_tokens: int
    # None until AGENT_CONTEXT_WINDOW_TOKENS is set; required only by context compaction.
    context_window_tokens: int | None = None


def get_agent_model_config() -> AgentModelConfig:
    provider = AGENT_MODEL_PROVIDER.strip().lower()
    model = AGENT_MODEL.strip()
    api_key = AGENT_API_KEY.strip()

    if provider not in SUPPORTED_PROVIDERS:
        supported = ", ".join(sorted(SUPPORTED_PROVIDERS))
        raise ValueError(f"AGENT_MODEL_PROVIDER must be one of: {supported}")
    if not model:
        raise ValueError("AGENT_MODEL must not be blank")
    if not api_key:
        raise ValueError("AGENT_API_KEY is required")
    if AGENT_TIMEOUT_MS <= 0:
        raise ValueError("AGENT_TIMEOUT_MS must be positive")
    if AGENT_MAX_RETRIES not in {0, 1}:
        raise ValueError("AGENT_MAX_RETRIES must be 0 or 1")
    if not 0 <= AGENT_TEMPERATURE <= 2:
        raise ValueError("AGENT_TEMPERATURE must be between 0 and 2")
    if AGENT_MAX_OUTPUT_TOKENS <= 0:
        raise ValueError("AGENT_MAX_OUTPUT_TOKENS must be positive")

    return AgentModelConfig(
        provider=provider,
        model=model,
        api_key=api_key,
        timeout_ms=AGENT_TIMEOUT_MS,
        max_retries=AGENT_MAX_RETRIES,
        temperature=AGENT_TEMPERATURE,
        max_output_tokens=AGENT_MAX_OUTPUT_TOKENS,
        context_window_tokens=AGENT_CONTEXT_WINDOW_TOKENS,
    )


## Kết quả: đổi provider/model/key chỉ cần sửa .env; API key không xuất hiện trong repr hoặc log.
