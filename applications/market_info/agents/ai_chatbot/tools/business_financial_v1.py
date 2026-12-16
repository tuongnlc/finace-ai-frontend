"""Tool tra cứu số liệu tài chính doanh nghiệp (business_financial, v1).

Không còn gọi trực tiếp Databricks Genie API. Tool này gọi MCP server đã deploy
trên Databricks Apps và dùng tool ``business_financial`` của server đó: MCP
server tự lo phần Genie (sinh SQL, chạy trên SQL warehouse) rồi trả về câu trả
lời dạng text.

Đây là bản v1 của tool dùng cho node agent trong graph_v2.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import os
from functools import lru_cache
from typing import Any

from databricks.sdk import WorkspaceClient
from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from config import get_secret

logger = logging.getLogger(__name__)

# MCP server (Databricks Apps) chứa tool tra cứu số liệu tài chính doanh nghiệp.
# Có thể override qua biến môi trường / secrets.toml.
DEFAULT_MCP_URL = "https://mcp-server-7474647713604067.aws.databricksapps.com/mcp"
MCP_URL_SECRET = "MCP_SERVER_URL"

# Tên tool trên MCP server.
MCP_TOOL_NAME = "business_financial"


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


def _mcp_url() -> str:
    """URL của MCP server chứa tool tra cứu số liệu tài chính."""
    return _require(MCP_URL_SECRET, default=DEFAULT_MCP_URL)


@lru_cache(maxsize=1)
def _get_workspace_client() -> WorkspaceClient:
    """WorkspaceClient dùng chung (OAuth M2M) để tạo header xác thực cho MCP."""
    return WorkspaceClient(
        host=_require("DATABRICKS_HOST"),
        client_id=_require("DATABRICKS_CLIENT_ID"),
        client_secret=_require("DATABRICKS_CLIENT_SECRET"),
        auth_type="oauth-m2m",
    )


def _extract_text(result: Any) -> str:
    """Ghép câu trả lời text từ các content block của MCP ``CallToolResult``."""
    return "\n".join(
        block.text for block in result.content or [] if getattr(block, "text", None)
    )


async def _call_mcp_tool(question: str, conversation_id: str | None = None) -> str:
    """Gọi tool ``business_financial`` trên MCP server (xác thực OAuth M2M).

    ``conversation_id`` bỏ trống -> mở cuộc hội thoại mới; truyền vào -> hỏi
    nối tiếp trong cùng cuộc hội thoại (giữ ngữ cảnh cho câu hỏi follow-up).
    """
    headers = _get_workspace_client().config.authenticate()
    http_client = create_mcp_http_client(headers=headers)

    # Thư viện MCP bọc lỗi HTTP non-2xx thành message chung "Server returned an
    # error response" và nuốt status/body thật. Bắt ở tầng HTTP (event hook) để
    # log cụ thể status code + body, đồng thời đính vào exception để thấy trong
    # traceback.
    http_error: dict[str, str] = {}

    async def _capture_http_error(response: Any) -> None:
        # Log mọi phản hồi KHÔNG phải 2xx (gồm cả 3xx redirect tới trang login,
        # 401/403 do thiếu quyền) vì đây thường là nguyên nhân lỗi thật.
        if 200 <= response.status_code < 300:
            return
        try:
            body = (await response.aread())[:1000].decode("utf-8", "replace")
            request = response.request
            detail = (
                f"HTTP {response.status_code} {response.reason_phrase} "
                f"({request.method} {request.url}) body={body}"
            )
            http_error["detail"] = detail
            logger.error("MCP server trả về lỗi: %s", detail)
        except Exception:
            logger.exception("Không đọc được phản hồi HTTP của MCP server")

    http_client.event_hooks["response"].append(_capture_http_error)

    arguments: dict[str, Any] = {"question": question}
    if conversation_id is not None:
        arguments["conversation_id"] = conversation_id

    try:
        async with http_client, streamable_http_client(
            _mcp_url(), http_client=http_client
        ) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(MCP_TOOL_NAME, arguments=arguments)
    except BaseException as exc:
        # ``add_note`` (Python 3.11+) hiện chi tiết HTTP trong traceback log.
        if http_error.get("detail"):
            exc.add_note(f"Chi tiết HTTP từ MCP server: {http_error['detail']}")
        raise

    text = _extract_text(result)
    if result.is_error:
        raise RuntimeError(f"MCP tool '{MCP_TOOL_NAME}' lỗi: {text}")
    return text


def _run_sync(coro: Any) -> str:
    """Chạy coroutine từ ngữ cảnh đồng bộ.

    Nếu thread hiện tại đã có event loop đang chạy, chạy coroutine ở thread
    riêng để tránh lỗi "event loop is already running".
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def _unwrap(exc: BaseException) -> BaseException:
    """Bóc ``ExceptionGroup``/``BaseExceptionGroup`` để lấy exception gốc.

    MCP client dùng anyio TaskGroup nên lỗi thật (auth, HTTP, timeout...) bị
    bọc trong group; ``str()`` của group không cho biết chi tiết nên cần lấy
    phần tử lá đầu tiên.
    """
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return exc


