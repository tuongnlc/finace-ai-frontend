"""3 tool demo cho agent.

Giai đoạn demo chỉ cần ``print`` để kiểm tra router chọn đúng tool; phần
truy vấn thật (PostgreSQL / vector DB / gọi LLM) sẽ bổ sung sau.
"""

from __future__ import annotations

from collections.abc import Callable


def query_financial_data(question: str) -> str:
    """Tool 1: query PostgreSQL để lấy ``financial_data``.

    Dùng cho câu hỏi về số liệu tài chính cụ thể (doanh thu, lợi nhuận ...).
    """
    result = f"[Tool 1] query postgresql -> financial_data | question: {question}"
    print(result)
    return result


def query_news(question: str) -> str:
    """Tool 2: query vector DB để lấy ``news``.

    Dùng cho câu hỏi về tin tức thị trường (VN-Index, nhân sự, dự án mới ...).
    """
    result = f"[Tool 2] query vector_db -> news | question: {question}"
    print(result)
    return result


def call_llm(question: str) -> str:
    """Tool 3: gọi thẳng LLM.

    Dùng cho các câu hỏi còn lại (giải thích khái niệm, kiến thức chung ...).
    """
    result = f"[Tool 3] call llm | question: {question}"
    print(result)
    return result


# Ánh xạ tên tool -> hàm thực thi, dùng ở node tool trong graph.
TOOLS: dict[str, Callable[[str], str]] = {
    "financial_data": query_financial_data,
    "news": query_news,
    "llm": call_llm,
}
