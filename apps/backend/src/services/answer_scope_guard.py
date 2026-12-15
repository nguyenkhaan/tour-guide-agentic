"""Deterministic output guard: a travel assistant never ships code, whatever the model decided.

Scope is classified by the model; this check runs on the final answer so a misclassified turn
("Viết Python tìm khách sạn rẻ nhất") cannot leak a script to the user.
"""

import re
from typing import Literal

_FENCE = re.compile(r"```")
_CODE_LINE = re.compile(
    r"^\s*(?:"
    r"(?:def|class|import|return|elif|except|async\s+def)\b"
    r"|from\s+\S+\s+import\b"
    r"|for\s+\w+\s+in\b|while\s.+:\s*$|if\s.+:\s*$"
    r"|(?:print|console\.log|System\.out\.println)\s*\("
    r"|(?:function|const|let|var)\s+\w+"
    r"|(?:SELECT|INSERT|UPDATE|DELETE)\s.+\b(?:FROM|INTO|SET|WHERE)\b"
    r"|#include\b|public\s+(?:static|class)\b"
    r"|[A-Za-z_]\w*(?:\[[^\]]*\])?\s*(?:=|\+=|-=)\s*(?:[\[{(\"']|\w+\()"
    r"|[\]})];?\s*$"
    r")",
    re.MULTILINE,
)
_MIN_CODE_LINES = 2

OUT_OF_SCOPE_CODE_ANSWER: dict[Literal["vi", "en"], str] = {
    "vi": (
        "Mình chỉ hỗ trợ các câu hỏi về du lịch nên không viết code hay script. "
        "Bạn có thể hỏi mình về điểm đến, chỗ ở, lịch trình hoặc kinh nghiệm du lịch nhé."
    ),
    "en": (
        "I only help with travel questions, so I can't write code or scripts. "
        "Ask me about destinations, places to stay, itineraries or travel tips instead."
    ),
}


def contains_code(answer: str | None) -> bool:
    """True when the answer carries a code block or several lines of program syntax."""
    if not answer:
        return False
    if _FENCE.search(answer):
        return True
    return len(_CODE_LINE.findall(answer)) >= _MIN_CODE_LINES
