import os
import litellm

from dotenv import load_dotenv

load_dotenv()

api_key = os.environ["DATABRICKS_TOKEN"]
# Databricks AI Gateway (OpenAI-compatible), same base URL as call_llm.py.
base_url = f"{os.environ['DATABRICKS_HOST'].rstrip('/')}/ai-gateway/mlflow/v1"

messages = [{"role": "user", "content": "Explain recursion in two sentences."}]

# Route through the Databricks AI Gateway: the "openai/" prefix tells LiteLLM
# this is a custom OpenAI-compatible endpoint, not api.openai.com.
resp1 = litellm.completion(
    model="openai/ai_gateway.llm_model.test_qwen",
    api_base=base_url,
    api_key=api_key,
    messages=messages,
)
print("Model 1:", resp1.choices[0].message.content)
print("")
print("")
print("")
resp2 = litellm.completion(
    model="openai/system.ai.gpt-oss-20b",
    api_base=base_url,
    api_key=api_key,
    messages=messages,
)
print("Model 2:", resp2.choices[0].message.content)
print("")
print("")
print("")
# TEST GCP - goi truc tiep Google Gemini (Google AI Studio), KHONG qua Databricks.
# "gemini/" prefix bao LiteLLM dung provider Google AI Studio + api_key, thay vi
# route sang Vertex AI (doi project_id/service account -> loi "Could not resolve project_id").
gcp_key = os.environ["GCP_PROJECT_1_KEY"]
resp3 = litellm.completion(
    model="gemini/gemini-3.5-flash-lite",
    api_key=gcp_key,
    messages=messages,
)
print("Model 3:", resp3.choices[0].message.content)