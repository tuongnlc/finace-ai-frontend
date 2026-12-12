"""Graph của agent demo: router -> tool (LangGraph + LiteLLM).

Luồng:
    START -> router -> (chọn 1 trong 3 tool) -> END

Router phân tích câu hỏi rồi chọn tool; node tool tương ứng chỉ ``print``
kết quả (demo). Đây là pattern ReAct đơn giản: quyết định -> hành động.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from langgraph.graph import END, START, StateGraph

from test_agent.router import DEFAULT_MODEL, INTENT_TO_TOOL, understand_question
from test_agent.state import AgentState
from test_agent.tools import TOOLS


def build_graph(*, model: str = DEFAULT_MODEL, api_key: str | None = None):
    """Dựng và compile graph.

    Cache bằng ``lru_cache`` ở ``get_graph`` để không dựng lại mỗi lần hỏi.
    """

    def router_node(state: AgentState) -> dict[str, Any]:
        """Trích xuất thực thể + intent, rồi map intent sang tool."""
        understanding = understand_question(
            state["question"], model=model, api_key=api_key
        )
        tool = INTENT_TO_TOOL[understanding.intent]
        print(
            f"[Router] intent='{understanding.intent}' -> tool='{tool}' | "
            f"tickers={understanding.tickers} metrics={understanding.metrics} "
            f"period={understanding.period} topics={understanding.topics} | "
            f"lý do: {understanding.reason}"
        )
        return {
            "intent": understanding.intent,
            "tool": tool,
            "tickers": understanding.tickers,
            "metrics": understanding.metrics,
            "period": understanding.period,
            "topics": understanding.topics,
            "reason": understanding.reason,
        }

    def make_tool_node(tool_name: str):
        """Tạo node gọi 1 tool theo tên."""

        def tool_node(state: AgentState) -> dict[str, Any]:
            result = TOOLS[tool_name](state["question"])
            return {"tool_result": result}

        return tool_node

    def route_to_tool(state: AgentState) -> str:
        """Conditional edge: trỏ tới node tool mà router đã chọn."""
        return state["tool"]

    graph = StateGraph(AgentState)
    graph.add_node("router", router_node)
    for tool_name in TOOLS:
        graph.add_node(tool_name, make_tool_node(tool_name))

    graph.add_edge(START, "router")
    graph.add_conditional_edges(
        "router",
        route_to_tool,
        {tool_name: tool_name for tool_name in TOOLS},
    )
    for tool_name in TOOLS:
        graph.add_edge(tool_name, END)

    return graph.compile()


@lru_cache(maxsize=1)
def get_graph(*, model: str = DEFAULT_MODEL, api_key: str | None = None):
    """Lấy graph đã compile (cache lại để tái sử dụng)."""
    return build_graph(model=model, api_key=api_key)


def run(question: str) -> AgentState:
    """Chạy graph cho 1 câu hỏi và trả về state cuối cùng."""
    return get_graph().invoke({"question": question})
