import re

PII_PATTERNS = (
    re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE),
    re.compile(r"(?<!\d)(?:\+?84|0)(?:[ .-]?\d){9}(?!\d)"),
    re.compile(r"(?<!\d)\d{9}(?:\d{3})?(?!\d)"),
    re.compile(r"(?<!\d)[+-]?\d{1,2}\.\d{4,}\s*,\s*[+-]?\d{1,3}\.\d{4,}(?!\d)"),
)

REPLAN_INTENT_PATTERNS = (
    ("indoor", re.compile(r"\b(?:indoor|inside|trong\s+nhà|mưa|rain)\b", re.IGNORECASE)),
    ("outdoor", re.compile(r"\b(?:outdoor|ngoài\s+trời)\b", re.IGNORECASE)),
    (
        "reduce travel",
        re.compile(r"\b(?:travel|di\s+chuyển|route|walking|đi\s+bộ|gần\s+nhau)\b", re.IGNORECASE),
    ),
    (
        "budget",
        re.compile(r"\b(?:budget|ngân\s+sách|cheap|rẻ|tiết\s+kiệm|chi\s+phí)\b", re.IGNORECASE),
    ),
    ("relaxed pace", re.compile(r"\b(?:relaxed|thong\s+thả|chậm|slow)\b", re.IGNORECASE)),
    ("packed pace", re.compile(r"\b(?:packed|nhanh|nhiều\s+điểm|busy)\b", re.IGNORECASE)),
    ("family friendly", re.compile(r"\b(?:family|gia\s+đình|trẻ\s+em|children)\b", re.IGNORECASE)),
)


def redact_common_identifiers(message: str) -> str:
    for pattern in PII_PATTERNS:
        message = pattern.sub("[REDACTED]", message)
    return message


def sanitize_replan_instruction(message: str) -> str:
    """Convert free text into server-controlled planner intents.

    Replan feedback is sent to an external model provider. Never forward the
    user's original sentence: names, addresses, health details and other
    unrecognized personal text cannot be reliably identified by regex alone.
    Only the small allowlisted intent labels below cross that boundary.
    """

    intents = [label for label, pattern in REPLAN_INTENT_PATTERNS if pattern.search(message)]
    if not intents:
        return "Apply only verified destination facts and keep the current itinerary structure."
    return "Apply only these server-approved preferences: " + ", ".join(intents) + "."
