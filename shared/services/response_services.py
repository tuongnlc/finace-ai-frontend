from __future__ import annotations

from datetime import date
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel

from shared.integrations.response_client import (
    CreateResponseRequest,
    ResponseClient,
)


class Response(BaseModel):
    id: UUID
    message_id: Optional[UUID] = None
    conversation_id: Optional[UUID] = None
    llm_response: Optional[str] = None
    content_type: Optional[str] = None
    attachments: Optional[str] = None
    created_at: Optional[date] = None


class ResponseService:
    def __init__(self, client=None):
        if client is None:
            client = ResponseClient()
        self.client = client

    def create_response(
        self,
        response_id: Optional[UUID] = None,
        message_id: Optional[UUID] = None,
        conversation_id: Optional[UUID] = None,
        llm_response: Optional[str] = None,
        content_type: Optional[str] = None,
        attachments: Optional[str] = None,
        created_at: Optional[date] = None,
    ) -> Response:
        response = self.client.create_response(
            CreateResponseRequest(
                id=response_id,
                message_id=message_id,
                conversation_id=conversation_id,
                llm_response=llm_response,
                content_type=content_type,
                attachments=attachments,
                created_at=created_at,
            )
        )

        return Response(
            id=response.id,
            message_id=response.message_id,
            conversation_id=response.conversation_id,
            llm_response=response.llm_response,
            content_type=response.content_type,
            attachments=response.attachments,
            created_at=response.created_at,
        )

    def get_response(self, response_id: UUID) -> Response:
        response = self.client.get_response(response_id)

        return Response(
            id=response.id,
            message_id=response.message_id,
            conversation_id=response.conversation_id,
            llm_response=response.llm_response,
            content_type=response.content_type,
            attachments=response.attachments,
            created_at=response.created_at,
        )

    def list_responses(self, conversation_id: UUID) -> list[Response]:
        responses = self.client.list_responses(conversation_id)

        return [
            Response(
                id=response.id,
                message_id=response.message_id,
                conversation_id=response.conversation_id,
                llm_response=response.llm_response,
                content_type=response.content_type,
                attachments=response.attachments,
                created_at=response.created_at,
            )
            for response in responses
        ]

    def update_response(
        self,
        response_id: UUID,
        updates: dict[str, Any],
    ) -> Response:
        response = self.client.update_response(response_id, updates)

        return Response(
            id=response.id,
            message_id=response.message_id,
            conversation_id=response.conversation_id,
            llm_response=response.llm_response,
            content_type=response.content_type,
            attachments=response.attachments,
            created_at=response.created_at,
        )

    def delete_response(self, response_id: UUID) -> None:
        return self.client.delete_response(response_id)
