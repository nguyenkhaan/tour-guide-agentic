from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncSession

from src.services.destination_registry import DestinationRegistry
from src.services.skill_registry import SkillRegistry
from src.services.trace import DatabaseTraceSink, RunContext, TraceRecorder
from src.tools.gemini_client import GeminiClient
from src.tools.http_client import ProviderHttpClient
from src.tools.poi_search import PoiSearch
from src.tools.tool_registry import Actor, ToolRegistry
from src.tools.weather_forecast import WeatherForecast
from src.workflows.harness import Harness


@lru_cache(maxsize=1)
def get_harness_resources() -> tuple[
    DestinationRegistry, ToolRegistry, SkillRegistry, GeminiClient
]:
    destinations = DestinationRegistry()
    http = ProviderHttpClient()
    skills = SkillRegistry()
    skills.check_all()
    tools = ToolRegistry(destinations, PoiSearch(destinations), WeatherForecast(destinations, http))
    return destinations, tools, skills, GeminiClient(http)


def create_harness(
    context: RunContext,
    session: AsyncSession,
    authenticated_subject: str,
    actor: Actor = "planner",
) -> Harness:
    destinations, tools, skills, gemini = get_harness_resources()
    destinations.get(context.destination_id)
    trace = TraceRecorder(context, DatabaseTraceSink(session, authenticated_subject))
    return Harness(tools, skills, gemini, trace, actor)
