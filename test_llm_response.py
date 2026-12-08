"""
Gọi thử prompt floating_chat ở LOCAL (chưa deploy lên MLflow).

Áp dụng cách gọi LLM giống `call_llm.py` (OpenAI client -> Databricks AI Gateway,
dùng lại helper `ai_gateway_base_url` / `_require` / `_extract_text`), nhưng
render prompt trực tiếp từ `floating_chat_prompt` local thay vì load từ MLflow.
"""

import re

from openai import OpenAI

from applications.market_info.integrations.ai_chatbot.call_llm import (
    DEFAULT_MAX_TOKENS,
    DEFAULT_MODEL,
    _extract_text,
    _require,
    ai_gateway_base_url,
)
from prompt.floating_chat.floating_chat_prompt import floating_chat_prompt

# ---------------------------------------------------------------------------
# Input test local
# ---------------------------------------------------------------------------
user_question = "xin chào"
question_type = "câu hỏi không liên quan"
question_context = ""
format_instructions = (
    "Trả lời trực tiếp bằng văn bản thuần, không bọc JSON hay code block."
)

# Các biến placeholder trong prompt local cần được render.
variables = {
    "format_instructions": format_instructions,
    "user_question": user_question,
    "question_type": question_type,
    "question_context": question_context,
}

# Prompt dùng cú pháp placeholder ``{{var}}`` của MLflow Prompt Registry.
# str.format() sẽ biến ``{{var}}`` thành literal ``{var}`` (không chèn giá trị),
# nên render bằng regex thay thế ``{{var}}`` -> giá trị, mô phỏng MLflow.
_PLACEHOLDER_RE = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def _render(text: str) -> str:
    return _PLACEHOLDER_RE.sub(
        lambda match: str(variables.get(match.group(1), match.group(0))), text
    )


# Prompt là list[dict] role/content -> render từng message.
messages = [
    {"role": message["role"], "content": _render(message["content"])}
    for message in floating_chat_prompt
]

# Cùng logic khởi tạo client như LLMClient._get_client() trong call_llm.py.
client = OpenAI(
    api_key=_require("DATABRICKS_TOKEN"),
    base_url=ai_gateway_base_url(),
    timeout=60,
)

response = client.chat.completions.create(
    model=DEFAULT_MODEL,
    messages=messages,
    max_tokens=DEFAULT_MAX_TOKENS,
)

print("")
print("")
print("")
print(_extract_text(response.choices[0].message.content))
