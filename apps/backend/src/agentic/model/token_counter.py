# Đếm token input trước khi gọi model: tokenizer của provider khi LangChain hỗ trợ, nếu không thì ước lượng bảo thủ.
import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.messages.utils import count_tokens_approximately

TokenSource = Literal["provider", "estimated"]

# Provider có get_num_tokens_from_messages riêng trong LangChain; provider khác rơi về
# tokenizer GPT-2 của transformers (không có trong uv.lock) nên đi thẳng nhánh ước lượng.
PROVIDER_TOKEN_COUNTING = frozenset({"openai", "anthropic"})
# Bảo thủ vì input người dùng/RAG vẫn có tiếng Việt: ước lượng dư chỉ làm compact sớm, không tràn window.
ESTIMATED_CHARS_PER_TOKEN = 2.5
TOKEN_COUNT_TIMEOUT_SECONDS = 5.0


@dataclass(frozen=True, slots=True)
class TokenCount:
    tokens: int
    source: TokenSource


class TokenCounter(Protocol):
    async def count(self, messages: Sequence[BaseMessage]) -> TokenCount: ...


class LangChainTokenCounter:
    def __init__(self, chat: BaseChatModel, *, provider: str) -> None:
        self._chat = chat
        self._provider = provider

    async def count(self, messages: Sequence[BaseMessage]) -> TokenCount:
        message_list = list(messages)
        if self._provider in PROVIDER_TOKEN_COUNTING:
            try:
                async with asyncio.timeout(TOKEN_COUNT_TIMEOUT_SECONDS):
                    tokens = await asyncio.to_thread(
                        self._chat.get_num_tokens_from_messages, message_list
                    )
                return TokenCount(tokens=tokens, source="provider")
            except Exception:
                # Bộ đếm của provider lỗi (mạng, thiếu encoding, timeout): dùng ước lượng.
                return _estimate(message_list)
        return _estimate(message_list)


def _estimate(messages: list[BaseMessage]) -> TokenCount:
    tokens = count_tokens_approximately(messages, chars_per_token=ESTIMATED_CHARS_PER_TOKEN)
    return TokenCount(tokens=tokens, source="estimated")


## Kết quả: luôn có một số token để quyết định compaction, kèm nguồn (provider/estimated) để ghi trace.
