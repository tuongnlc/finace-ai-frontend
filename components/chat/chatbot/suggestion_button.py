from __future__ import annotations

import streamlit as st

# Khóa session_state giữ câu hỏi do nút gợi ý đẩy vào, chờ luồng chính xử lý.
PENDING_PROMPT_KEY = "pending_prompt"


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
        """Vẽ các nút câu hỏi gợi ý, mỗi câu hỏi một nút."""
        columns = st.columns(len(self.questions))
        for index, question in enumerate(self.questions):
            columns[index].button(
                question,
                key=f"suggestion_{index}",
                width="stretch",
                on_click=self._queue_prompt,
                args=(question,),
            )
