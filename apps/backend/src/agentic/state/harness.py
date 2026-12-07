# Khai báo state serializable tối thiểu cho LangGraph harness, không chứa dependency hoặc raw payload.
from typing import Literal, NotRequired, TypedDict


class HarnessState(TypedDict):
    skill_name: str
    forecast_date: str
    skill_version: NotRequired[str]
    poi_ids: NotRequired[tuple[str, ...]]
    weather_status: NotRequired[Literal["available", "unavailable"]]
    ready_for_validation: NotRequired[bool]


## Kết quả: graph state chỉ giữ skill/date/public POI IDs/weather status/model decision.
