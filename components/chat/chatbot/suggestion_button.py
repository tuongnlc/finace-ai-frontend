from __future__ import annotations

import streamlit as st

# Khóa session_state giữ câu hỏi do nút gợi ý đẩy vào, chờ luồng chính xử lý.
PENDING_PROMPT_KEY = "pending_prompt"

# Key của container bọc nút, để scope CSS riêng cho khối gợi ý.
CONTAINER_KEY = "suggestion_buttons"

# Nút gợi ý: hộp ôm vừa text (không kéo full chiều ngang) và chữ nhỏ lại.
STYLES = """
<style>
/* Streamlit gắn class "st-key-<key>" lên container, dùng nó để chỉ style nút gợi ý. */
[class*="st-key-suggestion_buttons"] button {
    width: auto !important;
    font-size: 0.8rem !important;
    padding: 0.25rem 0.7rem !important;
    min-height: 0 !important;
}
</style>
"""


class SuggestionButton:
    """Các nút câu hỏi gợi ý cho user bấm nhanh.

    Khi user bấm một nút, câu hỏi tương ứng được đẩy vào ``PENDING_PROMPT_KEY``
    để luồng chính (caller) đọc ra và xử lý như một câu hỏi thường.
    """

    def __init__(self, questions: list[str]) -> None:
        self.questions = questions

    def _queue_prompt(self, question: str) -> None:
        """Callback của nút: đẩy câu hỏi vào hàng chờ để xử lý ở lần rerun kế tiếp."""
        st.session_state[PENDING_PROMPT_KEY] = question

    def render(self) -> None:
        """Vẽ các nút câu hỏi gợi ý, mỗi câu hỏi một nút xếp dọc, căn trái."""
        st.markdown(STYLES, unsafe_allow_html=True)
        with st.container(key=CONTAINER_KEY):
            for index, question in enumerate(self.questions):
                st.button(
                    question,
                    key=f"suggestion_{index}",
                    on_click=self._queue_prompt,
                    args=(question,),
                )
