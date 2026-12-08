from __future__ import annotations

import streamlit as st

from components.chat.floating_chat.state import ChatState
from components.chat.floating_chat.styles import STYLES
from components.chat.floating_chat.view import VIEWPORT_SCRIPT

DEFAULT_TITLE = "🤖 Trợ lý AI"


class FloatingChat:
    """Nút chat nổi ở góc phải dưới, dùng chung cho toàn app.

    Cách dùng: gọi ``FloatingChat().render()`` ở entrypoint (app.py) hoặc trong page.
    """

    def __init__(
        self,
        title: str = DEFAULT_TITLE,
        key: str = "floating_chat",
    ):
        self.title = title
        self.key = key
        self.state = ChatState(key=key)

    def render(self) -> None:
        history_class = f"st-key-{self.key}_history"
        styles = STYLES.replace("FLOATING_CHAT_HISTORY_KEY", history_class)
        st.markdown(styles, unsafe_allow_html=True)
        st.html(VIEWPORT_SCRIPT, unsafe_allow_javascript=True)
        self._render_chat()

    @st.fragment
    def _render_chat(self) -> None:
        # Bọc trong fragment: tương tác chat chỉ làm mới riêng khung chat,
        # không chạy lại toàn bộ page (tránh reload cả trang mỗi lần gửi).
        with st.popover("💬"):
            st.markdown(f"### {self.title}")

            with st.container(height=320, key=f"{self.key}_history"):
                for message in self.state.messages():
                    with st.chat_message(message["role"]):
                        st.write(message["content"])

                # Câu hỏi đang chờ: chạy bước Query Understand, nhận kết quả
                # (QueryUnderstandResult) rồi truyền sang bước xử lý tiếp theo
                # trong cùng lần render — không hiển thị trực tiếp cho user. Bọc
                # try/except để lỗi (timeout/mạng/model) hiện ra thay vì treo im.
                result = None
                if self.state.pending_question():
                    try:
                        result = self.state.query_understand_answer()
                    except Exception as exc:
                        st.error(
                            "Xin lỗi, hiện chưa lấy được câu trả lời. "
                            f"Vui lòng thử lại. ({type(exc).__name__}: {exc})"
                        )

                # Bước tiếp theo: dùng `result` (QueryUnderstandResult) gọi LLM
                # qua LLMClient (call_llm.py) rồi stream câu trả lời ra giao diện.
                if result:
                    user_question = result.vietnamese_with_diacritics
                    question_type = result.question_type
                    try:
                        with st.chat_message("assistant"):
                            answer = st.write_stream(
                                self.state.stream_answer(
                                    user_question=user_question,
                                    question_type=question_type,
                                )
                            )
                        self.state.finish_answer(answer)
                    except Exception as exc:
                        st.error(
                            "Xin lỗi, hiện chưa lấy được câu trả lời. "
                            f"Vui lòng thử lại. ({type(exc).__name__}: {exc})"
                        )

            # Nút Gửi có on_click: callback chạy trước khi render nên khung chat
            # cập nhật ngay trong cùng lần rerun, không cần gọi st.rerun().
            with st.form(key=f"{self.key}__form"):
                text_column, button_column = st.columns([4, 1])
                with text_column:
                    st.text_input(
                        "Tin nhắn",
                        # placeholder=self.placeholder,
                        label_visibility="collapsed",
                        key=self.state.input_key,
                    )
                with button_column:
                    st.form_submit_button("Gửi", on_click=self._on_submit)

    def _on_submit(self) -> None:
        user_input = (st.session_state.get(self.state.input_key) or "").strip()
        if not user_input:
            return
        self.state.ensure_session()
        self.state.ask(user_input)
        st.session_state[self.state.input_key] = ""
