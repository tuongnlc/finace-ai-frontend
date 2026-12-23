from __future__ import annotations

import streamlit as st


class ChatState:
    """Quản lý state của khung chat page chatbot trong ``st.session_state``."""

    # Khóa session_state lưu danh sách tin nhắn (lịch sử chat).
    MESSAGES_KEY = "messages"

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
