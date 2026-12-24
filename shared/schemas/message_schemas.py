"""
Schemas cho Message (schema ``ai_chatbot``, bảng ``messages``).
"""

from __future__ import annotations

from datetime import date
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class CreateMessageRequest(BaseModel):
    id: Optional[UUID] = None
    space_id: Optional[str] = None
    conversation_id: Optional[UUID] = None
    user_id: Optional[str] = None
    created_timestamp: Optional[int] = None
    message_url: Optional[str] = None
    status: Optional[str] = None
    content: Optional[str] = None
    created_at: Optional[date] = None


class GetMessageResponse(BaseModel):
    id: UUID
    space_id: Optional[str] = None
    conversation_id: Optional[UUID] = None
    user_id: Optional[str] = None
    created_timestamp: Optional[int] = None
    message_url: Optional[str] = None
    status: Optional[str] = None
    content: Optional[str] = None
    created_at: Optional[date] = None
