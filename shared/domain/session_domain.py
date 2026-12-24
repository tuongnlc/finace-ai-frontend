"""Domain model cho Chat Session."""

from __future__ import annotations

from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class ChatSession(BaseModel):
    id: UUID
    created_timestamp: Optional[int] = None
    conversation_id: Optional[UUID] = None
