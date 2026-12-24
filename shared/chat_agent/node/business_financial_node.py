"""Node ``business_financial`` của graph v2.

Step 3.2: gọi tool tra cứu số liệu tài chính doanh nghiệp qua MCP server,
ghi câu trả lời vào ``state["answer"]``.
"""

from __future__ import annotations

from typing import Any

from shared.chat_agent.call_mcp_server import call_mcp_tool
from shared.chat_agent.state import ChatState


def call_business_financial(state: ChatState) -> dict[str, Any]:
    """Step 3.2: gọi tool tra cứu số liệu tài chính doanh nghiệp."""
    question_context = call_mcp_tool("business_financial", state["question"])
    return {"question_context": question_context}
