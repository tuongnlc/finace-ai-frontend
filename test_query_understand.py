import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Cho phép import query_understand_prompt từ prompt/ai_agent/
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "prompt" / "ai_agent"))

from query_understand import query_understand_prompt

from applications.market_info.integrations.ai_chatbot.call_llm_query_understand import (
    QueryUnderstandClient,
)
from applications.schemas.ai_chatbot.query_understand import QueryUnderstandResult

people_corpus = ["Tran Hung Huy", "Pham Nhat Vuong"]

business_corpus = ["acb", "hpg"]


# Câu hỏi cần phân tích
question = "Tran Hung Huy la ai?"
question_context = """
người liên quan: {people_corpus}
doanh nghiệp liên quan: {business_corpus}
"""

# Client gọi LLM và parse output trực tiếp thành QueryUnderstandResult
# (structured output) nên không cần xử lý JSON thủ công.
client = QueryUnderstandClient(model="system.ai.gpt-oss-20b")
result: QueryUnderstandResult = client.complete(
    question=question,
    question_context=question_context,
    prompt_template=query_understand_prompt,
)

print(result)
print(result.model_dump())
