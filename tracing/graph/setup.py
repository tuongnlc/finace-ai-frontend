"""Khởi tạo MLflow tracing cho AI Chatbot graph.

Gọi ``setup_tracing()`` MỘT LẦN lúc app khởi động (trước mọi lời gọi graph),
ví dụ ngay cạnh ``warm_up()`` trong ``app.py``.

Hàm được bọc ``@st.cache_resource`` nên chỉ thực thi ở lần gọi đầu cho cả
process và mọi session; các lần Streamlit rerun sau tự động bỏ qua.

Cấu hình đọc theo thứ tự: biến môi trường -> .streamlit/secrets.toml -> mặc định.
"""

from __future__ import annotations

import os

import mlflow
import streamlit as st
from mlflow.entities.trace_location import UnityCatalog

from config import get_secret

# Mặc định; override bằng biến môi trường hoặc secrets.toml.
DEFAULT_TRACKING_URI = "databricks"
DEFAULT_REGISTRY_URI = "databricks-uc"
DEFAULT_EXPERIMENT_NAME = "/Users/nguyenlecattuong21@gmail.com/Trace__AI__FloatingChat"
DEFAULT_UC_CATALOG = "tracing_finance_agent"
DEFAULT_UC_SCHEMA = "agent_floating_chat"
DEFAULT_UC_TABLE_PREFIX = "graph_v2"


def _setting(name: str, default: str = "") -> str:
    """Đọc cấu hình: ưu tiên biến môi trường, fallback secrets.toml, cuối cùng mặc định."""
    return os.environ.get(name) or get_secret(name) or default


@st.cache_resource
def setup_tracing() -> None:
    """Bật MLflow tracing cho graph (chỉ chạy 1 lần nhờ ``@st.cache_resource``).

    - Trỏ tracking/registry sang Databricks.
    - Route trace vào Unity Catalog qua ``trace_location``. Binding UC chỉ gán
      được lúc TẠO experiment, nên experiment phải là mới ở lần chạy đầu.
    - Bật autolog litellm (mọi ``completion()``) và langchain (bao phủ
      LangGraph -> tự trace graph + từng node).
    """
    # MLflow (chế độ tracer provider tách biệt) mặc định KHÔNG đưa span của mình
    # vào OTel context toàn cục. MCP SDK đọc OTel context toàn cục để nhét
    # ``traceparent`` vào ``_meta`` của request JSON-RPC (MCP server đọc ``_meta``
    # để nối span). Không bật cờ này thì MCP SDK không inject gì -> span tool
    # trên server tạo trace mới, nằm ngoài LangGraph.
    os.environ.setdefault("MLFLOW_TRACE_PROPAGATE_TO_OTEL_CONTEXT", "true")

    mlflow.set_tracking_uri(_setting("MLFLOW_TRACKING_URI", DEFAULT_TRACKING_URI))
    mlflow.set_registry_uri(_setting("MLFLOW_REGISTRY_URI", DEFAULT_REGISTRY_URI))

    # Warehouse dùng để truy vấn trace; phải set TRƯỚC khi tạo experiment.
    warehouse_id = _setting("MLFLOW_TRACING_SQL_WAREHOUSE_ID")
    if warehouse_id:
        os.environ["MLFLOW_TRACING_SQL_WAREHOUSE_ID"] = warehouse_id

    # Autolog: litellm bắt mọi completion(); langchain bao phủ LangGraph.
    mlflow.litellm.autolog()
    mlflow.langchain.autolog(run_tracer_inline=True)

    mlflow.set_experiment(
        experiment_name=_setting("MLFLOW_TRACING_EXPERIMENT", DEFAULT_EXPERIMENT_NAME),
        trace_location=UnityCatalog(
            catalog_name=_setting("MLFLOW_TRACING_UC_CATALOG", DEFAULT_UC_CATALOG),
            schema_name=_setting("MLFLOW_TRACING_UC_SCHEMA", DEFAULT_UC_SCHEMA),
            table_prefix=_setting(
                "MLFLOW_TRACING_UC_TABLE_PREFIX", DEFAULT_UC_TABLE_PREFIX
            ),
        ),
    )
