from __future__ import annotations

import os
import time
from typing import Iterator
from uuid import UUID, uuid4

import streamlit as st

from applications.market_info.integrations.ai_chatbot.call_llm import LLMClient
from applications.market_info.integrations.ai_chatbot.call_llm_query_understand import (
    QueryUnderstandClient,
)
from applications.market_info.services.ai_chatbot.conversation_service import (
    ConversationService,
)
from applications.market_info.services.ai_chatbot.message_service import (
    MessageService,
)
from applications.market_info.services.ai_chatbot.session_service import (
    ChatSessionService,
)
from applications.schemas.ai_chatbot.query_understand import QueryUnderstandResult
from config import get_secret

DEFAULT_GREETING = "Chào bạn! Tôi có thể giúp gì cho bạn?"
# Model Gemini (Google AI Studio) dùng cho bước Query Understand.
QUERY_UNDERSTAND_MODEL = "gemini/gemini-3.5-flash-lite"


def _gcp_project_key() -> str:
    """Lấy GCP key: ưu tiên biến môi trường, fallback .streamlit/secrets.toml."""
    key = os.environ.get("GCP_KEY") or get_secret("GCP_KEY")
    if not key:
        raise RuntimeError(
            "Thiếu cấu hình 'GCP_KEY'. Khai báo trong biến môi trường "
            "của Databricks App hoặc .streamlit/secrets.toml khi chạy local."
        )
    return key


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


@st.cache_resource
def _get_llm_query_understand() -> QueryUnderstandClient:
    """Client Query Understand, cache lại để tái sử dụng kết nối tới LLM."""
    return QueryUnderstandClient()


@st.cache_data(ttl=300, show_spinner=False)
def _get_prompt_template():
    """Tải prompt từ MLflow một lần rồi cache, tránh gọi lại mỗi tin nhắn."""
    return _get_llm_client().load_prompt_template()


class ChatState:
    """Quản lý state của khung chat: session, conversation và tin nhắn."""

    def __init__(
        self,
        key: str = "floating_chat",
        greeting: str = DEFAULT_GREETING,
    ):
        self.key = key
        self.greeting = greeting

    @property
    def input_key(self) -> str:
        return f"{self.key}__input"

    @property
    def messages_key(self) -> str:
        return f"{self.key}__messages"

    @property
    def session_id_key(self) -> str:
        return f"{self.key}__session_id"

    @property
    def conversation_id_key(self) -> str:
        return f"{self.key}__conversation_id"

    @property
    def pending_key(self) -> str:
        return f"{self.key}__pending"

    @property
    def conversation_id(self) -> UUID | None:
        return st.session_state.get(self.conversation_id_key)

    def pending_question(self) -> str | None:
        return st.session_state.get(self.pending_key)

    def messages(self) -> list[dict]:
        if self.messages_key not in st.session_state:
            st.session_state[self.messages_key] = [
                {"role": "assistant", "content": self.greeting}
            ]
        return st.session_state[self.messages_key]

    def ensure_session(self) -> None:
        # Lần chat đầu tiên trong phiên tạo mới cả Conversation và Chat Session.
        # Chỉ sinh session_id và conversation_id MỘT lần rồi dùng chung cho cả
        # hai service (hai bảng tham chiếu chéo: session.conversation_id và
        # conversation.session_id); các tin nhắn sau dùng lại cho tới khi user
        # refresh page.
        if self.session_id_key in st.session_state:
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

        st.session_state[self.session_id_key] = session_id
        st.session_state[self.conversation_id_key] = conversation_id

    def ask(self, user_input: str) -> None:
        """Ghi tin nhắn user và đánh dấu câu hỏi đang chờ để tầng view stream.

        Chạy trong callback nút Gửi nên không gọi LLM ở đây; câu trả lời được
        stream ở ``stream_answer`` khi fragment render.
        """
        messages = self.messages()
        messages.append({"role": "user", "content": user_input})
        self._save_user_message(user_input)
        st.session_state[self.pending_key] = user_input

    def stream_answer(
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

    def query_understand_answer(self) -> QueryUnderstandResult | None:
        """Chạy bước Query Understand cho câu hỏi đang chờ và trả về kết quả.

        Trả về ``QueryUnderstandResult`` để tầng gọi truyền tiếp sang bước xử lý
        sau trong cùng lần render (không cần lưu vào session_state).
        """
        question = self.pending_question()
        if not question:
            return None
        try:
            return _get_llm_query_understand().complete(
                question=question,
                model_name=QUERY_UNDERSTAND_MODEL,
                api_key=_gcp_project_key(),
            )
        finally:
            # Đã "tiêu thụ" câu hỏi đang chờ (dù thành công hay lỗi) để fragment
            # không gọi lại LLM ở các lần render sau.
            st.session_state.pop(self.pending_key, None)

    def finish_answer(self, answer: str) -> None:
        """Lưu câu trả lời assistant vào lịch sử và xoá trạng thái chờ."""
        self.messages().append({"role": "assistant", "content": answer})
        st.session_state.pop(self.pending_key, None)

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
