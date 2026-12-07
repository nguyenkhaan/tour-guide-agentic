import re
from collections.abc import Sequence

PII_PATTERNS = (
    re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE),
    re.compile(r"(?<!\d)(?:\+?84|0)(?:[ .-]?\d){9}(?!\d)"),
    re.compile(r"(?<!\d)\d{9}(?:\d{3})?(?!\d)"),
    re.compile(r"(?<!\d)[+-]?\d{1,2}\.\d{4,}\s*,\s*[+-]?\d{1,3}\.\d{4,}(?!\d)"),
)

REPLAN_INTENT_PATTERNS = (
    (
        "arrival at accommodation before sightseeing",
        re.compile(
            r"(?:gửi\s+(?:đồ|hành\s+lý)|luggage\s+drop|check.?in|nhận\s+phòng)", re.IGNORECASE
        ),
    ),
    (
        "return to accommodation at end of day",
        re.compile(
            r"(?:quay\s+về\s+khách\s+sạn|về\s+chỗ\s+nghỉ|return\s+to\s+(?:hotel|accommodation))",
            re.IGNORECASE,
        ),
    ),
    ("final day checkout", re.compile(r"(?:check.?out|trả\s+phòng)", re.IGNORECASE)),
    ("indoor", re.compile(r"\b(?:indoor|inside|trong\s+nhà)\b", re.IGNORECASE)),
    ("outdoor", re.compile(r"\b(?:outdoor|outside|ngoài\s+trời)\b", re.IGNORECASE)),
    (
        "reduce travel",
        re.compile(
            r"(?:\b(?:reduce|less|minimi[sz]e|shorter)\s+(?:travel|walking|driving|transit)\b|"
            r"\b(?:giảm|ít|hạn chế)\s+(?:di\s+chuyển|đi\s+bộ)\b|"
            r"\b(?:nearby|close\s+together)\b|\bgần\s+nhau\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "budget",
        re.compile(
            r"\b(?:budget|cheap|low[- ]cost|affordable|ngân\s+sách|rẻ|tiết\s+kiệm)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "relaxed pace",
        re.compile(r"\b(?:relaxed|leisurely|slow|thong\s+thả|chậm)\b", re.IGNORECASE),
    ),
    (
        "packed pace",
        re.compile(
            r"\b(?:packed|busy|fast)\s*(?:pace|schedule|itinerary)?\b|\blịch\s+dày\b|\bđi\s+nhanh\b",
            re.IGNORECASE,
        ),
    ),
    (
        "family friendly",
        re.compile(
            r"\b(?:family(?:[- ]friendly)?|children|kids|gia\s+đình|trẻ\s+em)\b", re.IGNORECASE
        ),
    ),
)

REPLAN_NEGATION_PATTERN = re.compile(
    r"\b(?:avoid|no|not|never|without|don't|do\s+not|không|ko|đừng|tránh|né)\b",
    re.IGNORECASE,
)

REPLAN_PREFERENCE_LABELS = {
    "weather_rain": "weather: rain",
    "weather_wind": "weather: wind",
    "weather_sunny": "weather: sunny",
    "indoor": "indoor",
    "outdoor": "outdoor",
    "relaxed": "relaxed pace",
    "packed": "packed pace",
    "reduce_travel": "reduce travel",
}
REPLAN_PREFERENCE_GROUPS = (
    frozenset({"weather: rain", "weather: wind", "weather: sunny"}),
    frozenset({"indoor", "outdoor"}),
    frozenset({"relaxed pace", "packed pace"}),
)


def redact_common_identifiers(message: str) -> str:
    for pattern in PII_PATTERNS:
        message = pattern.sub("[REDACTED]", message)
    return message


def sanitize_replan_preferences(preferences: Sequence[str]) -> list[str]:
    """Map closed request codes to fixed planner labels without forwarding raw text."""

    labels: list[str] = []
    for preference in preferences:
        label = REPLAN_PREFERENCE_LABELS.get(preference)
        if label is not None and label not in labels:
            labels.append(label)
    return labels


def sanitize_replan_feedback(preferences: Sequence[str], instruction: str | None) -> list[str]:
    """Combine typed preferences and sanitized note intents with typed precedence."""

    fixed_labels = sanitize_replan_preferences(preferences)
    if not fixed_labels:
        return [sanitize_replan_instruction(instruction)] if instruction else []

    note_labels: list[str] = []
    if instruction:
        sanitized = sanitize_replan_instruction(instruction)
        prefix = "Apply only these server-approved preferences: "
        if sanitized.startswith(prefix):
            note_labels = [item.strip().rstrip(".") for item in sanitized[len(prefix) :].split(",")]
    for group in REPLAN_PREFERENCE_GROUPS:
        if group.intersection(fixed_labels):
            note_labels = [label for label in note_labels if label not in group]
    combined = [*fixed_labels]
    for label in note_labels:
        if label not in combined:
            combined.append(label)
    return ["Apply only these server-approved preferences: " + ", ".join(combined) + "."]


def sanitize_replan_instruction(message: str) -> str:
    """Convert free text into server-controlled planner intents.

    Replan feedback is sent to an external model provider. Never forward the
    user's original sentence: names, addresses, health details and other
    unrecognized personal text cannot be reliably identified by regex alone.
    Only the small allowlisted intent labels below cross that boundary.
    """

    if REPLAN_NEGATION_PATTERN.search(message):
        return "Apply only verified destination facts and keep the current itinerary structure."
    intents = [label for label, pattern in REPLAN_INTENT_PATTERNS if pattern.search(message)]
    if not intents:
        return "Apply only verified destination facts and keep the current itinerary structure."
    return "Apply only these server-approved preferences: " + ", ".join(intents) + "."
