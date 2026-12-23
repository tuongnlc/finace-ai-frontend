import random
import time
import streamlit as st

st.title("Hỏi đáp kinh tế, thị trường Việt Nam")


# Generator function to simulate streaming text word-by-word
def response_generator():
    response = "Xin chào, bạn có thể hỏi tôi về kinh tế, tài chính Việt Nam?"
    for word in response.split():
        yield word + " "
        time.sleep(0.05)

# 1. Initialize chat history in session_state
if "messages" not in st.session_state:
    st.session_state.messages = []

# 2. Display existing chat messages on app rerun
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# 3. Accept user input
if prompt := st.chat_input("Nhập câu hỏi của bạn..."):
    # Add user message to history and display it
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Generate, stream, and display assistant response
    with st.chat_message("assistant"):
        response = st.write_stream(response_generator())

    # Save assistant response to history
    st.session_state.messages.append({"role": "assistant", "content": response})