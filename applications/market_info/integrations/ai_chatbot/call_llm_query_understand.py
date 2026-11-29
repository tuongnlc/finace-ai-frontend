"""
Client gọi LLM cho bước Query Understand.

Render prompt -> gọi LLM qua LiteLLM (endpoint OpenAI-compatible) -> parse output
thành QueryUnderstandResult (pydantic model).
"""

from litellm import completion
from mlflow.genai.prompts.utils import format_prompt

from applications.schemas.ai_chatbot.query_understand import QueryUnderstandResult

# LiteLLM cần tiền tố provider để biết route request. Databricks AI Gateway là
# endpoint OpenAI-compatible nên model mặc định ở dạng "openai/<model_name>".
# Provider khác (vd "gemini/...") thì truyền thẳng model_name đã có tiền tố.
PROVIDER_PREFIX = "openai/"


def _extract_text(content) -> str:
    """Lấy phần văn bản từ nội dung model trả về.

    Model reasoning có thể trả ``content`` dạng list các block (vd
    ``{"type": "reasoning", ...}`` cho phần suy luận, ``{"type": "text", ...}``
    cho câu trả lời thật). Hàm này bỏ block reasoning, chỉ giữ lại text.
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


class QueryUnderstandClient:
    """Client gọi LLM cho bước Query Understand qua LiteLLM."""

    def complete(
        self,
        *,
        prompt_template,
        question: str,
        question_context: str | None = None,
        model_name: str,
        api_key: str,
        base_url: str | None = None,
    ) -> QueryUnderstandResult:
        """Render prompt, gọi LLM và trả về output đã parse thành pydantic model.

        ``model_name``/``api_key`` được truyền động khi gọi model. ``base_url``
        chỉ cần cho endpoint tự host (vd Databricks AI Gateway); với provider
        như Gemini (Google AI Studio) thì bỏ trống.
        """
        messages = [
            {
                "role": message["role"],
                "content": format_prompt(
                    message["content"],
                    question=question,
                    question_context=question_context,
                ),
            }
            for message in prompt_template
        ]
        model = model_name if "/" in model_name else f"{PROVIDER_PREFIX}{model_name}"
        response = completion(
            model=model,
            api_base=base_url,
            api_key=api_key,
            messages=messages,
            response_format=QueryUnderstandResult,
        )
        return QueryUnderstandResult.model_validate_json(
            _extract_text(response.choices[0].message.content)
        )
