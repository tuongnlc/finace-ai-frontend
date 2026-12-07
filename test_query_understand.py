import os

from dotenv import load_dotenv

load_dotenv()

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

# Client load prompt từ MLflow theo prompt_name (mặc định query_understand),
# parse output trực tiếp thành QueryUnderstandResult (structured output).
# api_key / model_name / base_url truyền động khi gọi model.
client = QueryUnderstandClient()
result_1: QueryUnderstandResult = client.complete(
    question=question,
    question_context=question_context,
    model_name="system.ai.gpt-oss-120b",
    api_key=os.environ["DATABRICKS_TOKEN"],
    base_url=os.environ["DATABRICKS_HOST"].rstrip("/") + "/ai-gateway/mlflow/v1",
)

print(result_1)
print(result_1.model_dump())

print("")
print("")
print("")
result_2: QueryUnderstandResult = client.complete(
    question=question,
    question_context=question_context,
    model_name="gemini/gemini-3.5-flash-lite",
    api_key=os.environ["GCP_PROJECT_1_KEY"],
)
print(result_2)
print(result_2.model_dump())
