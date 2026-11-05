from datetime import datetime

from pydantic import BaseModel


class ErrorEnvelope(BaseModel):
    path: str
    timestamp: datetime
    detail: str
