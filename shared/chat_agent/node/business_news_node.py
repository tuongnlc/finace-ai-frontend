"""Node ``business_news`` của graph v2.

Step 3.2: gọi tool tin tức qua MCP server, lấy phần ``newspaper_summary``
trong kết quả làm ``question_context`` cho bước sinh câu trả lời cuối.
"""

from __future__ import annotations

import json
from typing import Any

from shared.chat_agent.call_mcp_server import call_mcp_tool
from shared.chat_agent.state import ChatState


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


def call_business_news(state: ChatState) -> dict[str, Any]:
    """Step 3.2: gọi tool tin tức và lấy ``question_context``.

    Lấy phần summary trong kết quả tool làm ``question_context`` (ngữ cảnh)
    để bước sinh câu trả lời cuối dùng kèm câu hỏi của user.
    """
    tool_result = call_mcp_tool("business_news", state["question"])
    question_context = _news_question_context(tool_result)
    return {"question_context": question_context}
