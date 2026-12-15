import json
from time import perf_counter
from typing import TypedDict
from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.runtime.model_call import invoke_chat_model, invoke_tool_calling_model
from src.agentic.tools.chatbot_bundle import ChatbotCapabilities
from src.agentic.tools.query_location_knowledge.contract import LocationCitationSummary
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.assistant_chat.contract import (
    MAX_TOOL_ROUNDS,
    WRITE_TOOLS,
    AssistantChatResult,
)

NODE = "assistant_chat_respond"
TOOL_NODE = "assistant_chat_tools"


class _State(TypedDict, total=False):
    messages: list[BaseMessage]
    answer: str
    tool_rounds: int
    write_used: bool
    citations: list[LocationCitationSummary]
    created_trip_ids: list[UUID]


def _tool_content(result: object) -> str:
    if isinstance(result, BaseModel):
        return result.model_dump_json()
    return json.dumps({"status": "success"}, ensure_ascii=False)


def _error_content(error: ToolError) -> str:
    return json.dumps(
        {
            "status": "error",
            "code": error.code,
            "retryable": error.retryable,
        }
    )


def _denied_content() -> str:
    return json.dumps({"status": "denied", "code": "permission_denied"})


class AssistantChatGraph:
    def __init__(
        self,
        runtime: AgentRuntime,
        capabilities: ChatbotCapabilities | None = None,
    ) -> None:
        self._runtime = runtime
        self._capabilities = capabilities
        if capabilities is None:
            self._graph = self._text_graph()
        else:
            self._graph = self._tool_graph(capabilities)

    def _text_graph(self):
        async def respond(state: _State) -> _State:
            result = await invoke_chat_model(self._runtime, state["messages"], node=NODE)
            return {"answer": result.text}

        graph = StateGraph(_State)
        graph.add_node(NODE, respond)
        graph.add_edge(START, NODE)
        graph.add_edge(NODE, END)
        return graph.compile()

    def _tool_graph(self, capabilities: ChatbotCapabilities):
        tools = {tool.name: tool for tool in capabilities.tools}

        async def respond(state: _State) -> _State:
            messages = list(state.get("messages", []))
            rounds = state.get("tool_rounds", 0)
            if rounds >= MAX_TOOL_ROUNDS:
                chat = getattr(self._runtime.model, "chat", None)
                if callable(chat):
                    final = await invoke_chat_model(self._runtime, messages, node=NODE)
                    text = final.text.strip()
                else:
                    final_call = await invoke_tool_calling_model(
                        self._runtime,
                        (),
                        messages,
                        node=NODE,
                        operation="generate",
                    )
                    if final_call.tool_calls:
                        raise ToolError("invalid_data", "model")
                    text = final_call.message.text.strip()
                if not text:
                    raise ToolError("invalid_data", "model")
                return {"messages": [*messages], "answer": text}
            call = await invoke_tool_calling_model(
                self._runtime,
                capabilities.tools,
                messages,
                node=NODE,
                operation="tool_select",
                round_number=rounds + 1,
            )
            if call.tool_calls:
                return {"messages": [*messages, call.message]}
            text = call.message.text.strip()
            if not text:
                raise ToolError("invalid_data", "model")
            return {"messages": [*messages, call.message], "answer": text}

        async def run_tools(state: _State) -> _State:
            messages = list(state.get("messages", []))
            latest = messages[-1]
            if not isinstance(latest, AIMessage):
                raise ToolError("invalid_data", "model")
            rounds = state.get("tool_rounds", 0)
            write_used = state.get("write_used", False)
            citations = list(state.get("citations", []))
            created = list(state.get("created_trip_ids", []))
            call_messages: list[ToolMessage] = []
            for call in latest.tool_calls:
                name = call.get("name")
                arguments = call.get("args") or {}
                call_id = call.get("id")
                if not isinstance(name, str) or name not in tools:
                    await self._guardrail("assistant_chat_tool_allowlist")
                    call_messages.append(
                        ToolMessage(content=_denied_content(), tool_call_id=call_id)
                    )
                    continue
                if name in WRITE_TOOLS and write_used:
                    await self._guardrail("assistant_chat_single_write")
                    call_messages.append(
                        ToolMessage(content=_denied_content(), tool_call_id=call_id)
                    )
                    continue
                if name in WRITE_TOOLS:
                    write_used = True
                tool = tools[name]
                try:
                    result = await AgentToolRegistry.invoke_bound(
                        tool,
                        arguments,
                        context=capabilities.context,
                        trace=self._runtime.trace,
                        node=TOOL_NODE,
                        destinations=capabilities.tool_registry.destinations,
                    )
                except ToolError as error:
                    call_messages.append(
                        ToolMessage(content=_error_content(error), tool_call_id=call_id)
                    )
                    continue
                if name == "query_location_knowledge":
                    for citation in getattr(result, "citations", ()):
                        if citation.chunk_id not in {item.chunk_id for item in citations}:
                            citations.append(citation)
                if name in WRITE_TOOLS and getattr(result, "status", None) in {
                    "draft_created",
                    "draft_adjusted",
                }:
                    trip_id = getattr(result, "trip_id", None)
                    if isinstance(trip_id, str):
                        try:
                            parsed = UUID(trip_id)
                        except ValueError:
                            raise ToolError("invalid_data", name) from None
                        if parsed not in created:
                            created.append(parsed)
                call_messages.append(
                    ToolMessage(content=_tool_content(result), tool_call_id=call_id)
                )
            return {
                "messages": [*messages, *call_messages],
                "tool_rounds": rounds + 1,
                "write_used": write_used,
                "citations": citations,
                "created_trip_ids": created,
            }

        def after_respond(state: _State) -> str:
            return END if state.get("answer") else TOOL_NODE

        graph = StateGraph(_State)
        graph.add_node(NODE, respond)
        graph.add_node(TOOL_NODE, run_tools)
        graph.add_edge(START, NODE)
        graph.add_conditional_edges(NODE, after_respond, [TOOL_NODE, END])
        graph.add_edge(TOOL_NODE, NODE)
        return graph.compile()

    async def _guardrail(self, rule: str) -> None:
        await self._runtime.trace.record(
            node=TOOL_NODE,
            event_type="guardrail",
            started=perf_counter(),
            status="error",
            metadata={
                "code": "permission_denied",
                "decision": "denied",
                "rule": rule,
            },
        )

    async def run(self, messages: list[BaseMessage]) -> str | AssistantChatResult:
        result = await self._graph.ainvoke({"messages": list(messages)})
        answer = result["answer"]
        if self._capabilities is None:
            return answer
        # AssistantChatService hydrates approval_requests, trip_selection, and created_plans.
        return AssistantChatResult(
            answer=answer,
            citations=tuple(result.get("citations", ())),
            created_trip_ids=tuple(result.get("created_trip_ids", ())),
        )
