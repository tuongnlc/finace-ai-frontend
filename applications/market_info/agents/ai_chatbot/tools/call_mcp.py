"""Helper dùng chung để gọi tool trên MCP server (Databricks Apps).

Tách phần plumbing của các tool tra cứu (business_financial, business_news,
...) vào một chỗ: tạo header xác thực OAuth M2M, mở session streamable HTTP,
gọi ``tools/call`` và ghép câu trả lời text trả về.
"""

from __future__ import annotations

import asyncio
from functools import lru_cache
from typing import Any

from databricks.sdk import WorkspaceClient
from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
import mlflow

# MCP server (Databricks Apps) chứa các tool tra cứu.
MCP_URL = "https://mcp-server-7474647713604067.aws.databricksapps.com/mcp"


@lru_cache(maxsize=1)
def _get_workspace_client() -> WorkspaceClient:
    """WorkspaceClient dùng chung (OAuth M2M) để tạo header xác thực cho MCP.

    SDK tự đọc DATABRICKS_HOST/DATABRICKS_CLIENT_ID/DATABRICKS_CLIENT_SECRET
    từ biến môi trường (Databricks Apps inject sẵn cho service principal).
    """
    return WorkspaceClient(auth_type="oauth-m2m")


def _extract_text(result: Any) -> str:
    """Ghép câu trả lời text từ các content block của MCP ``CallToolResult``."""
    return "\n".join(
        block.text for block in result.content or [] if getattr(block, "text", None)
    )


def _traceparent_from_span(span: Any) -> dict[str, str]:
    """Dựng ``traceparent`` (W3C) TRỰC TIẾP từ span truyền vào.

    Không dùng ``get_tracing_context_headers_for_http_request()`` vì API đó đọc
    context "ambient" (có thể lệch khỏi span ``mcp_call_*`` trong app chạy dài
    hạn) -> trỏ parent vào span "ảo" không tồn tại -> span tool trên server bị
    render ở root. Lấy thẳng từ span bảo đảm ``span_id`` trong header trùng đúng
    với span ``mcp_call_*`` được export.
    """
    trace_id = str(span.trace_id).replace("tr-", "")
    return {"traceparent": f"00-{trace_id}-{span.span_id}-01"}


def _run_sync(coro: Any) -> str:
    """Chạy coroutine từ ngữ cảnh đồng bộ.

    Tầng gọi hiện tại (Streamlit + ``graph.invoke``) luôn đồng bộ nên chạy
    trực tiếp bằng ``asyncio.run``. Nếu sau này gọi từ ngữ cảnh đã có event
    loop đang chạy, cần xử lý riêng.
    """
    return asyncio.run(coro)


async def _call_mcp_tool(
    tool_name: str,
    question: str,
    conversation_id: str | None = None,
    trace_headers: dict[str, str] | None = None,
) -> str:
    """Gọi tool ``tool_name`` trên MCP server (xác thực OAuth M2M).

    ``conversation_id`` bỏ trống -> mở cuộc hội thoại mới; truyền vào -> hỏi
    nối tiếp trong cùng cuộc hội thoại (giữ ngữ cảnh cho câu hỏi follow-up).

    Distributed tracing: ``trace_headers`` mang ``traceparent`` (W3C) của span
    đang active phía frontend, gửi qua 2 kênh để MCP server nối span tool vào
    đúng vị trí trong cùng trace:

    - HTTP header: cho gateway/các tầng trung gian đọc W3C trace context.
    - ``_meta`` JSON-RPC: MCP SDK server đọc ``_meta`` và dùng làm PARENT cho
      span tool.
    """
    headers = dict(_get_workspace_client().config.authenticate())
    if trace_headers:
        headers.update(trace_headers)
    http_client = create_mcp_http_client(headers=headers)

    arguments: dict[str, Any] = {"question": question}
    if conversation_id is not None:
        arguments["conversation_id"] = conversation_id

    async with http_client, streamable_http_client(
        MCP_URL, http_client=http_client
    ) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(
                tool_name, arguments=arguments, meta=trace_headers
            )

    text = _extract_text(result)
    if result.is_error:
        raise RuntimeError(f"MCP tool '{tool_name}' lỗi: {text}")
    return text


def call_mcp_tool(
    tool_name: str, question: str, conversation_id: str | None = None
) -> str:
    """Gọi một tool trên MCP server, trả về câu trả lời dạng text.

    Args:
        tool_name: Tên tool trên MCP server (vd ``business_financial``).
        question: Câu hỏi của người dùng.
        conversation_id: ID cuộc hội thoại để hỏi nối tiếp; bỏ trống nếu mở
            cuộc hội thoại mới.
    """
    with mlflow.start_span(name=f"mcp_call_{tool_name}", span_type="TOOL") as span:
        span.set_inputs({"tool": tool_name, "question": question})
        # Dựng ``traceparent`` TRỰC TIẾP từ span ``mcp_call_*`` này (không qua
        # ambient context) rồi truyền tay xuống coroutine (``asyncio.run`` mở
        # event loop mới nên không dựa vào ambient context được).
        trace_headers = _traceparent_from_span(span)
        result = _run_sync(
            _call_mcp_tool(
                tool_name,
                question,
                conversation_id=conversation_id,
                trace_headers=trace_headers,
            )
        )
        span.set_outputs(result)
        return result