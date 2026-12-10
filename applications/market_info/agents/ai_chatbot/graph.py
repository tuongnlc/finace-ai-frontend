from __future__ import annotations

import json
import os
from functools import lru_cache
from typing import Any

from openai import OpenAI
from langgraph.graph import END, START, StateGraph

from applications.market_info.agents.ai_chatbot.state import AgentState
from applications.market_info.agents.ai_chatbot.tools import (
    OPENAI_TOOLS,
    answer_other_question,
    calculate,
    greeting,
)
from applications.market_info.integrations.ai_chatbot.call_llm import (
    DEFAULT_MODEL,
    ai_gateway_base_url,
)
from config import get_secret

MAX_TOOL_ROUNDS = 5


@lru_cache(maxsize=1)
def _get_client() -> OpenAI:
    api_key = os.environ.get("DATABRICKS_TOKEN") or get_secret("DATABRICKS_TOKEN")
    if not api_key:
        raise RuntimeError("Thiếu cấu hình 'DATABRICKS_TOKEN'.")
    return OpenAI(api_key=api_key, base_url=ai_gateway_base_url(), timeout=60)


def build_graph(
    *,
    client: OpenAI | None = None,
    model: str = DEFAULT_MODEL,
):
    """Create a small tool-calling graph using the Databricks AI Gateway."""
    llm_client = client or _get_client()

    def call_agent(state: AgentState) -> dict[str, Any]:
        messages = [
            {
                "role": "system",
                "content": (
                    "Bạn là trợ lý tiếng Việt. Hãy dùng tool greeting khi user "
                    "chào hỏi, calculate khi user cần tính toán, và "
                    "answer_other_question cho các câu hỏi còn lại. "
                    "Sau khi nhận kết quả tool, trả lời ngắn gọn."
                ),
            },
            *state["messages"],
        ]
        response = llm_client.chat.completions.create(
            model=model,
            messages=messages,
            tools=OPENAI_TOOLS,
            tool_choice="auto",
            max_tokens=1024,
        )
        assistant_message = response.choices[0].message.model_dump(
            exclude_none=True
        )
        return {"messages": [assistant_message]}

    def run_tools(state: AgentState) -> dict[str, Any]:
        assistant_message = state["messages"][-1]
        tool_results = []

        for tool_call in assistant_message.get("tool_calls", []):
            name = tool_call["function"]["name"]
            arguments = json.loads(tool_call["function"]["arguments"] or "{}")

            try:
                if name == "greeting":
                    result = greeting(**arguments)
                elif name == "calculate":
                    result = calculate(**arguments)
                elif name == "answer_other_question":
                    result = answer_other_question(
                        client=llm_client,
                        model=model,
                        **arguments,
                    )
                else:
                    raise ValueError(f"Tool không được hỗ trợ: {name}")
                content = str(result)
            except Exception as exc:
                content = f"Không thể chạy tool {name}: {exc}"

            tool_results.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call["id"],
                    "content": content,
                }
            )

        return {"messages": tool_results}

    def route_after_agent(state: AgentState) -> str:
        last_message = state["messages"][-1]
        if last_message.get("tool_calls"):
            return "tools"
        return END

    graph = StateGraph(AgentState)
    graph.add_node("agent", call_agent)
    graph.add_node("tools", run_tools)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route_after_agent)
    graph.add_edge("tools", "agent")
    return graph.compile()


def run_agent(question: str) -> str:
    """Run the graph for one question and return its final text response."""
    graph = build_graph()
    result = graph.invoke(
        {"messages": [{"role": "user", "content": question}]},
        config={"recursion_limit": MAX_TOOL_ROUNDS * 2 + 1},
    )
    content = result["messages"][-1].get("content", "")
    if isinstance(content, list):
        return "".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        )
    return str(content or "")
