"""
Schemas cho Chat Session (schema ``ai_chatbot``, bảng ``chat_session``).
"""

from __future__ import annotations

from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class CreateChatSessionRequest(BaseModel):
    id: Optional[UUID] = None
    created_timestamp: int
    conversation_id: Optional[UUID] = None


class GetChatSessionResponse(BaseModel):
    id: UUID
    created_timestamp: Optional[int] = None
    conversation_id: Optional[UUID] = None
