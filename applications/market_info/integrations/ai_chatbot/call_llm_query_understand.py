"""
Client gọi LLM cho bước Query Understand.

Render prompt -> gọi LLM qua Databricks AI Gateway -> parse output thành
QueryUnderstandResult (structured output của OpenAI SDK).
"""

import os

from dotenv import load_dotenv
from mlflow.genai.prompts.utils import format_prompt
from openai import OpenAI

from applications.schemas.ai_chatbot.query_understand import QueryUnderstandResult

load_dotenv()

DEFAULT_MODEL = "ai_gateway.llm_model.test_qwen"


class QueryUnderstandClient:
    """Client gọi LLM cho bước Query Understand qua Databricks AI Gateway."""

    def __init__(self, model: str = DEFAULT_MODEL) -> None:
        self.model = model
        base_url = os.environ["DATABRICKS_HOST"].rstrip("/") + "/ai-gateway/mlflow/v1"
        self._client = OpenAI(
            api_key=os.environ["DATABRICKS_TOKEN"],
            base_url=base_url,
        )

    def complete(
        self,
        *,
        prompt_template,
        question: str,
        question_context: str | None = None,
    ) -> QueryUnderstandResult:
        """Render prompt, gọi LLM và trả về output đã parse thành pydantic model."""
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
        response = self._client.responses.parse(
            model=self.model,
            input=messages,
            text_format=QueryUnderstandResult,
        )
        return response.output_parsed
