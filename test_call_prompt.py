"""Test load và sử dụng prompt local cho bước query_understand.

Prompt được đọc trực tiếp từ ``prompt/ai_agent/query_understand_prompt.py``
(danh sách messages role/content, placeholder dạng ``{{question}}`` /
``{{question_context}}``) thay vì tải từ MLflow Prompt Registry. Đoạn code này
render placeholder -> gọi LLM qua LiteLLM -> parse output thành
QueryUnderstandResult.

Chạy:
    uv run python test_call_prompt.py
"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from litellm import completion

from applications.market_info.services.ai_chatbot.domain_context_service import (
    DomainContextService,
    load_domain_corpus,
)
from applications.schemas.ai_chatbot.query_understand import QueryUnderstandResult
from config import get_secret
from prompt.ai_agent.query_understand_prompt import query_understand_prompt

load_dotenv()

# Model dùng cho bước query_understand (giống graph_v2).
MODEL = "gemini/gemini-3.5-flash-lite"


def _gcp_key() -> str:
    """Lấy GCP key: ưu tiên biến môi trường, fallback .streamlit/secrets.toml."""
    key = os.environ.get("GCP_KEY") or get_secret("GCP_KEY")
    if not key:
        raise RuntimeError(
            "Thiếu cấu hình 'GCP_KEY'. Khai báo trong biến môi trường "
            "hoặc .streamlit/secrets.toml."
        )
    return key


def _extract_text(content) -> str:
    """Lấy phần văn bản từ nội dung model trả về.

    Model reasoning có thể trả ``content`` dạng list các block; bỏ block
    reasoning, chỉ giữ lại text.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        )
    return ""


def render_local_prompt(question: str, question_context: str) -> list[dict]:
    """Render placeholder ``{{...}}`` trong prompt local thành messages cho LLM.

    Prompt local ở dạng list ``{"role", "content"}``; thay ``{{question}}`` và
    ``{{question_context}}`` bằng giá trị thật (giữ nguyên các dấu ngoặc đơn
    trong ví dụ JSON của prompt).
    """
    return [
        {
            "role": message["role"],
            "content": str(message["content"])
            .replace("{{question}}", question)
            .replace("{{question_context}}", question_context),
        }
        for message in query_understand_prompt
    ]


def call_local_prompt(question: str) -> QueryUnderstandResult:
    """Render prompt local, gọi LLM và trả về kết quả đã parse."""
    question_context = DomainContextService().build(load_domain_corpus())
    messages = render_local_prompt(question, question_context)

    response = completion(
        model=MODEL if "/" in MODEL else f"openai/{MODEL}",
        api_key=_gcp_key(),
        messages=messages,
        response_format=QueryUnderstandResult,
    )
    return QueryUnderstandResult.model_validate_json(
        _extract_text(response.choices[0].message.content)
    )


def main() -> None:
    question = "chi so P/E cua PVT"
    print(f"Câu hỏi: {question}\n")
    result = call_local_prompt(question)
    print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
