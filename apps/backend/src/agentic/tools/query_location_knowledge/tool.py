from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Literal
from uuid import UUID

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.skills.runner import SkillRunner
from src.agentic.tools.create_itinerary.tool import (
    resolve_scoped_destination,
    scoped_chatbot_context,
    scoped_skill_runner,
)
from src.agentic.tools.query_location_knowledge.contract import (
    LocationCitationSummary,
    QueryLocationKnowledgeChatbotInput,
    QueryLocationKnowledgeInput,
    QueryLocationKnowledgeOutput,
)
from src.agentic.tools.retrieve_knowledge.tool import public_query
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.poi_catalog import require_poi
from src.modules.narration.narration_dto import NarrationResponse
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_profile_dto import TripLanguage

if TYPE_CHECKING:
    from src.agentic.workflows.narration.graph import NarrationGraph

NAME = "query_location_knowledge"
LocationKnowledgeRunner = Callable[
    [AuthenticatedRunContext, str, str | None, TripLanguage, Literal["short", "detailed"]],
    Awaitable[NarrationResponse],
]


class QueryLocationKnowledgeTool:
    def __init__(
        self,
        destinations: DestinationRegistry,
        *,
        runner: LocationKnowledgeRunner | None = None,
        graph: NarrationGraph | None = None,
        skills: SkillRunner | None = None,
    ) -> None:
        self._destinations = destinations
        self._runner = runner
        self._graph = graph
        self._skills = skills

    async def execute(
        self,
        context: AuthenticatedRunContext,
        arguments: QueryLocationKnowledgeInput | QueryLocationKnowledgeChatbotInput,
    ) -> QueryLocationKnowledgeOutput:
        if context.actor != "chatbot":
            raise ToolError("permission_denied", NAME)
        destination = resolve_scoped_destination(
            context,
            getattr(arguments, "destination_id", None),
            self._destinations,
            NAME,
        )
        call_context = scoped_chatbot_context(context, destination, NAME)
        skills = scoped_skill_runner(self._skills, call_context, NAME)
        if self._graph is not None and self._runner is None and self._graph.context != call_context:
            raise ToolError("permission_denied", NAME)
        poi_id = arguments.poi_id
        if poi_id is not None:
            if not poi_id.startswith(destination + ":poi:"):
                raise ToolError("permission_denied", NAME)
            try:
                require_poi(self._destinations, destination, poi_id)
            except ToolError as error:
                raise ToolError(error.code, NAME) from None
        question = public_query(arguments.question)

        async def narrate(_: UUID | None) -> NarrationResponse:
            if self._runner is not None:
                return await self._runner(
                    call_context, question, poi_id, arguments.language, arguments.mode
                )
            if self._graph is not None:
                return await self._graph.run(question, poi_id, arguments.language, arguments.mode)
            raise ToolError("unavailable", NAME)

        try:
            if skills is None:
                response = await narrate(None)
            else:
                skill = await skills.require("location-qa", node=NAME)
                response = await skills.run(skill, narrate, node=NAME)
        except ToolError as error:
            if error.code != "unavailable":
                raise
            answer = (
                "Hiện chưa thể trả lời."
                if arguments.language == "vi"
                else "Location knowledge is currently unavailable."
            )
            return QueryLocationKnowledgeOutput(
                status="unavailable",
                destination_id=destination,
                poi_id=poi_id,
                language=arguments.language,
                mode=arguments.mode,
                answer=answer,
                warnings=("knowledge_unavailable",),
                grounding_status="unverified",
            )
        if response.destination_id != destination:
            raise ToolError("invalid_data", NAME)

        citations: tuple[LocationCitationSummary, ...] = ()
        warnings: tuple[str, ...] = ()
        grounding = "unverified"
        status: Literal["answered", "insufficient_evidence", "unavailable"]
        if (
            response.status == "completed"
            and not response.insufficient_evidence
            and response.answer
            and response.citations
        ):
            status, answer, grounding = "answered", response.answer, "grounded"
            citations = tuple(
                LocationCitationSummary(
                    chunk_id=citation.chunk_id,
                    doc_id=citation.doc_id,
                    section=citation.section,
                    quote=citation.quote,
                    source_url=str(citation.source_url) if citation.source_url else None,
                )
                for citation in response.citations
            )
        elif response.status in {"provider_unavailable", "generation_failed"}:
            status, warnings = "unavailable", ("knowledge_unavailable",)
            answer = (
                "Hiện chưa thể trả lời."
                if arguments.language == "vi"
                else "Location knowledge is currently unavailable."
            )
        else:
            status, warnings = "insufficient_evidence", ("insufficient_evidence",)
            answer = (
                "Chưa đủ nguồn để xác minh thông tin này."
                if arguments.language == "vi"
                else "The available sources do not verify this information."
            )
        return QueryLocationKnowledgeOutput(
            status=status,
            destination_id=destination,
            poi_id=poi_id,
            language=arguments.language,
            mode=arguments.mode,
            answer=answer,
            citations=citations,
            warnings=warnings,
            grounding_status=grounding,
        )
