from __future__ import annotations
from uuid import UUID

import streamlit as st


class ChatState:
    """
        Quản lý state của chat service trong application, bao gồm: floating_chat và financial_chatbot
    """

    # Khóa session_state lưu danh sách tin nhắn (lịch sử chat).
    CONVERSATION_ID_KEY = "conversation_id"
    MESSAGES_KEY = "messages"
    SESSION_ID_KEY = "chat_session"

    # --- ID phiên: chỉ đọc/ghi state, không tạo gì ---
    @property
    def session_id(self) -> UUID | None:
        return st.session_state.get(self.SESSION_ID_KEY)

    def set_session(self, session_id: UUID) -> None:
        st.session_state[self.SESSION_ID_KEY] = session_id

    @property
    def conversation_id(self) -> UUID | None:
        return st.session_state.get(self.CONVERSATION_ID_KEY)

    def set_conversation(self, conversation_id: UUID) -> None:
        st.session_state[self.CONVERSATION_ID_KEY] = conversation_id

    def messages(self) -> list[dict]:
        """Trả về lịch sử tin nhắn; khởi tạo danh sách rỗng ở lần render đầu."""
        if self.MESSAGES_KEY not in st.session_state:
            st.session_state[self.MESSAGES_KEY] = []
        return st.session_state[self.MESSAGES_KEY]

    def append_user(self, content: str) -> None:
        """Thêm tin nhắn của user vào lịch sử."""
        self.messages().append({"role": "user", "content": content})

    def append_assistant(self, content: str) -> None:
        """Thêm câu trả lời của assistant vào lịch sử."""
        self.messages().append({"role": "assistant", "content": content})
