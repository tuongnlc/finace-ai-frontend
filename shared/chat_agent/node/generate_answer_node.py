"""Node ``generate_answer`` của graph v2.

Step 3.2 (bước cuối): sau khi tool đã tra cứu và ghi ``question_context`` vào
state, dùng prompt final_answer để sinh câu trả lời cuối cho user và ghi vào
``state["answer"]``.
"""

from __future__ import annotations

from typing import Any

from litellm import completion

from config import get_gcp_key
from prompt.ai_agent.final_answer import query_understand_prompt as final_answer_prompt
from shared.chat_agent.state import ChatState

# Model dùng để sinh câu trả lời cuối từ context của tool.
FINAL_ANSWER_MODEL = "gemini/gemini-3.5-flash-lite"


def generate_answer(state: ChatState) -> dict[str, Any]:
    """Sinh câu trả lời cuối từ ``question`` và ``question_context`` của tool."""
    messages = [
        {
            "role": message["role"],
            "content": message["content"]
            .replace("{{question}}", state["question"])
            .replace("{{question_context}}", state.get("question_context", "")),
        }
        for message in final_answer_prompt
    ]
    response = completion(
        model=FINAL_ANSWER_MODEL,
        api_key=get_gcp_key(),
        messages=messages,
    )
    return {"answer": response.choices[0].message.content}
