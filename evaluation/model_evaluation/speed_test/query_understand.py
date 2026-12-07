"""
Benchmark so sánh performance các lần gọi LLM cho bước Query Understand.

Đo latency end-to-end của QueryUnderstandClient.complete() cho từng model
giống như trong test_query_understand.py, rồi log metric lên MLflow.
Lưu ý: complete() không stream nên chỉ đo được độ trễ toàn bộ request
(không đo được TTFT hay tokens/giây).

- So sánh latency của hai model là:
    - system.ai.gpt-oss-120b
    - gemini/gemini-3.5-flash-lite
"""

import os
import time

import mlflow
import numpy as np
from dotenv import load_dotenv
from mlflow.entities.trace_location import UnityCatalog

load_dotenv()

from applications.market_info.integrations.ai_chatbot.call_llm_query_understand import (
    QueryUnderstandClient,
)

# Cấu hình model giống các lần gọi trong test_query_understand.py.
MODELS = [
    {
        "model_name": "system.ai.gpt-oss-120b",
        "api_key_env": "DATABRICKS_TOKEN",
        "base_url": os.environ["DATABRICKS_HOST"].rstrip("/") + "/ai-gateway/mlflow/v1",
    },
    {
        "model_name": "gemini/gemini-3.5-flash-lite",
        "api_key_env": "GCP_PROJECT_1_KEY",
        "base_url": None,
    },
]

people_corpus = ["Tran Hung Huy", "Pham Nhat Vuong"]
business_corpus = ["acb", "hpg"]

question = "Tran Hung Huy la ai?"
question_context = """
người liên quan: {people_corpus}
doanh nghiệp liên quan: {business_corpus}
"""

REPEAT = 5  # số lần gọi mỗi model để lấy mẫu latency

client = QueryUnderstandClient()
mlflow.set_tracking_uri("databricks")
mlflow.set_registry_uri("databricks-uc")

# Cấu hình lưu trace vào Unity Catalog. Catalog/schema phải tồn tại trước;
# binding vào UC chỉ gán được LÚC TẠO experiment nên experiment phải là mới.
UC_CATALOG = "finance_agent_2026"
UC_SCHEMA = "tracing_query_understand"
UC_TABLE_PREFIX = "speed_test"
SQL_WAREHOUSE_ID = "c04789d2302b5b55"  # Serverless Starter Warehouse

# Warehouse dùng để truy vấn trace; phải set trước khi tạo experiment.
os.environ["MLFLOW_TRACING_SQL_WAREHOUSE_ID"] = SQL_WAREHOUSE_ID

# Bật tracing cho các lời gọi LLM qua litellm.
mlflow.litellm.autolog()

# set_experiment là upsert; truyền trace_location để route trace vào UC.
mlflow.set_experiment(
    experiment_name="/Users/nguyenlecattuong21@gmail.com/Speed_Comparison__LM_Calling__QueryUnderstand",
    trace_location=UnityCatalog(
        catalog_name=UC_CATALOG,
        schema_name=UC_SCHEMA,
        table_prefix=UC_TABLE_PREFIX,
    ),
)

# Load prompt 1 lần rồi truyền vào để không tính thời gian gọi MLflow vào latency.
prompt_template = client.load_prompt_template()


def benchmark_single_call(
    model_name: str, api_key: str, base_url: str | None
) -> tuple[float, Exception | None]:
    """Gọi một lần complete() và trả về (latency_ms, lỗi nếu có).

    Model reasoning đôi khi trả JSON hỏng nên complete() có thể raise; vẫn đo
    latency và ghi nhận lỗi thay vì làm chết cả benchmark.
    """
    start_time = time.perf_counter()
    error: Exception | None = None
    try:
        client.complete(
            question=question,
            question_context=question_context,
            model_name=model_name,
            api_key=api_key,
            base_url=base_url,
            prompt_template=prompt_template,
        )
    except Exception as exc:  # noqa: BLE001 - benchmark cần bắt mọi lỗi để tiếp tục
        error = exc
    return (time.perf_counter() - start_time) * 1000, error


for model in MODELS:
    model_name = model["model_name"]
    api_key = os.environ[model["api_key_env"]]
    base_url = model["base_url"]

    with mlflow.start_run(run_name=f"query_understand_{model_name}"):
        mlflow.log_param("model", model_name)
        mlflow.log_param("repeat", REPEAT)

        # Warm-up 1 lần để tránh độ trễ kết nối ban đầu.
        benchmark_single_call(model_name, api_key, base_url)

        latency_list = []
        error_count = 0
        for i in range(REPEAT):
            latency_ms, error = benchmark_single_call(model_name, api_key, base_url)
            latency_list.append(latency_ms)
            if error is not None:
                error_count += 1
                print(f"[{model_name}] lần {i + 1}: {latency_ms:.1f} ms | LỖI: {error}")
            else:
                print(f"[{model_name}] lần {i + 1}: {latency_ms:.1f} ms")

        mlflow.log_metric("avg_latency_ms", float(np.mean(latency_list)))
        mlflow.log_metric("p95_latency_ms", float(np.percentile(latency_list, 95)))
        mlflow.log_metric("min_latency_ms", float(np.min(latency_list)))
        mlflow.log_metric("max_latency_ms", float(np.max(latency_list)))
        mlflow.log_metric("error_count", error_count)

        print(
            f"[{model_name}] avg={np.mean(latency_list):.1f} ms | "
            f"p95={np.percentile(latency_list, 95):.1f} ms | "
            f"lỗi={error_count}/{REPEAT}"
        )
