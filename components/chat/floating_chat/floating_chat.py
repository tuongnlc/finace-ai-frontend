from __future__ import annotations

import streamlit as st

from components.chat.floating_chat.state import ChatState
from components.chat.floating_chat.styles import STYLES
from components.chat.floating_chat.view import VIEWPORT_SCRIPT

DEFAULT_TITLE = "🤖 Trợ lý AI"
HISTORY_KEY = "floating_chat_history"
FORM_KEY = "floating_chat_form"


class FloatingChat:
    """Nút chat nổi ở góc phải dưới, dùng chung cho toàn app.

    Mỗi page chỉ có một khung chat nên không cần tham số ``key``.
    Cách dùng: gọi ``FloatingChat().render()`` ở entrypoint (app.py) hoặc trong page.
    """

    def __init__(self, title: str = DEFAULT_TITLE):
        self.title = title
        self.state = ChatState()

    def render(self) -> None:
        # build + inject CSS/JS cho khung chat nổi
        history_class = f"st-key-{HISTORY_KEY}"
        styles = STYLES.replace("FLOATING_CHAT_HISTORY_KEY", history_class)

        st.markdown(styles, unsafe_allow_html=True)
        st.html(VIEWPORT_SCRIPT, unsafe_allow_javascript=True)

        # Render chat content
        self._render_chat()

    @st.fragment
    def _render_chat(self) -> None:
        # Bọc trong fragment: tương tác chat chỉ làm mới riêng khung chat,
        # không chạy lại toàn bộ page (tránh reload cả trang mỗi lần gửi).
        with st.popover("💬"):
            st.markdown(f"### {self.title}")

            with st.container(height=320, key=HISTORY_KEY):
                for message in self.state.messages():
                    with st.chat_message(message["role"]):
                        st.write(message["content"])

                # Câu hỏi đang chờ: chạy graph (node query_understand) để phân
                # loại. Chào hỏi / không liên quan -> graph trả sẵn câu trả lời
                # tĩnh (state["answer"]) để hiển thị ngay. Liên quan -> graph
                # trả `result` để truyền sang bước stream `final_answer`. Bọc
                # try/except để lỗi (timeout/mạng/model) hiện ra thay vì treo im.
                graph_state = None
                if self.state.pending_question():
                    # Dòng trạng thái cập nhật theo tiến độ: bắt đầu là phân tích
                    # câu hỏi, nếu cần số liệu doanh nghiệp thì chuyển sang bước
                    # tra cứu dữ liệu. Xoá khi chạy xong.
                    status_slot = st.empty()
                    status_slot.markdown("⏳ Đang phân tích câu hỏi...")

                    def _on_node(node_name: str, state: dict) -> None:
                        # ``query_understand`` vừa xong; nếu câu hỏi thuộc loại cần
                        # gọi tool (số liệu doanh nghiệp / tin tức) thì cập nhật
                        # dòng trạng thái cho bước tra cứu kế tiếp.
                        result = state.get("result")
                        if node_name != "query_understand" or result is None:
                            return
                        if result.question_type == "business_financial":
                            status_slot.markdown(
                                "⏳ Tra cứu cơ sở dữ liệu về tài chính doanh nghiệp để lấy thông tin..."
                            )
                        elif result.question_type == "news":
                            status_slot.markdown(
                                "⏳ Đang tìm kiếm thông tin công ty từ cơ sở dữ liệu..."
                            )

                    try:
                        graph_state = self.state.run_graph(on_node=_on_node)
                    except Exception as exc:
                        st.error(
                            "Xin lỗi, hiện chưa lấy được câu trả lời. "
                            f"Vui lòng thử lại. ({exc!r})"
                        )
                    finally:
                        status_slot.empty()

                if graph_state:
                    answer = graph_state.get("answer")
                    result = graph_state.get("result")
                    if answer:
                        # Chào hỏi / không liên quan: trả lời user ngay, không
                        # cần gọi thêm LLM.
                        with st.chat_message("assistant"):
                            st.write(answer)
                        self.state.finish_answer(answer)
                    elif result:
                        # Câu hỏi liên quan: dùng `result` (QueryUnderstandResult)
                        # gọi LLM qua LLMClient (call_llm.py) rồi stream câu trả
                        # lời ra giao diện.
                        user_question = result.vietnamese_with_diacritics
                        question_type = result.question_type
                        try:
                            with st.chat_message("assistant"):
                                placeholder = st.empty()
                                placeholder.markdown("⏳ Đang xử lý...")
                                answer = st.write_stream(
                                    self.state.final_answer(
                                        user_question=user_question,
                                        question_type=question_type,
                                    )
                                )
                                placeholder.empty()
                            self.state.finish_answer(answer)
                        except Exception as exc:
                            st.error(
                                "Xin lỗi, hiện chưa lấy được câu trả lời. "
                                f"Vui lòng thử lại. ({exc!r})"
                            )

            # Nút Gửi có on_click: callback chạy trước khi render nên khung chat
            # cập nhật ngay trong cùng lần rerun, không cần gọi st.rerun().
            with st.form(key=FORM_KEY):
                text_column, button_column = st.columns([4, 1])
                with text_column:
                    st.text_input(
                        "Tin nhắn",
                        # placeholder=self.placeholder,
                        label_visibility="collapsed",
                        key=self.state.INPUT_KEY,
                    )
                with button_column:
                    st.form_submit_button("Gửi", on_click=self._on_submit) 

    def _on_submit(self) -> None:
        """Callback của nút Gửi: nhận câu hỏi user và đẩy vào state.

        Chạy ở đầu mỗi rerun (trước khi fragment render), không gọi LLM. Đọc ô
        nhập, bỏ qua nếu rỗng; ngược lại tạo session lần đầu rồi ghi câu hỏi
        vào lịch sử và đánh dấu "đang chờ" qua ``ChatState.ask``, cuối cùng xoá
        ô nhập để hiển thị lại trống.
        """
        user_input = (
            st.session_state.get(self.state.INPUT_KEY) or ""
        ).strip()

        if not user_input:
            return
        
        self.state.ensure_session()
        self.state.ask(user_input) # Đánh dấu "đang chờ", đặt một cờ`PENDING_KEY` , đánh dấu "có câu hỏi cần xử lý" để bước render sau biết mà chạy LLM
        st.session_state[self.state.INPUT_KEY] = ""
