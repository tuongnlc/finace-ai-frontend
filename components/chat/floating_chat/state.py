from __future__ import annotations

import logging
import time
from typing import Any, Callable, Iterator
from uuid import UUID, uuid4

import mlflow
import streamlit as st

from applications.market_info.agents.ai_chatbot.graph_v2 import build_graph
from applications.market_info.integrations.ai_chatbot.call_llm import LLMClient
from applications.market_info.services.ai_chatbot.conversation_service import (
    ConversationService,
)
from applications.market_info.services.ai_chatbot.message_service import (
    MessageService,
)
from applications.market_info.services.ai_chatbot.session_service import (
    ChatSessionService,
)

logger = logging.getLogger(__name__)

DEFAULT_GREETING = "Chào bạn! Tôi có thể giúp gì cho bạn?"


@st.cache_resource
def _get_session_service() -> ChatSessionService:
    """Service tạo Chat Session, cache lại để tái sử dụng kết nối."""
    return ChatSessionService()


@st.cache_resource
def _get_conversation_service() -> ConversationService:
    """Service tạo Conversation, cache lại để tái sử dụng kết nối."""
    return ConversationService()


@st.cache_resource
def _get_message_service() -> MessageService:
    """Service tạo Message, cache lại để tái sử dụng kết nối."""
    return MessageService()


@st.cache_resource
def _get_llm_client() -> LLMClient:
    """Client gọi LLM, cache lại để tái sử dụng kết nối tới AI Gateway."""
    return LLMClient()


@st.cache_data(ttl=300, show_spinner=False)
def _get_prompt_template():
    """Tải prompt từ MLflow một lần rồi cache, tránh gọi lại mỗi tin nhắn."""
    return _get_llm_client().load_prompt_template()


