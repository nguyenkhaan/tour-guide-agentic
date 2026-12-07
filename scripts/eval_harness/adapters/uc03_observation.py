"""Read-only observation of the production graph, used only by the eval process."""

from typing import Any, cast

from pydantic import ValidationError

from src.agentic.tools.retrieve_knowledge.contract import KnowledgeHit, RetrieveKnowledgeOutput
from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.narration.graph import NarrationGraph, NarrationState


class ObservedRetriever:
    def __init__(self, original: Any, records: list[dict[str, Any]]) -> None:
        self.original = original
        self.records = records

    async def ainvoke(self, arguments: dict[str, Any]) -> Any:
        record: dict[str, Any] = {"poi_id": arguments.get("poi_id"), "hits": []}
        self.records.append(record)
        try:
            output = await self.original.ainvoke(arguments)
        except ToolError as error:
            record.update(
                status="error",
                code=error.code,
                source=error.source
                if error.source
                in {"gemini_embedding", "qdrant", "retrieve_knowledge", "knowledge_reranker"}
                else "tool",
                retryable=error.retryable,
            )
            raise
        try:
            validated = RetrieveKnowledgeOutput.model_validate(output)
        except ValidationError:
            # The production graph owns validation and its resulting status.
            record.update(status="invalid_payload")
            return output
        record.update(
            status=validated.status,
            hits=[hit.model_dump(mode="json") for hit in validated.hits],
        )
        return output


class ObservedNarrationGraph(NarrationGraph):
    """Compile the unchanged nodes with observers registered before compilation.

    Each override delegates exactly once and returns the original result unchanged.
    No gold, extra retrieval, retries or replacement evidence is introduced here.
    """

    def __init__(self, runtime: Any, retrieval: Any, destinations: Any) -> None:
        self.raw_retrievals: list[dict[str, Any]] = []
        self.filtered_retrievals: list[dict[str, Any]] = []
        self.generation_context: list[dict[str, Any]] = []
        super().__init__(
            runtime, cast(Any, ObservedRetriever(retrieval, self.raw_retrievals)), destinations
        )

    async def _retrieve(self, state: NarrationState) -> NarrationState:
        output = await super()._retrieve(state)
        if not state.get("poi_ids"):
            self.filtered_retrievals.append(
                {
                    "poi_id": state.get("poi_id"),
                    "status": output.get("status", "ok"),
                    "hits": [
                        hit.model_dump(mode="json")
                        for hit in output.get("hits", ())
                        if isinstance(hit, KnowledgeHit)
                    ],
                }
            )
        return output

    async def _generate(self, state: NarrationState) -> NarrationState:
        self.generation_context = [
            hit.model_dump(mode="json") for hit in state["hits"] if isinstance(hit, KnowledgeHit)
        ]
        return await super()._generate(state)
