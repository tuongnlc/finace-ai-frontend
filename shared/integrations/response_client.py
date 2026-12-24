"""
Client gọi trực tiếp Databricks Lakebase Data API (PostgREST) để quản lý
Response, thay vì đi qua backend FastAPI.

Dữ liệu đọc/ghi trên bảng ``ai_chatbot.response``.
Xác thực bằng OAuth M2M (service principal).
"""

from __future__ import annotations

from datetime import date
from typing import Any, Optional
from uuid import UUID

import requests
from pydantic import BaseModel

from applications.market_info.integrations.databricks_lakebase import (
    databricks_auth,
    get_http_session,
    lakebase_api_base,
)


# ---------------------------------------------------------------------------
# Databricks (Lakebase Data API) configuration
# ---------------------------------------------------------------------------
_SCHEMA = "ai_chatbot"
_TABLE = "response"

_SELECT_COLUMNS = (
    "id,message_id,conversation_id,llm_response,content_type,attachments,"
    "created_at"
)


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
class CreateResponseRequest(BaseModel):
    id: Optional[UUID] = None
    message_id: Optional[UUID] = None
    conversation_id: Optional[UUID] = None
    llm_response: Optional[str] = None
    content_type: Optional[str] = None
    attachments: Optional[str] = None
    created_at: Optional[date] = None


class GetResponseResponse(BaseModel):
    id: UUID
    message_id: Optional[UUID] = None
    conversation_id: Optional[UUID] = None
    llm_response: Optional[str] = None
    content_type: Optional[str] = None
    attachments: Optional[str] = None
    created_at: Optional[date] = None


class ResponseClient:
    """
    Client for Response API

    Quản lý Response trực tiếp qua Databricks Lakebase Data API
    (schema ``ai_chatbot``, bảng ``response``).
    """

    def __init__(self, timeout: int = 30) -> None:
        self.timeout = timeout

    # -- internal ---------------------------------------------------------
    def _request(
        self,
        method: str,
        *,
        params: list[tuple[str, str]] | None = None,
        json_body: Any | None = None,
        prefer: str | None = None,
    ) -> requests.Response:
        url = f"{lakebase_api_base().rstrip('/')}/{_SCHEMA}/{_TABLE}"
        headers = {**databricks_auth(), "Accept": "application/json"}
        if prefer:
            headers["Prefer"] = prefer

        response = get_http_session().request(
            method,
            url,
            params=params,
            json=json_body,
            headers=headers,
            timeout=self.timeout,
        )
        if not response.ok:
            # raise_for_status() che mất body lỗi của PostgREST, khiến việc debug
            # các lỗi 404 (bảng/schema chưa được expose) rất khó. Nêu rõ body.
            raise requests.HTTPError(
                f"{method} {url} -> {response.status_code} {response.reason}: "
                f"{response.text}",
                response=response,
            )
        return response

    # -- operations -------------------------------------------------------
    def create_response(
        self,
        request: CreateResponseRequest,
    ) -> GetResponseResponse:
        response = self._request(
            "POST",
            json_body=request.model_dump(mode="json", exclude_none=True),
            prefer="return=representation",
        )
        rows = response.json()
        return GetResponseResponse.model_validate(rows[0])

    def get_response(self, response_id: UUID) -> GetResponseResponse:
        response = self._request(
            "GET",
            params=[
                ("id", f"eq.{response_id}"),
                ("select", _SELECT_COLUMNS),
            ],
        )
        rows = response.json()
        if not rows:
            raise ValueError(f"Không tìm thấy Response: {response_id}")
        return GetResponseResponse.model_validate(rows[0])

    def list_responses(
        self, conversation_id: UUID
    ) -> list[GetResponseResponse]:
        response = self._request(
            "GET",
            params=[
                ("conversation_id", f"eq.{conversation_id}"),
                ("select", _SELECT_COLUMNS),
                ("order", "created_at.asc"),
            ],
        )
        return [
            GetResponseResponse.model_validate(row)
            for row in response.json()
        ]

    def update_response(
        self,
        response_id: UUID,
        updates: dict[str, Any],
    ) -> GetResponseResponse:
        response = self._request(
            "PATCH",
            params=[("id", f"eq.{response_id}")],
            json_body=updates,
            prefer="return=representation",
        )
        rows = response.json()
        if not rows:
            raise ValueError(f"Không tìm thấy Response: {response_id}")
        return GetResponseResponse.model_validate(rows[0])

    def delete_response(self, response_id: UUID) -> None:
        self._request(
            "DELETE",
            params=[("id", f"eq.{response_id}")],
        )
        return None
