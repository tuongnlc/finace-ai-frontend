"""State dùng chung cho graph của agent demo."""

from __future__ import annotations

from typing import NotRequired, TypedDict


class AgentState(TypedDict):
    """State chảy qua các node của graph.

    - ``question``: câu hỏi gốc của user.
    - ``intent`` / ``tool``: intent router phân loại và tool tương ứng.
    - ``tickers`` / ``metrics`` / ``period`` / ``topics``: thực thể trích xuất,
      truyền xuống tool để dựng truy vấn.
    - ``reason``: lý do router chọn intent đó.
    - ``tool_result``: kết quả tool trả về (demo chỉ print).
    """

    question: str
    intent: NotRequired[str]
    tool: NotRequired[str]
    tickers: NotRequired[list[str]]
    metrics: NotRequired[list[str]]
    period: NotRequired[str | None]
    topics: NotRequired[list[str]]
    reason: NotRequired[str]
    tool_result: NotRequired[str]
