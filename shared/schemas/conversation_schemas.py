"""
Schemas cho Conversation (schema ``ai_chatbot``, bảng ``conversation``).
"""

from __future__ import annotations

from datetime import date
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class CreateConversationRequest(BaseModel):
    id: Optional[UUID] = None
    user_id: Optional[str] = None
    space_id: Optional[str] = None
    created_timestamp: Optional[int] = None
    status: Optional[str] = None
    created_at: Optional[date] = None
    session_id: Optional[UUID] = None
    title: Optional[str] = None


class GetConversationResponse(BaseModel):
    id: UUID
    space_id: Optional[str] = None
    user_id: Optional[str] = None
    created_timestamp: Optional[int] = None
    status: Optional[str] = None
    created_at: Optional[date] = None
    session_id: Optional[UUID] = None
    title: Optional[str] = None
