"""
Schemas cho Response (schema ``ai_chatbot``, bảng ``response``).
"""

from __future__ import annotations

from datetime import date
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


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
