from pydantic import BaseModel, ConfigDict

from src.agentic.tools.list_user_trips.contract import GetUserTripDetailInput, UserTripDetail


class GetUserTripDetailOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: str = "ok"
    trip: UserTripDetail


__all__ = ["GetUserTripDetailInput", "GetUserTripDetailOutput", "UserTripDetail"]
