from __future__ import annotations

from uuid import UUID, uuid4

from shared.services.conversation_services import ConversationService
from shared.services.session_services import ChatSessionService


class ChatBootstrapService:
    """Khởi tạo một phiên chat mới.

    Conversation và Chat Session tham chiếu chéo nhau (conversation.session_id
    và chat_session.conversation_id) nên phải sinh MỘT cặp id rồi ghi vào cả
    hai bên trong cùng một luồng.
    """

    def __init__(
        self,
        conversation_service: ConversationService | None = None,
        session_service: ChatSessionService | None = None,
    ) -> None:
        self.conversation_service = conversation_service or ConversationService()
        self.session_service = session_service or ChatSessionService()

    def start_new_chat(self) -> tuple[UUID, UUID]:
        """Tạo Conversation + Chat Session cho một phiên chat mới.

        Trả về ``(session_id, conversation_id)``.
        """
        session_id = uuid4()
        conversation_id = uuid4()

        self.conversation_service.create_conversation(
            conversation_id=conversation_id,
            session_id=session_id,
        )
        self.session_service.create_sessions(
            session_id=session_id,
            conversation_id=conversation_id,
        )

        return session_id, conversation_id
