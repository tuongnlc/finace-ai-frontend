"""Node ``generate_answer`` của graph v2.

Step 3.2 (bước cuối): sau khi tool đã tra cứu và ghi ``question_context`` vào
state, dùng prompt final_answer (load từ MLflow Prompt Registry) để sinh câu
trả lời cuối cho user và ghi vào ``state["answer"]``.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from litellm import completion

from config import get_gcp_key
from helper.prompt.prompt_register import PromptRegister
from shared.chat_agent.state import ChatState

# Model dùng để sinh câu trả lời cuối từ context của tool.
FINAL_ANSWER_MODEL = "gemini/gemini-3.5-flash-lite"
# Tên prompt trên MLflow Prompt Registry.
FINAL_ANSWER_PROMPT_NAME = "finance_agent_2026.finance_agent_2026_prompt.final_answer"


@lru_cache(maxsize=1)
def _load_final_answer_prompt_template():
    """Tải prompt template (chưa render) từ MLflow một lần rồi cache lại.

    Trả về ``PromptVersion`` của MLflow, có thể gọi ``.format(**vars)`` nhiều
    lần mà không cần gọi lại mạng.
    """
    return PromptRegister().load_prompt_template(FINAL_ANSWER_PROMPT_NAME)


def generate_answer(state: ChatState) -> dict[str, Any]:
    """Sinh câu trả lời cuối từ ``question``, ``question_context`` và ``chat_historical`` của state."""
    messages = _load_final_answer_prompt_template().format(
        question=state["question"],
        question_context=state.get("question_context", ""),
        chat_historical=state.get("chat_historical", ""),
    )
    # Prompt dạng text được bọc thành 1 message để dùng chung cho chat API.
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]
    response = completion(
        model=FINAL_ANSWER_MODEL,
        api_key=get_gcp_key(),
        messages=messages,
    )
    return {"answer": response.choices[0].message.content}