def _iter_exceptions(exc: BaseException):
    """Duyệt đệ quy mọi exception, gồm cả các sub-exception trong ExceptionGroup."""
    yield exc
    if isinstance(exc, BaseExceptionGroup):
        for sub in exc.exceptions:
            yield from _iter_exceptions(sub)


def _describe_chain(exc: BaseException) -> str:
    """Mô tả gọn chuỗi exception (lỗi gốc + các ``__cause__``/``__context__``).

    Kèm ``code``/``data`` (nếu có, vd ``MCPError``) và mọi ``__notes__`` (vd
    chi tiết HTTP đính vào từ ``add_note``), kể cả note nằm trong ExceptionGroup.
    """
    notes: list[str] = []
    for item in _iter_exceptions(exc):
        notes.extend(getattr(item, "__notes__", []) or [])

    parts: list[str] = []
    cur: BaseException | None = _unwrap(exc)
    seen: set[int] = set()
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        detail = f"{type(cur).__name__}: {cur}"
        code = getattr(cur, "code", None)
        data = getattr(cur, "data", None)
        if code is not None or data is not None:
            detail += f" (code={code}, data={data})"
        parts.append(detail)
        cur = cur.__cause__ or cur.__context__

    text = " <- ".join(parts)
    if notes:
        text += " | " + "; ".join(notes)
    return text


def business_financial(
    question: str, conversation_id: str | None = None
) -> str:
    """Tra cứu số liệu tài chính doanh nghiệp (doanh thu, lợi nhuận, ...).

    Dùng khi người dùng hỏi số liệu tài chính của một doanh nghiệp / mã cổ
    phiếu cụ thể. Trả về câu trả lời dạng text.

    Args:
        question: Câu hỏi của người dùng về số liệu tài chính doanh nghiệp.
        conversation_id: ID cuộc hội thoại để hỏi nối tiếp; bỏ trống nếu mở
            cuộc hội thoại mới.
    """
    try:
        return _run_sync(_call_mcp_tool(question, conversation_id=conversation_id))
    except BaseException as exc:
        # Log gọn chuỗi nguyên nhân (kèm code/data + note chi tiết HTTP), rồi
        # log full traceback để có đủ ngữ cảnh trên Databricks Apps.
        logger.error(
            "Gọi MCP tool '%s' thất bại: %s", MCP_TOOL_NAME, _describe_chain(exc)
        )
        logger.exception("Traceback MCP tool '%s'", MCP_TOOL_NAME)
        root = _unwrap(exc)
        raise RuntimeError(
            f"MCP tool '{MCP_TOOL_NAME}' thất bại: {type(root).__name__}: {root}"
        ) from exc
