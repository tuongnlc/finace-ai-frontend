"""Domain model cho Conversation."""

from __future__ import annotations

from datetime import date
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class Conversation(BaseModel):
    id: UUID
    space_id: Optional[str] = None
    user_id: Optional[str] = None
    created_timestamp: Optional[int] = None
    status: Optional[str] = None
    created_at: Optional[date] = None
    session_id: Optional[UUID] = None
    title: Optional[str] = None