class ChatState:
    """Quản lý state của khung chat: session, conversation và tin nhắn."""

    # Mỗi page chỉ có một khung chat nên dùng tên khóa cố định trong session_state.
    INPUT_KEY = "floating_chat_input" # nội dung user đang gõ trong ô nhập
    MESSAGES_KEY = "floating_chat_messages" # danh sách tin nhắn (lịch sử chat)
    SESSION_ID_KEY = "floating_chat_session_id" # khóa`session_state` lưu ID của Chat Session
    CONVERSATION_ID_KEY = "floating_chat_conversation_id" # khóa`session_state` lưu ID của Conversation
    PENDING_KEY = "floating_chat_pending"  # đánh dấu "câu hỏi đang chờ xử lý"

    def __init__(self, greeting: str = DEFAULT_GREETING):
        self.greeting = greeting

    @property
    def conversation_id(self) -> UUID | None:
        return st.session_state.get(self.CONVERSATION_ID_KEY)

    def pending_question(self) -> str | None:
        return st.session_state.get(self.PENDING_KEY)

    def messages(self) -> list[dict]:
        if self.MESSAGES_KEY not in st.session_state:
            st.session_state[self.MESSAGES_KEY] = [
                {"role": "assistant", "content": self.greeting}
            ]
        return st.session_state[self.MESSAGES_KEY]

    def ensure_session(self) -> None:
        # Lần chat đầu tiên trong phiên tạo mới cả Conversation và Chat Session.
        # Chỉ sinh session_id và conversation_id MỘT lần rồi dùng chung cho cả
        # hai service (hai bảng tham chiếu chéo: session.conversation_id và
        # conversation.session_id); các tin nhắn sau dùng lại cho tới khi user
        # refresh page.
        if self.SESSION_ID_KEY in st.session_state:
            return

        created_timestamp = int(time.time() * 1000)
        session_id = uuid4()
        conversation_id = uuid4()

        _get_conversation_service().create_conversation(
            conversation_id=conversation_id,
            session_id=session_id,
            created_timestamp=created_timestamp,
        )
        _get_session_service().create_sessions(
            session_id=session_id,
            created_timestamp=created_timestamp,
            conversation_id=conversation_id,
        )

        st.session_state[self.SESSION_ID_KEY] = session_id
        st.session_state[self.CONVERSATION_ID_KEY] = conversation_id

    def ask(self, user_input: str) -> None:
        """Ghi tin nhắn user và đánh dấu câu hỏi đang chờ để xử lý.
        
        Chạy trong callback nút Gửi nên không gọi LLM ở đây; câu trả lời được
        stream ở ``final_answer`` khi fragment render.
        """
        messages = self.messages()
        messages.append({"role": "user", "content": user_input})
        self._save_user_message(user_input)
        st.session_state[self.PENDING_KEY] = user_input

    def final_answer(
        self, user_question: str, question_type: str
    ) -> Iterator[str]:
        """Stream dần câu trả lời của LLM cho câu hỏi đã query-understand.

        Câu hỏi đã được Query Understand xử lý nên câu trả lời dùng
        ``user_question`` (bản có dấu) và ``question_type`` truyền vào, không
        đọc lại trạng thái chờ.
        """
        yield from _get_llm_client().stream(
            user_question=user_question,
            question_type=question_type,
            prompt_template=_get_prompt_template(),
        )

    def run_graph(
        self, on_node: Callable[[str, dict[str, Any]], None] | None = None
    ) -> dict[str, Any] | None:
        """Chạy graph cho câu hỏi đang chờ và trả về state cuối cùng.

        Node ``query_understand`` phân loại câu hỏi:
          - chào hỏi / không liên quan -> state có ``answer`` (trả lời ngay);
          - liên quan -> state có ``result`` để tầng gọi stream ``final_answer``.

        ``on_node`` (nếu truyền) được gọi sau MỖI node với tên node vừa xong và
        state tích luỹ tới thời điểm đó, để tầng UI cập nhật dòng trạng thái
        (ví dụ: phân tích câu hỏi -> tra cứu dữ liệu).

        Trả về ``None`` nếu không có câu hỏi đang chờ. Graph đã được cache nên
        không dựng lại mỗi tin nhắn.
        """
        question = self.pending_question()
        if not question:
            return None
        try:
            # Span gốc của trace: mọi span con (graph, node, MCP, LLM) mà autolog
            # sinh ra sẽ tự nest dưới đây vì cùng context.
            with mlflow.start_span(
                name="run_floating_chat_graph", span_type="CHAIN"
            ) as span:
                span.set_inputs({"question": question})
                # Log trace_id / trace_name mà MLflow đang dùng cho câu hỏi này
                # để tra cứu trên MLflow UI.
                logger.info(
                    "MLflow trace started: trace_id=%s trace_name=%s span_id=%s",
                    span.trace_id,
                    span.name,
                    span.span_id,
                )
                # Stream theo từng node (updates) thay vì invoke để báo tiến độ.
                state: dict[str, Any] = {}
                for chunk in build_graph().stream(
                    {"question": question}, stream_mode="updates"
                ):
                    for node_name, node_output in chunk.items():
                        state.update(node_output)
                        if on_node is not None:
                            on_node(node_name, state)
                span.set_outputs(state)
            logger.info(
                "MLflow trace finished: trace_id=%s trace_name=%s",
                span.trace_id,
                span.name,
            )
            return state
        finally:
            # Đã "tiêu thụ" câu hỏi đang chờ (dù thành công hay lỗi) để fragment
            # không chạy lại graph ở các lần render sau.
            st.session_state.pop(self.PENDING_KEY, None)

    def finish_answer(self, answer: str) -> None:
        """Lưu câu trả lời assistant vào lịch sử và xoá trạng thái chờ."""
        self.messages().append({"role": "assistant", "content": answer})
        st.session_state.pop(self.PENDING_KEY, None)

    def _save_user_message(self, content: str) -> None:
        # Mỗi tin nhắn của user là một row trong bảng ai_chatbot.messages, liên kết
        # với conversation hiện tại qua conversation_id (một conversation có nhiều
        # message); các tin trong cùng phiên tái sử dụng cùng conversation_id.
        _get_message_service().create_message(
            message_id=uuid4(),
            conversation_id=self.conversation_id,
            created_timestamp=int(time.time() * 1000),
            content=content,
        )
