import json
import random
from uuid import uuid4
import time

import streamlit as st

from components.chat.chatbot.state import ChatState
from components.chat.chatbot.view import render_messages
from applications.financial_chatbot.integrations.text_generator import response_generator
from components.markdown.markdown import MarkDown
from shared.chat_agent.graph_v2 import build_graph
from shared.chat_agent.runner import run_graph
from shared.services.conversation_services import ConversationService
from shared.services.messae_services import MessageService
from shared.services.response_services import ResponseService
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

@st.cache_resource
def _get_conversation_service() -> ConversationService:
    """Cache service để tái sử dụng kết nối."""
    return ConversationService()

@st.cache_resource
def _get_message_service() -> MessageService:
    """Service tạo Message, cache lại để tái sử dụng kết nối."""
    return MessageService()

@st.cache_resource
def _get_response_service() -> ResponseService:
    """Cache service để tái sử dụng kết nối."""
    return ResponseService()


def _on_submit() -> None:
    # Chạy đúng lúc user ấn nút Gửi.
    # Case 1: User không chọn old conversation -> vào UI chat và bắt đầu cuộc chat mới.
    # Sinh session_id và conversation_id MỘT lần cho phiên rồi tạo cả hai bên
    # (hai bảng tham chiếu chéo: conversation.session_id và chat_session.conversation_id).
    if state.session_id is None:
        session_id = uuid4()
        conversation_id = uuid4()

        _get_conversation_service().create_conversation(
            conversation_id=conversation_id,
            session_id=session_id,
        )
        _get_session_service().create_sessions(
            session_id=session_id,
            conversation_id=conversation_id,
        )

        state.set_session(session_id)
        state.set_conversation(conversation_id)


# Accept user input
if prompt := st.chat_input("Nhập câu hỏi của bạn...", on_submit=_on_submit):
    # Build ``chat_historical`` lấy từ session_state, gồm các lượt TRƯỚC câu hỏi hiện tại
    # (câu hỏi hiện tại đã có riêng ở ``message``).
    chat_historical = json.dumps(state.messages(), ensure_ascii=False)

    # Lưu message của user vào DB. Đặt ở đây (không đặt trong callback _on_submit)
    # vì callback chạy trước khi script thực thi nên chưa có giá trị `prompt`.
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