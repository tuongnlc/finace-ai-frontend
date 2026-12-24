"""Node ``query_understand`` của graph v2.

Step 2: phân loại câu hỏi thành ``question_type``.
Step 3.1: nhãn thuộc ``IMMEDIATE_REPLIES`` (irrelevant / greeting) -> trả lời
user ngay, không gọi tool/model.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from config import get_gcp_key
from shared.chat_agent.state import ChatState
from shared.integrations.call_llm_query_understand import QueryUnderstandClient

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


@lru_cache(maxsize=1)
def _get_query_understand_client() -> QueryUnderstandClient:
    """Client query_understand, cache lại để tái sử dụng kết nối."""
    return QueryUnderstandClient()


@lru_cache(maxsize=1)
def _get_prompt_template():
    """Cache prompt template của query_understand.

    ``complete()`` không truyền ``prompt_template`` sẽ tự load lại từ MLflow
    Prompt Registry mỗi tin nhắn (một vòng mạng thừa). Load 1 lần rồi cache
    để giảm độ trễ mỗi câu hỏi.
    """
    return _get_query_understand_client().load_prompt_template()


def query_understand(state: ChatState) -> dict[str, Any]:
    """Step 2: phân loại câu hỏi và gán nhãn ``question_type``."""
    result = _get_query_understand_client().complete(
        question=state["question"],
        model_name=QUERY_UNDERSTAND_MODEL,
        api_key=get_gcp_key(),
        prompt_template=_get_prompt_template(),
    )

    # -> trả lời user ngay, không gọi tool/model.
    reply = IMMEDIATE_REPLIES.get(result.question_type)
    if reply is not None:
        return {"result": result, "answer": reply}
    return {"result": result}
