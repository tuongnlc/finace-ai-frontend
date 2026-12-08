"""
Benchmark so sánh accuracy các lần gọi LLM cho bước Query Understand.

Đo accuracy end-to-end của QueryUnderstandClient.complete() cho từng model
giống như trong test_query_understand.py, rồi log metric lên MLflow.
Dùng scorer Correctness của MLflow GenAI (LLM judge) để chấm điểm output so với
ground truth (expected_facts / expected_response).


- So sánh accuracy của bốn model là:
    - system.ai.gpt-oss-120b
    - gemini/gemini-3.5-flash-lite
    - system.ai.gpt-oss-20b
    - system.ai.meta_llama_v3_1_8b_instruct
"""

import os

import mlflow
from dotenv import load_dotenv
from mlflow.entities.trace_location import UnityCatalog
from mlflow.genai.datasets import get_dataset
from mlflow.genai.scorers import Correctness

load_dotenv()

from applications.market_info.integrations.ai_chatbot.call_llm_query_understand import (
    QueryUnderstandClient,
)

# Cấu hình model giống các lần gọi trong test_query_understand.py.
# Các model system.ai.* đều đi qua Databricks AI Gateway; Gemini đi trực tiếp
# qua Google AI Studio nên không cần base_url.
_DATABRICKS_BASE_URL = (
    os.environ["DATABRICKS_HOST"].rstrip("/") + "/ai-gateway/mlflow/v1"
)
MODELS = [
    {
        "model_name": "gemini/gemini-3.5-flash-lite",
        "api_key_env": "GCP_PROJECT_1_KEY",
        "base_url": None,
    },
    {
        "model_name": "system.ai.gpt-oss-20b",
        "api_key_env": "DATABRICKS_TOKEN",
        "base_url": _DATABRICKS_BASE_URL,
    },
]

people_corpus = ["Tran Hung Huy", "Pham Nhat Vuong"]
business_corpus = ["acb", "hpg"]

# Dataset test case chỉ có `question` trong inputs, nên question_context lấy
# giá trị mặc định này mỗi khi input không cung cấp.
DEFAULT_QUESTION_CONTEXT = f"""
người liên quan: {people_corpus}
doanh nghiệp liên quan: {business_corpus}
"""

client = QueryUnderstandClient()
mlflow.set_tracking_uri("databricks")
mlflow.set_registry_uri("databricks-uc")

# Cấu hình lưu trace vào Unity Catalog. Catalog/schema phải tồn tại trước;
# binding vào UC chỉ gán được LÚC TẠO experiment nên experiment phải là mới.
#evaluation_catalog.test_schema.examples

UC_CATALOG = "evaluation_catalog"
UC_SCHEMA = "test_schema"
UC_TABLE_PREFIX = "examples"
# Dataset test case được versioned trên Unity Catalog, tách khỏi code.
DATASET_NAME = f"{UC_CATALOG}.{UC_SCHEMA}.examples"
SQL_WAREHOUSE_ID = "c04789d2302b5b55"  # Serverless Starter Warehouse

# Warehouse dùng để truy vấn trace; phải set trước khi tạo experiment.
os.environ["MLFLOW_TRACING_SQL_WAREHOUSE_ID"] = SQL_WAREHOUSE_ID

# Bật tracing cho các lời gọi LLM qua litellm.
mlflow.litellm.autolog()

# set_experiment là upsert; truyền trace_location để route trace vào UC.
mlflow.set_experiment(
    experiment_name="/Users/nguyenlecattuong21@gmail.com/Model_Accuracy__LM_Calling__QueryUnderstand",
    trace_location=UnityCatalog(
        catalog_name=UC_CATALOG,
        schema_name=UC_SCHEMA,
        table_prefix=UC_TABLE_PREFIX,
    ),
)

# Load bộ test case từ MLflow dataset (versioned trên UC) thay vì hardcode.
eval_dataset = get_dataset(name=DATASET_NAME)

# Load prompt 1 lần rồi truyền vào để không tính thời gian gọi MLflow vào latency.
prompt_template = client.load_prompt_template()


def make_predict_fn(model_name: str, api_key: str, base_url: str | None):
    """Tạo predict_fn cho mlflow.genai.evaluate ứng với một model.

    evaluate truyền từng test case vào predict_fn theo đúng key trong ``inputs``,
    nên tham số phải khớp tên ``question`` / ``question_context``. Output trả về
    dạng chuỗi JSON để Correctness scorer (LLM judge) đọc được.
    """

    def predict_fn(question: str, question_context: str | None = None) -> str:
        result = client.complete(
            question=question,
            question_context=DEFAULT_QUESTION_CONTEXT,
            model_name=model_name,
            api_key=api_key,
            base_url=base_url,
            prompt_template=prompt_template,
        )
        return result.model_dump_json()

    return predict_fn


for model in MODELS:
    model_name = model["model_name"]
    api_key = os.environ[model["api_key_env"]]
    base_url = model["base_url"]

    with mlflow.start_run(run_name=f"query_understand_{model_name}"):
        mlflow.log_param("model", model_name)
        mlflow.log_param("num_examples", len(eval_dataset.to_df()))

        # evaluate tự log metric (vd correctness/mean) vào run đang mở.
        result = mlflow.genai.evaluate(
            data=eval_dataset,
            predict_fn=make_predict_fn(model_name, api_key, base_url),
            scorers=[Correctness()],
        )

        print(f"[{model_name}] metrics={result.metrics}")
