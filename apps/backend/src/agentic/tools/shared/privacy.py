import re

PII_PATTERNS = (
    re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE),
    re.compile(r"(?<!\d)(?:\+?84|0)(?:[ .-]?\d){9}(?!\d)"),
    re.compile(r"(?<!\d)\d{9}(?:\d{3})?(?!\d)"),
    re.compile(r"(?<!\d)[+-]?\d{1,2}\.\d{4,}\s*,\s*[+-]?\d{1,3}\.\d{4,}(?!\d)"),
)


def redact_common_identifiers(message: str) -> str:
    for pattern in PII_PATTERNS:
        message = pattern.sub("[REDACTED]", message)
    return message
