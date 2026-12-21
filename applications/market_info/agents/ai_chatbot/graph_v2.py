"""
Graph v2 cho AI Chatbot (đang dựng dần).

Gồm 3 node: ``query_understand``, ``business_financial_tool`` (gọi tool tra
cứu số liệu tài chính doanh nghiệp) và ``business_news_tool`` (gọi tool tra
cứu tin tức thị trường).

Luồng:
    Step 1: user input
    Step 2: query_understand -> QueryUnderstandResult
    Step 3.1: câu hỏi thuộc IMMEDIATE_REPLIES -> dừng, trả lời user ngay
    Step 3.2: business_financial / news -> gọi tool tương ứng, lấy câu trả lời
    Step 3.3: còn lại (economy_knowledge) -> dừng; tầng gọi tự sinh câu trả lời
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from typing import Any, NotRequired, TypedDict

import mlflow
from langgraph.graph import END, START, StateGraph
from litellm import completion

from applications.market_info.agents.ai_chatbot.tools.call_mcp import call_mcp_tool
from applications.market_info.integrations.ai_chatbot.call_llm_query_understand import (
    QueryUnderstandClient,
)
from applications.schemas.ai_chatbot.query_understand import QueryUnderstandResult
from config import get_secret
from prompt.ai_agent.final_answer import query_understand_prompt as final_answer_prompt

# Nhãn của những câu trả lời NGAY trong code, không cần gọi model/tool. Gồm:
# câu ngoài phạm vi (irrelevant) và chào hỏi (greeting). Số liệu doanh nghiệp
# (business_financial) và tin tức (news) KHÔNG nằm ở đây vì đã có tool tra cứu
# riêng.
IMMEDIATE_REPLIES = {
    # Step 3.1 - trường hợp 3: câu hỏi ngoài phạm vi tài chính.
    "irrelevant": (
        "Xin lỗi, tôi chỉ hỗ trợ các câu hỏi liên quan đến tài chính, "
        "chứng khoán và thị trường."
    ),
    # Step 3.1 - trường hợp 4: câu chào hỏi.
    "greeting": (
        "Xin chào! Tôi là trợ lý tài chính, tôi có thể giúp gì cho bạn?"
    ),
}
# Model dùng cho bước query_understand.
QUERY_UNDERSTAND_MODEL = "gemini/gemini-3.5-flash-lite"
# Model dùng để sinh câu trả lời cuối từ kết quả tool tin tức (Step 3.2).
FINAL_ANSWER_MODEL = "gemini/gemini-3.5-flash-lite"


class ChatState(TypedDict):
    """State của graph_v2."""

    question: str  # câu hỏi gốc của user (Step 1)
    result: NotRequired[QueryUnderstandResult]  # output của query_understand
    answer: NotRequired[str]  # câu trả lời trả về cho user


@lru_cache(maxsize=1)
def _get_query_understand_client() -> QueryUnderstandClient:
    """Client query_understand, cache lại để tái sử dụng kết nối."""
    return QueryUnderstandClient()


def _gcp_project_key() -> str:
    """Lấy GCP key: ưu tiên biến môi trường, fallback .streamlit/secrets.toml."""
    key = os.environ.get("GCP_KEY") or get_secret("GCP_KEY")
    if not key:
        raise RuntimeError(
            "Thiếu cấu hình 'GCP_KEY'. Khai báo trong biến môi trường "
            "hoặc .streamlit/secrets.toml."
        )
    return key


def _news_question_context(tool_result: str) -> str:
    """Lấy phần ``newspaper_summary`` trong kết quả tool tin tức.

    Kết quả tool là danh sách bản tin dạng
    ``{"results": [{"newspaper_summary": ...}, ...]}``. Ghép các summary thành
    ``question_context`` cho LLM; nếu không parse được thì dùng nguyên văn kết
    quả tool.
    """
    try:
        results = json.loads(tool_result).get("results", [])
    except (json.JSONDecodeError, AttributeError):
        return tool_result
    summaries = [
        item["newspaper_summary"]
        for item in results
        if isinstance(item, dict) and item.get("newspaper_summary")
    ]
    return "\n\n".join(summaries) if summaries else tool_result


def _generate_final_answer(question: str, question_context: str) -> str:
    """Sinh câu trả lời cuối từ prompt final_answer với câu hỏi và context."""
    messages = [
        {
            "role": message["role"],
            "content": message["content"]
            .replace("{{question}}", question)
            .replace("{{question_context}}", question_context),
        }
        for message in final_answer_prompt
    ]
    response = completion(
        model=FINAL_ANSWER_MODEL,
        api_key=_gcp_project_key(),
        messages=messages,
    )
    return response.choices[0].message.content


@lru_cache(maxsize=1)
def build_graph(
    *,
    client: QueryUnderstandClient | None = None,
    model: str = QUERY_UNDERSTAND_MODEL,
):
    """Tạo graph v2 (hiện chỉ có node query_understand).

    Cache lại bằng ``lru_cache`` để không dựng lại graph mỗi tin nhắn.
    """
    understand_client = client or _get_query_understand_client()

    @lru_cache(maxsize=1)
    def get_prompt_template():
        """Cache prompt template của query_understand.

        ``complete()`` không truyền ``prompt_template`` sẽ tự load lại từ MLflow
        Prompt Registry mỗi tin nhắn (một vòng mạng thừa). Load 1 lần rồi cache
        để giảm độ trễ mỗi câu hỏi.
        """
        return understand_client.load_prompt_template()

    def query_understand(state: ChatState) -> dict[str, Any]:
        """Step 2: phân loại câu hỏi và gán nhãn ``question_type``."""
        result = understand_client.complete(
            question=state["question"],
            model_name=model,
            api_key=_gcp_project_key(),
            prompt_template=get_prompt_template(),
        )
        
        # Step 3.1: nhãn thuộc IMMEDIATE_REPLIES (irrelevant / greeting)
        # -> trả lời user ngay, không gọi tool/model.
        reply = IMMEDIATE_REPLIES.get(result.question_type)
        if reply is not None:
            return {"result": result, "answer": reply}
        return {"result": result}

    def call_business_financial(state: ChatState) -> dict[str, Any]:
        """Step 3.2: gọi tool tra cứu số liệu tài chính doanh nghiệp."""
        answer = call_mcp_tool("business_financial", state["question"])
        return {"answer": answer}

    def call_business_news(state: ChatState) -> dict[str, Any]:
        """Step 3.2: gọi tool tin tức rồi sinh câu trả lời hoàn chỉnh.

        Lấy phần summary trong kết quả tool làm ``question_context``, kết hợp
        câu hỏi của user để gọi prompt final_answer và trả câu trả lời cho user.
        """
        tool_result = call_mcp_tool("business_news", state["question"])
        question_context = _news_question_context(tool_result)
        answer = _generate_final_answer(state["question"], question_context)
        return {"answer": answer}

    def route_after_understand(state: ChatState) -> str:
        # Step 3.1: nhãn thuộc IMMEDIATE_REPLIES -> dừng, ``answer`` đã có sẵn.
        if state.get("answer") is not None:
            return END
        # Step 3.2: số liệu tài chính doanh nghiệp (business_financial) -> gọi
        # tool business_financial.
        if state["result"].question_type == "business_financial":
            return "business_financial_tool"
        # Step 3.2: Thông tin thị trường (news) -> gọi tool business_news.
        if state["result"].question_type == "news":
            return "business_news_tool"

        # Step 3.3: còn lại (economy_knowledge) -> dừng; tầng gọi (floating_chat)
        # đọc ``state["result"]`` để stream câu trả lời qua final_answer.
        return END

    graph = StateGraph(ChatState)
    graph.add_node("query_understand", query_understand)
    graph.add_node("business_financial_tool", call_business_financial)
    graph.add_node("business_news_tool", call_business_news)
    graph.add_edge(START, "query_understand")
    graph.add_conditional_edges("query_understand", route_after_understand)
    graph.add_edge("business_financial_tool", END)
    graph.add_edge("business_news_tool", END)
    return graph.compile()


@mlflow.trace(name="run_chat", span_type="CHAIN")
def run_chat(question: str) -> ChatState:
    """Chạy graph cho một câu hỏi user và trả về state cuối cùng."""
    graph = build_graph()
    return graph.invoke({"question": question})