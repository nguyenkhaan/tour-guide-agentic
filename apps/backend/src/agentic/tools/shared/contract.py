# contract dungf chung
from typing import Literal

from pydantic import BaseModel, ConfigDict

ToolErrorCode = Literal[
    "timeout",
    "unavailable",
    "not_found",
    "invalid_data",
    "permission_denied",
    "conflict",
    "approval_required",
]


class ToolPayload(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
    )


class ToolError(Exception):
    def __init__(
        self,
        code: ToolErrorCode,
        source: str,
        retryable: bool = False,
    ) -> None:
        self.code = code
        self.source = source
        self.retryable = retryable
        super().__init__(code)

    def as_dict(self) -> dict[str, object]:
        return {
            "status": "error",
            "code": self.code,
            "message": "The requested operation could not be completed",
            "retryable": self.retryable,
            "source": self.source,
        }


## Kết quả: cung cấp ToolPayload bất biến và ToolError chuẩn dùng chung cho agentic tools.
