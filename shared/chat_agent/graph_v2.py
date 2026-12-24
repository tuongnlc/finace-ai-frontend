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
from functools import lru_cache
from typing import Any

from langgraph.graph import END, START, StateGraph
# from litellm import completion

from config import get_gcp_key
from applications.market_info.agents.ai_chatbot.tools.call_mcp import call_mcp_tool
# from prompt.ai_agent.final_answer import query_understand_prompt as final_answer_prompt
from shared.chat_agent.node.query_understand_node import query_understand
from shared.chat_agent.state import ChatState

# Nạp sẵn (warm) cache GCP key ngay khi import graph: lần gọi LLM đầu tiên
# không phải đọc lại secrets.
get_gcp_key()

# Model dùng để sinh câu trả lời cuối từ kết quả tool tin tức (Step 3.2).
FINAL_ANSWER_MODEL = "gemini/gemini-3.5-flash-lite"


# def _news_question_context(tool_result: str) -> str:
#     """Lấy phần ``newspaper_summary`` trong kết quả tool tin tức.

#     Kết quả tool là danh sách bản tin dạng
#     ``{"results": [{"newspaper_summary": ...}, ...]}``. Ghép các summary thành
#     ``question_context`` cho LLM; nếu không parse được thì dùng nguyên văn kết
#     quả tool.
#     """
#     try:
#         results = json.loads(tool_result).get("results", [])
#     except (json.JSONDecodeError, AttributeError):
#         return tool_result
#     summaries = [
#         item["newspaper_summary"]
#         for item in results
#         if isinstance(item, dict) and item.get("newspaper_summary")
#     ]
#     return "\n\n".join(summaries) if summaries else tool_result


# def _generate_final_answer(question: str, question_context: str) -> str:
#     """Sinh câu trả lời cuối từ prompt final_answer với câu hỏi và context."""
#     messages = [
#         {
#             "role": message["role"],
#             "content": message["content"]
#             .replace("{{question}}", question)
#             .replace("{{question_context}}", question_context),
#         }
#         for message in final_answer_prompt
#     ]
#     response = completion(
#         model=FINAL_ANSWER_MODEL,
#         api_key=_gcp_project_key(),
#         messages=messages,
#     )
#     return response.choices[0].message.content


@lru_cache(maxsize=1)
def build_graph():
    """Tạo graph v2 (hiện chỉ có node query_understand).

    Cache lại bằng ``lru_cache`` để không dựng lại graph mỗi tin nhắn.
    """

    # def call_business_financial(state: ChatState) -> dict[str, Any]:
    #     """Step 3.2: gọi tool tra cứu số liệu tài chính doanh nghiệp."""
    #     answer = call_mcp_tool("business_financial", state["question"])
    #     return {"answer": answer}

    # def call_business_news(state: ChatState) -> dict[str, Any]:
    #     """Step 3.2: gọi tool tin tức rồi sinh câu trả lời hoàn chỉnh.

    #     Lấy phần summary trong kết quả tool làm ``question_context``, kết hợp
    #     câu hỏi của user để gọi prompt final_answer và trả câu trả lời cho user.
    #     """
    #     tool_result = call_mcp_tool("business_news", state["question"])
    #     question_context = _news_question_context(tool_result)
    #     answer = _generate_final_answer(state["question"], question_context)
    #     return {"answer": answer}

    def route_after_understand(state: ChatState) -> str:
        # Step 3.1: nhãn thuộc IMMEDIATE_REPLIES -> dừng, ``answer`` đã có sẵn.
        if state.get("answer") is not None:
            return END
        # Step 3.2: số liệu tài chính doanh nghiệp (business_financial) -> gọi
        # tool business_financial.
        # if state["result"].question_type == "business_financial":
        #     return "business_financial_tool"
        # # Step 3.2: Thông tin thị trường (news) -> gọi tool business_news.
        # if state["result"].question_type == "news":
        #     return "business_news_tool"

        # Step 3.3: còn lại (economy_knowledge) -> dừng; tầng gọi (floating_chat)
        # đọc ``state["result"]`` để stream câu trả lời qua final_answer.
        return END

    graph = StateGraph(ChatState)
    graph.add_node("query_understand", query_understand)
    # graph.add_node("business_financial_tool", call_business_financial)
    # graph.add_node("business_news_tool", call_business_news)
    graph.add_edge(START, "query_understand")
    graph.add_conditional_edges("query_understand", route_after_understand)
    # graph.add_edge("business_financial_tool", END)
    # graph.add_edge("business_news_tool", END)
    return graph.compile()