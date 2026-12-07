# Che PII trong lời người dùng và gọi structured generator để trích trip profile, có giới hạn sửa schema.
from src.agentic.state.intake import IntakeState
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.privacy import redact_common_identifiers
from src.agentic.workflows.intake.contract import (
    IntakeResult,
    TripProfileGenerator,
    TripProfilePromptInput,
)

MAX_SCHEMA_REPAIRS = 2
REPAIR_INSTRUCTION = (
    "Your previous response was invalid. Return only JSON that conforms to the schema."
)


def redact_intake_message(message: str) -> str:
    return redact_common_identifiers(message)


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
