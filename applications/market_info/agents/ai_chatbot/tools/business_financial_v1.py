"""Tool tra cứu số liệu tài chính doanh nghiệp (business_financial, v1).

Gọi Databricks Genie Agent (AI/BI) để trả lời câu hỏi về số liệu tài chính
doanh nghiệp: Genie tự sinh SQL, chạy trên SQL warehouse rồi trả về câu trả
lời kèm SQL và dữ liệu thô.

Đây là bản v1 của tool dùng cho node agent trong graph_v2.
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Any

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import OperationFailed
from langchain_core.tools import tool

from config import get_secret

# Genie Agent (AI/BI) "Financial Performance and Market Insights Agent".
# Có thể override qua biến môi trường / secrets.toml.
DEFAULT_AGENT_ID = "01f1dff792cd1da3847df69ce530df02"
AGENT_ID_SECRET = "GENIE_BUSINESS_FINANCIAL_AGENT_ID"


def _setting(name: str) -> str | None:
    """Đọc cấu hình Databricks: ưu tiên biến môi trường, fallback secrets.toml."""
    return os.environ.get(name) or get_secret(name)


def _require(name: str, default: str | None = None) -> str:
    value = _setting(name) or default
    if not value:
        raise RuntimeError(
            f"Thiếu cấu hình '{name}'. Khai báo trong biến môi trường "
            f"hoặc .streamlit/secrets.toml."
        )
    return value


@lru_cache(maxsize=1)
def _get_workspace_client() -> WorkspaceClient:
    """WorkspaceClient dùng chung (OAuth M2M) để gọi Genie API."""
    return WorkspaceClient(
        host=_require("DATABRICKS_HOST"),
        client_id=_require("DATABRICKS_CLIENT_ID"),
        client_secret=_require("DATABRICKS_CLIENT_SECRET"),
        auth_type="oauth-m2m",
    )


def _agent_id() -> str:
    """ID của Genie Agent tra cứu số liệu tài chính doanh nghiệp."""
    return _require(AGENT_ID_SECRET, default=DEFAULT_AGENT_ID)


def _describe_message_error(message: Any) -> str:
    """Mô tả lỗi Genie: ưu tiên ``message.error``, fallback về status."""
    if message is None:
        return "không nhận được phản hồi từ Genie"
    error = getattr(message, "error", None)
    if error is None:
        return f"status={getattr(message, 'status', '?')}"
    kind = getattr(error.type, "value", error.type)
    return f"{kind}: {error.error}"


def _fetch_query_result(
    client: WorkspaceClient,
    agent_id: str,
    conversation_id: str,
    message_id: str,
    attachment_id: str,
) -> Any:
    """Lấy kết quả SQL của một attachment.

    Tên method đổi theo phiên bản databricks-sdk: bản mới là
    ``get_message_attachment_query_result``, bản cũ hơn là
    ``get_message_query_result_by_attachment``. Chọn method có sẵn để chạy được
    ở cả hai môi trường.
    """
    genie = client.genie
    if hasattr(genie, "get_message_attachment_query_result"):
        return genie.get_message_attachment_query_result(
            space_id=agent_id,
            conversation_id=conversation_id,
            message_id=message_id,
            attachment_id=attachment_id,
        )
    return genie.get_message_query_result_by_attachment(
        space_id=agent_id,
        conversation_id=conversation_id,
        message_id=message_id,
        attachment_id=attachment_id,
    )


def ask_genie(question: str, conversation_id: str | None = None) -> dict[str, Any]:
    """Hỏi Genie Agent và gom câu trả lời text, SQL và dữ liệu query.

    ``conversation_id`` bỏ trống -> mở cuộc hội thoại mới; truyền vào -> hỏi
    nối tiếp trong cùng cuộc hội thoại (giữ ngữ cảnh cho câu hỏi follow-up).

    Nếu Genie trả về trạng thái ``FAILED``, raise ``RuntimeError`` kèm chi tiết
    lỗi thật (``message.error``) thay vì để ``OperationFailed`` chung chung.
    """
    client = _get_workspace_client()
    agent_id = _agent_id()

    # 1. Tạo conversation mới hoặc gửi follow-up vào conversation cũ.
    if conversation_id is None:
        wait = client.genie.start_conversation(space_id=agent_id, content=question)
    else:
        wait = client.genie.create_message(
            space_id=agent_id,
            conversation_id=conversation_id,
            content=question,
        )

    # 2. Poll tới trạng thái cuối. Genie báo FAILED qua ``status`` còn chi tiết
    # nằm ở ``message.error``; SDK mặc định nuốt chi tiết này khi raise
    # ``OperationFailed`` -> giữ message gần nhất qua ``callback`` để lấy ra.
    last_message: dict[str, Any] = {}

    def _capture(message: Any) -> None:
        last_message["value"] = message

    try:
        msg = wait.result(callback=_capture)
    except OperationFailed as exc:
        detail = _describe_message_error(last_message.get("value"))
        raise RuntimeError(
            f"Genie không trả lời được (space={agent_id}): {detail}"
        ) from exc

    text_parts: list[str] = []
    sql_query: str | None = None
    rows: list[list] | None = None

    # ``GenieMessage.id`` là tên cũ, bản SDK mới dùng ``message_id``.
    message_id = getattr(msg, "message_id", None) or msg.id

    # 3. Duyệt attachments để lấy câu trả lời text, SQL và dữ liệu query.
    for att in msg.attachments or []:
        if att.text and att.text.content:
            text_parts.append(att.text.content)

        if att.query:
            sql_query = att.query.query
            q_res = _fetch_query_result(
                client,
                agent_id,
                msg.conversation_id,
                message_id,
                att.attachment_id,
            )
            if q_res.statement_response and q_res.statement_response.result:
                rows = q_res.statement_response.result.data_array

    return {
        "conversation_id": msg.conversation_id,
        "message_id": message_id,
        "status": str(msg.status),
        "answer": "\n".join(text_parts),
        "sql": sql_query,
        "rows": rows,
    }


@tool
def business_financial(
    question: str, conversation_id: str | None = None
) -> dict[str, Any]:
    """Tra cứu số liệu tài chính doanh nghiệp (doanh thu, lợi nhuận, ...).

    Dùng khi người dùng hỏi số liệu tài chính của một doanh nghiệp / mã cổ
    phiếu cụ thể. Trả về ``answer`` (câu trả lời), ``sql`` (truy vấn đã sinh)
    và ``rows`` (dữ liệu thô).

    Args:
        question: Câu hỏi của người dùng về số liệu tài chính doanh nghiệp.
        conversation_id: ID cuộc hội thoại để hỏi nối tiếp; bỏ trống nếu mở
            cuộc hội thoại mới.
    """
    return ask_genie(question, conversation_id=conversation_id)
