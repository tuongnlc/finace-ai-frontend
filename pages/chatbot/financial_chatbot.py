import random

import streamlit as st

from components.chat.chatbot.state import ChatState
from components.chat.chatbot.view import render_messages
from applications.financial_chatbot.integrations.text_generator import response_generator
from components.markdown.markdown import MarkDown
from shared.services.session_services import ChatSessionService

MarkDown("Hỏi đáp kinh tế, thị trường Việt Nam", font_size="20px").render()

# Create chat state
state = ChatState()

# Display existing chat messages on app rerun (rerun each time we put message in chat)
render_messages(state.messages())


@st.cache_resource
def _get_session_service() -> ChatSessionService:
    """Cache service để tái sử dụng kết nối."""
    return ChatSessionService()


def _on_submit() -> None:
    # Chạy đúng lúc user ấn nút Gửi: tạo session một lần cho phiên
    if st.session_state.get(ChatState.SESSION_KEY) is None:
        session = _get_session_service().create_sessions()
        st.session_state[ChatState.SESSION_KEY] = session.id


# Accept user input
if prompt := st.chat_input("Nhập câu hỏi của bạn...", on_submit=_on_submit):
    # Add user message to history and display it
    state.append_user(prompt)
    with st.chat_message("user"):
        st.markdown(prompt)

    # Generate, stream, and display assistant response
    with st.chat_message("assistant"):
        response = st.write_stream(response_generator())

    # Save assistant response to history
    state.append_assistant(response)