from __future__ import annotations

from typing import NotRequired, TypedDict

from applications.schemas.ai_chatbot.query_understand import QueryUnderstandResult


class ChatState(TypedDict):
    """State của graph_v2."""
    question: str  # câu hỏi gốc của user (Step 1)
    result: NotRequired[QueryUnderstandResult]  # output của query_understand
    answer: NotRequired[str]  # câu trả lời trả về cho user