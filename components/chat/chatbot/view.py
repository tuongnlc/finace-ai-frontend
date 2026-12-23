from __future__ import annotations

import streamlit as st


def render_messages(messages: list[dict]) -> None:
    """Vẽ lịch sử hội thoại ra khung chat."""
    for message in messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
