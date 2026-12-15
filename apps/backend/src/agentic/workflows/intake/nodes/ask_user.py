# Dừng graph bằng LangGraph interrupt khi route=ask_user, rồi nối câu trả lời vào message và trích lại.
from langgraph.types import interrupt

from src.agentic.state.intake import IntakeState
from src.agentic.workflows.intake.nodes.extract_profile import redact_intake_message

MAX_CLARIFY_ROUNDS = (
    3  # shortcut: giới hạn cứng chống vòng hỏi vô hạn, nâng khi có yêu cầu UX khác.
)


def create_ask_user_node(*, enabled: bool):
    async def ask_user(state: IntakeState) -> dict[str, object]:
        result = state.get("result")
        rounds = state.get("clarify_rounds", 0)
        if not enabled or result is None or not result.questions or rounds >= MAX_CLARIFY_ROUNDS:
            return {"resumed": False}
        answer = interrupt({"questions": [q.model_dump(mode="json") for q in result.questions]})
        return {
            "redacted_message": f"{state['redacted_message']}\n{redact_intake_message(str(answer))}",
            "result": None,
            "extraction": None,
            "error": None,
            "repair_attempts": 0,
            "clarify_rounds": rounds + 1,
            "resumed": True,
        }

    return ask_user


## Kết quả: không có checkpointer thì node không làm gì; có checkpointer thì ask_user dừng chờ người dùng và resume trích lại.
