"""
Graph v2 cho AI Chatbot (đang dựng dần).

Gồm 4 node: ``query_understand``, ``business_financial_tool`` (gọi tool tra
cứu số liệu tài chính doanh nghiệp), ``business_news_tool`` (gọi tool tra
cứu tin tức thị trường) và ``generate_answer`` (sinh câu trả lời cuối từ
context tool đã tra cứu).

Luồng:
    Step 1: user input
    Step 2: query_understand -> QueryUnderstandResult
    Step 3.1: câu hỏi thuộc IMMEDIATE_REPLIES -> dừng, trả lời user ngay
    Step 3.2: business_financial / news -> gọi tool lấy context -> generate_answer
    Step 3.3: còn lại (economy_knowledge) -> dừng; tầng gọi tự sinh câu trả lời
"""

from __future__ import annotations

from functools import lru_cache

from langgraph.graph import END, START, StateGraph

from config import get_gcp_key
from shared.chat_agent.node.business_financial_node import call_business_financial
from shared.chat_agent.node.business_news_node import call_business_news
from shared.chat_agent.node.generate_answer_node import generate_answer
from shared.chat_agent.node.query_understand_node import query_understand
from shared.chat_agent.state import ChatState

# Nạp sẵn (warm) cache GCP key ngay khi import graph: lần gọi LLM đầu tiên
# không phải đọc lại secrets.
get_gcp_key()


@lru_cache(maxsize=1)
def build_graph():
    """Tạo graph v2.

    Cache lại bằng ``lru_cache`` để không dựng lại graph mỗi tin nhắn.
    """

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
    graph.add_node("generate_answer", generate_answer)
    graph.add_edge(START, "query_understand")
    graph.add_conditional_edges("query_understand", route_after_understand)
    # Step 3.2: sau khi tool lấy context -> generate_answer sinh câu trả lời cuối.
    graph.add_edge("business_financial_tool", "generate_answer")
    graph.add_edge("business_news_tool", "generate_answer")
    graph.add_edge("generate_answer", END)
    return graph.compile()
