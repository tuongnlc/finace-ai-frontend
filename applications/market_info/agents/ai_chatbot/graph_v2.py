"""
Graph v2 cho AI Chatbot (đang dựng dần).

Gồm 2 node: ``query_understand`` và ``business_financial_tool`` (gọi tool tra
cứu số liệu tài chính doanh nghiệp).

Luồng:
    Step 1: user input
    Step 2: query_understand -> QueryUnderstandResult
    Step 3.1: câu hỏi thuộc IMMEDIATE_REPLIES -> dừng, trả lời user ngay
    Step 3.2: business_financial -> gọi tool Genie, lấy câu trả lời
    Step 3.3: còn lại (economy_knowledge) -> dừng; tầng gọi tự sinh câu trả lời
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Any, NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph

from applications.market_info.agents.ai_chatbot.tools.business_financial_v1 import (
    business_financial,
)
from applications.market_info.integrations.ai_chatbot.call_llm_query_understand import (
    QueryUnderstandClient,
)
from applications.schemas.ai_chatbot.query_understand import QueryUnderstandResult
from config import get_secret

# Nhãn của những câu trả lời NGAY trong code, không cần gọi model/tool. Gồm:
# câu ngoài phạm vi (irrelevant), chào hỏi (greeting) và tin tức (news, đang
# chờ hoàn thiện tính năng). Số liệu doanh nghiệp (business_financial) KHÔNG
# nằm ở đây vì đã có tool tra cứu riêng.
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
    # Tin tức thị trường: chưa nối được nguồn tin -> trả lời tạm.
    "news": (
        "Xin chào! tôi là trợ lý tài chính, tôi sẽ cập nhật tin tức thị trường và trả lời bạn sớm thôi?"
    ),
}
# Model dùng cho bước query_understand.
QUERY_UNDERSTAND_MODEL = "gemini/gemini-3.5-flash-lite"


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
        
        # Step 3.1: nhãn thuộc IMMEDIATE_REPLIES (irrelevant / greeting / news)
        # -> trả lời user ngay, không gọi tool/model.
        reply = IMMEDIATE_REPLIES.get(result.question_type)
        if reply is not None:
            return {"result": result, "answer": reply}
        return {"result": result}

    def call_business_financial(state: ChatState) -> dict[str, Any]:
        """Step 3.2: gọi tool tra cứu số liệu tài chính doanh nghiệp."""
        tool_result = business_financial.invoke({"question": state["question"]})
        return {"answer": tool_result["answer"]}

    def route_after_understand(state: ChatState) -> str:
        # Step 3.1: nhãn thuộc IMMEDIATE_REPLIES -> dừng, ``answer`` đã có sẵn.
        if state.get("answer") is not None:
            return END
        # Step 3.2: số liệu tài chính doanh nghiệp -> gọi tool Genie.
        if state["result"].question_type == "business_financial":
            return "business_financial_tool"
        # Step 3.3: còn lại (economy_knowledge) -> dừng; tầng gọi (floating_chat)
        # đọc ``state["result"]`` để stream câu trả lời qua final_answer.
        return END

    graph = StateGraph(ChatState)
    graph.add_node("query_understand", query_understand)
    graph.add_node("business_financial_tool", call_business_financial)
    graph.add_edge(START, "query_understand")
    graph.add_conditional_edges("query_understand", route_after_understand)
    graph.add_edge("business_financial_tool", END)
    return graph.compile()


def run_chat(question: str) -> ChatState:
    """Chạy graph cho một câu hỏi user và trả về state cuối cùng."""
    graph = build_graph()
    return graph.invoke({"question": question})