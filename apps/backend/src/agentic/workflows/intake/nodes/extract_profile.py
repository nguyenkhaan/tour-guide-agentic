# Che PII trong lời người dùng và gọi structured generator để trích trip profile, có giới hạn sửa schema.
import re

from src.agentic.state.intake import IntakeState
from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.intake.contract import (
    IntakeResult,
    TripProfileGenerator,
    TripProfilePromptInput,
)

MAX_SCHEMA_REPAIRS = 2
REPAIR_INSTRUCTION = (
    "Your previous response was invalid. Return only JSON that conforms to the schema."
)

PII_PATTERNS = (
    re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE),
    re.compile(r"(?<!\d)(?:\+?84|0)(?:[ .-]?\d){9}(?!\d)"),
    re.compile(r"(?<!\d)\d{9}(?:\d{3})?(?!\d)"),
    re.compile(r"(?<!\d)[+-]?\d{1,2}\.\d{4,}\s*,\s*[+-]?\d{1,3}\.\d{4,}(?!\d)"),
)


def redact_intake_message(message: str) -> str:
    redacted_message = message
    for pattern in PII_PATTERNS:
        redacted_message = pattern.sub("[REDACTED]", redacted_message)
    return redacted_message


def create_extract_profile_node(generator: TripProfileGenerator):
    async def extract_profile(state: IntakeState) -> dict[str, object]:
        repair_instruction = REPAIR_INSTRUCTION if state["repair_attempts"] else None
        try:
            result = await generator.generate_trip_profile(
                TripProfilePromptInput(
                    redacted_user_message=state["redacted_message"],
                    repair_instruction=repair_instruction,
                )
            )
            return {"extraction": result.output}
        except ToolError as error:
            if error.code == "invalid_data":
                return {"error": error, "repair_attempts": state["repair_attempts"] + 1}
            return {"result": IntakeResult(profile=None, error=error)}

    return extract_profile


## Kết quả: node trả extraction hợp lệ, tăng số lần sửa schema hoặc kết thúc bằng lỗi an toàn.
