# Tính prompt budget hiệu dụng, ngưỡng compaction và phần chừa output theo D-13.
from dataclasses import dataclass

from src.agentic.model.config import AgentModelConfig

EFFECTIVE_PROMPT_BUDGET_CAP = 12_000  # Trần token cho toàn bộ input của một lần gọi model.
PROMPT_BUDGET_PERCENT = 60  # Phần context window dành cho input (D-13).
COMPACTION_TRIGGER_PERCENT = 75  # Input vượt 75% budget thì compact trước khi gọi model (D-13).
MIN_OUTPUT_RESERVE_TOKENS = 2_000  # Luôn chừa ít nhất chừng này token cho output (D-13).


@dataclass(frozen=True, slots=True)
class ContextBudget:
    context_window_tokens: int
    effective_prompt_budget: int
    compaction_threshold: int
    output_reserve_tokens: int

    def must_compact(self, input_tokens: int) -> bool:
        return input_tokens > self.compaction_threshold

    def fits_after_compaction(self, input_tokens: int) -> bool:
        return input_tokens <= self.effective_prompt_budget


def build_context_budget(config: AgentModelConfig) -> ContextBudget:
    window = config.context_window_tokens
    if window is None:
        raise ValueError("AGENT_CONTEXT_WINDOW_TOKENS is required for context compaction")

    # Chia nguyên thay cho floor(window * 0.60): tránh sai số dấu phẩy động lệch 1 token.
    effective_budget = min(EFFECTIVE_PROMPT_BUDGET_CAP, window * PROMPT_BUDGET_PERCENT // 100)
    output_reserve = max(MIN_OUTPUT_RESERVE_TOKENS, config.max_output_tokens)
    if effective_budget + output_reserve > window:
        raise ValueError(
            "AGENT_CONTEXT_WINDOW_TOKENS is too small to keep the prompt budget "
            "and the output reserve"
        )

    return ContextBudget(
        context_window_tokens=window,
        effective_prompt_budget=effective_budget,
        compaction_threshold=effective_budget * COMPACTION_TRIGGER_PERCENT // 100,
        output_reserve_tokens=output_reserve,
    )


## Kết quả: mọi node dùng cùng một công thức D-13; cấu hình thiếu hoặc quá nhỏ báo lỗi nêu đúng tên biến.
