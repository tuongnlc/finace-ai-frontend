"""
Client gọi LLM cho bước Query Understand.

Load prompt từ MLflow Prompt Registry -> render -> gọi LLM qua LiteLLM
(endpoint OpenAI-compatible) -> parse output thành QueryUnderstandResult
(pydantic model).
"""

from litellm import completion

from applications.schemas.ai_chatbot.query_understand import QueryUnderstandResult
from helper.prompt.prompt_register import PromptRegister

PROVIDER_PREFIX = "openai/"
DEFAULT_PROMPT_NAME = "finance_agent_2026.finance_agent_2026_prompt.query_understand"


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
    """Client gọi LLM cho bước Query Understand qua LiteLLM.

    Prompt được load từ MLflow Prompt Registry theo ``prompt_name`` thay vì
    truyền template local.
    """

    def __init__(self, prompt_name: str = DEFAULT_PROMPT_NAME) -> None:
        self.prompt_name = prompt_name
        self._register = PromptRegister()

    def load_prompt_template(self):
        """Tải prompt template (chưa render) từ MLflow để tầng gọi cache lại.

        Trả về đối tượng PromptVersion của MLflow, có thể gọi ``.format(**vars)``
        nhiều lần mà không cần gọi lại mạng.
        """
        return self._register.load_prompt_template(self.prompt_name)

    def complete(
        self,
        *,
        question: str,
        question_context: str | None = None,
        model_name: str,
        api_key: str,
        base_url: str | None = None,
        prompt_template=None,
    ) -> QueryUnderstandResult:
        """Load prompt từ MLflow, render, gọi LLM và trả về output đã parse.

        ``prompt_template`` cho phép truyền template đã cache (từ
        ``load_prompt_template``) để tránh gọi lại MLflow mỗi lần; bỏ trống thì
        tự load từ MLflow. ``model_name``/``api_key`` được truyền động khi gọi
        model. ``base_url`` chỉ cần cho endpoint tự host (vd Databricks AI
        Gateway); với provider như Gemini (Google AI Studio) thì bỏ trống.
        """
        if prompt_template is None:
            prompt_template = self.load_prompt_template()
        prompt = prompt_template.format(
            question=question,
            question_context=question_context,
        )
        # Prompt dạng text được bọc thành 1 message để dùng chung cho chat API.
        messages = (
            [{"role": "user", "content": prompt}]
            if isinstance(prompt, str)
            else prompt
        )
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
