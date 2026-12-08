import os

from dotenv import load_dotenv

load_dotenv()

from applications.market_info.integrations.ai_chatbot.call_llm_query_understand import (
    QueryUnderstandClient,
)
from applications.market_info.services.ai_chatbot.domain_context_service import (
    load_domain_corpus,
)
from applications.schemas.ai_chatbot.query_understand import QueryUnderstandResult

# Corpus thực thể nạp từ data/domain_corpus.json, sẽ được DomainContextService
# render thành chuỗi trước khi đưa vào prompt.
question_context = load_domain_corpus()


# Câu hỏi cần phân tích
question = "Tran Hung Huy la ai?"

# Client load prompt từ MLflow theo prompt_name (mặc định query_understand),
# parse output trực tiếp thành QueryUnderstandResult (structured output).
# api_key / model_name / base_url truyền động khi gọi model.
client = QueryUnderstandClient()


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
