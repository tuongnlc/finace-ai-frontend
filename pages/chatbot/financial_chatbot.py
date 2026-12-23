import random
import time
import streamlit as st

from components.chat.chatbot.state import ChatState
from components.chat.chatbot.view import render_messages
from applications.financial_chatbot.integrations.text_generator import response_generator
from components.markdown.markdown import MarkDown

MarkDown("Hỏi đáp kinh tế, thị trường Việt Nam", font_size="20px").render()

# Create chat state
state = ChatState()

# Display existing chat messages on app rerun (rerun each time we put message in chat)
render_messages(state.messages())

# Accept user input
if prompt := st.chat_input("Nhập câu hỏi của bạn..."):
    # Add user message to history and display it
    state.append_user(prompt)
    with st.chat_message("user"):
        st.markdown(prompt)

    # Generate, stream, and display assistant response
    with st.chat_message("assistant"):
        response = st.write_stream(response_generator())

    # Save assistant response to history
    state.append_assistant(response)