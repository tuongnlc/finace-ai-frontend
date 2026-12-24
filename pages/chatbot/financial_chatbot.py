import json
import random
from uuid import uuid4
import time

import streamlit as st

from components.chat.chatbot.state import ChatState
from components.chat.chatbot.view import render_messages
from components.chat.chatbot.suggestion_button import (
    PENDING_PROMPT_KEY,
    SuggestionButton,
)
from applications.financial_chatbot.integrations.text_generator import response_generator
from applications.financial_chatbot.services.chat_bootstrap_service import (
    ChatBootstrapService,
)
from components.markdown.markdown import MarkDown
from shared.chat_agent.graph_v2 import build_graph
from shared.chat_agent.runner import run_graph
from shared.services.messae_services import MessageService
from shared.services.response_services import ResponseService

# Câu hỏi gợi ý hiển thị khi bắt đầu một cuộc chat mới.
SUGGESTED_QUESTIONS = [
    "Tin tức thị trường chứng khoán ngày hôm nay?",
    "Tra cứu thông tin mã cổ phiếu PVT",
    "Top doanh nghiệp có chỉ số P/E cao nhất trên thị trường",
    "Doanh thu công ty HSG?",
]

MarkDown("Hỏi đáp kinh tế, thị trường Việt Nam", font_size="20px").render()

# Create chat state
state = ChatState()

# Display existing chat messages on app rerun (rerun each time we put message in chat)
render_messages(state.messages())


@st.cache_resource
def _get_chat_bootstrap_service() -> ChatBootstrapService:
    """Cache service khởi tạo phiên chat để tái sử dụng kết nối."""
    return ChatBootstrapService()

@st.cache_resource
def _get_message_service() -> MessageService:
    """Service tạo Message, cache lại để tái sử dụng kết nối."""
    return MessageService()

@st.cache_resource
def _get_response_service() -> ResponseService:
    """Cache service để tái sử dụng kết nối."""
    return ResponseService()

def _handle_prompt(prompt: str) -> None:
    # Tạo Conversation + Chat Session ở lượt chat đầu tiên (chỉ một lần cho phiên).
    # Việc sinh id + tạo cả hai bên được gom ở ChatBootstrapService.
    if state.session_id is None:
        session_id, conversation_id = _get_chat_bootstrap_service().start_new_chat()
        state.set_session(session_id)
        state.set_conversation(conversation_id)

    # Build ``chat_historical`` lấy từ session_state, gồm các lượt TRƯỚC câu hỏi hiện tại
    # (câu hỏi hiện tại đã có riêng ở ``message``).
    chat_historical = json.dumps(state.messages(), ensure_ascii=False)

    # Lưu message của user vào DB ngay trong handler (không đặt trong callback của
    # nút gợi ý / chat_input) vì callback chạy trước khi script thực thi nên chưa có
    # giá trị `prompt`.
    message = _get_message_service().create_message(
        message_id=uuid4(),
        conversation_id=state.conversation_id,
        created_timestamp=int(time.time() * 1000),
        content=prompt,
    )

    # Add user message to history and display it
    state.append_user(prompt)
    with st.chat_message("user"):
        st.markdown(prompt)

    # Chạy graph (node query_understand) để phân loại câu hỏi trước khi trả lời.
    # Chào hỏi / không liên quan -> graph trả sẵn ``answer`` để hiển thị ngay;
    # liên quan -> trả ``answer`` sau khi tool + generate_answer chạy.
    # Dùng ``st.status`` đổi nhãn theo bước đang chạy (qua callback ``on_node``
    # của run_graph, rẽ nhánh theo ``question_type``) để user biết đang ở bước nào.
    with st.status("Đang xử lý câu hỏi...", expanded=False) as status:
        def _on_node(node_name: str, state: dict) -> None:
            if node_name == "query_understand":
                qtype = state["result"].question_type
                if qtype == "business_financial":
                    status.update(label="Đang tra cứu số liệu tài chính...")
                elif qtype == "news":
                    status.update(label="Đang tra cứu tin tức thị trường...")
                else:
                    status.update(label="Đang tổng hợp câu trả lời...")
            elif node_name in ("business_financial_tool", "business_news_tool"):
                status.update(label="Đang tổng hợp câu trả lời...")

        graph_state = run_graph(
            build_graph(),
            prompt,
            on_node=_on_node,
            chat_historical=chat_historical,
        )
        # status.update(label="Đã trả lời xong", state="complete")
    answer = graph_state.get("answer")

    # Generate, stream, and display assistant response
    # Note: Currently, response is send directly to user before save to db (so it can failed to save - Update logic later)
    with st.chat_message("assistant"):
        if answer:
            # Chào hỏi / không liên quan: dùng câu trả lời tĩnh, không gọi thêm LLM.
            # Vẫn stream từng từ để đồng nhất cách hiển thị với nhánh dưới.
            response = st.write_stream(response_generator(answer))
        else:
            response = st.write_stream(response_generator())
    # Save assistant response to history
    state.append_assistant(response)
    # Lưu response vào DB — chỉ sau khi stream xong mới có đủ nội dung trả lời,
    # và liên kết với message của user vừa tạo.
    _get_response_service().create_response(
        response_id=uuid4(),
        message_id=message.id,
        conversation_id=state.conversation_id,
        llm_response=response,
    )


# Lấy câu hỏi do nút gợi ý đẩy vào (nếu có) TRƯỚC khi vẽ nút để nút ẩn ngay sau khi chọn.
pending_prompt = st.session_state.pop(PENDING_PROMPT_KEY, None)

# Hiển thị câu hỏi gợi ý khi chưa có lượt chat nào và chưa có câu hỏi đang chờ.
if not state.messages() and pending_prompt is None:
    SuggestionButton(SUGGESTED_QUESTIONS).render()

# Nhận input từ chat_input.
chat_prompt = st.chat_input("Nhập câu hỏi của bạn...")

# Cả nút gợi ý và chat_input đi qua cùng một handler.
if prompt := (pending_prompt or chat_prompt):
    _handle_prompt(prompt)