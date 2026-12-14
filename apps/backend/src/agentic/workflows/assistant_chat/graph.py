from typing import TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph import END, START, StateGraph

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.runtime.model_call import invoke_chat_model

NODE = "assistant_chat_respond"


class _State(TypedDict, total=False):
    messages: list[BaseMessage]
    answer: str


class AssistantChatGraph:
    def __init__(self, runtime: AgentRuntime) -> None:
        async def respond(state: _State) -> _State:
            result = await invoke_chat_model(runtime, state["messages"], node=NODE)
            return {"answer": result.text}

        graph = StateGraph(_State)
        graph.add_node(NODE, respond)
        graph.add_edge(START, NODE)
        graph.add_edge(NODE, END)
        self._graph = graph.compile()

    async def run(self, messages: list[BaseMessage]) -> str:
        result = await self._graph.ainvoke({"messages": messages})
        answer: str = result["answer"]
        return answer
