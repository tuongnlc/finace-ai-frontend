# Trace — AI Chatbot graph_v2 (MLflow)

Tài liệu mô tả **logic tracing bằng MLflow** cho AI Chatbot graph:
`applications/market_info/agents/ai_chatbot/graph_v2.py`.

Phạm vi: cách thiết kế trace, những gì được trace / không được trace, cây span,
khởi tạo và các giới hạn. Chi tiết luồng graph xem `system_design/graph_v1.MD`.

File liên quan:

| File | Vai trò |
|---|---|
| `tracing/graph/setup.py` | Khởi tạo tracing (gọi 1 lần lúc app start) |
| `applications/market_info/agents/ai_chatbot/graph_v2.py` | Root span `run_chat` + các node được trace |
| `app.py` | Nơi gọi `setup_tracing()` (chưa nối — xem mục 6) |

## 1. Tổng quan

Dùng **MLflow Tracing**, route trace vào **Unity Catalog** (cấu hình trong `setup.py`).
Trace hoạt động theo **3 tầng**:

| Tầng | Cơ chế | Bắt gì | Có sẵn? |
|---|---|---|---|
| Khởi tạo | `setup_tracing()` (`@st.cache_resource`) | Set URI, warehouse, experiment, bật autolog | ✅ |
| Tự động | `mlflow.litellm.autolog()` | Mọi `litellm.completion()` | ✅ |
| Tự động | `mlflow.langchain.autolog()` | Graph invoke + từng node (LangGraph) | ✅ |
| Thủ công | `@mlflow.trace` trên `run_chat` | Root span tường minh cho mỗi câu hỏi | ✅ |
| Thủ công | `mlflow.start_span` quanh MCP call | Tool call `business_financial` / `business_news` | ⛔ chưa có (mục 8) |

## 2. Cách thiết kế trace

Nguyên tắc:

1. **1 trace / 1 câu hỏi.** Mỗi lần gọi `run_chat` = một trace độc lập, không gom nhiều câu vào một trace.
2. **Root tường minh.** `run_chat` được bọc `@mlflow.trace` để mỗi trace có một span gốc tên rõ,
   bao trùm cả `build_graph()` lẫn `graph.invoke(...)`.
3. **Tự động cho LLM + graph.** Không viết tay span cho LLM/node — để autolog lo.
4. **Thủ công cho phần autolog không bắt.** MCP call không phải LLM call lẫn LangChain runnable,
   nên phải thêm span thủ công nếu muốn thấy.

Root span:

```python
@mlflow.trace(name="run_chat", span_type="CHAIN")
def run_chat(question: str) -> ChatState:
    graph = build_graph()
    return graph.invoke({"question": question})
```

Các span con do autolog sinh ra **tự nest** dưới `run_chat` vì cùng ngữ cảnh (contextvars).
Lưu ý: phần gọi MCP đã bỏ `ThreadPoolExecutor` nên **không còn ranh giới thread** phá context → tracing sạch.

## 3. Cây span một lần chạy

Mỗi lần chạy chỉ đi **một nhánh** sau `query_understand`:

```
run_chat                              ← root (mlflow.trace, span_type=CHAIN)
└── <LangGraph graph invoke>          ← langchain autolog
    └── node: query_understand        ← langchain autolog
        └── litellm completion        ← litellm autolog (QueryUnderstandClient.complete)
    │
    ├── (nếu question_type = business_financial)
    │   └── node: business_financial_tool
    │       └── (KHÔNG có span con — MCP call)
    │
    └── (nếu question_type = news)
        └── node: business_news_tool
            ├── (MCP call — KHÔNG có span)
            └── litellm completion    ← litellm autolog (_generate_final_answer)
```

Với `irrelevant` / `greeting` / `economy_knowledge`: sau `query_understand` là dừng (`END`),
không vào node tool.

## 4. Những gì được trace

### 4.1. Span `run_chat` (do decorator)

| Trường | Nội dung |
|---|---|
| Inputs | `question` (câu hỏi gốc của user) |
| Outputs | `ChatState` cuối: `{question, result, answer}` |
| Span type | `CHAIN` |
| Latency | Toàn bộ hàm (gồm `build_graph()` + `graph.invoke`) |
| Status | `OK`, hoặc `ERROR` + exception/stacktrace nếu raise |
| Metadata | `trace_id`, timestamp, request id, cùng tag gắn thêm (nếu có) |

### 4.2. Span node (langchain autolog)

| Span | Nguồn | Ghi chú |
|---|---|---|
| `<graph invoke>` | `graph.invoke(...)` | Bao các node |
| `query_understand` | node phân loại | Chứa span LLM con |
| `business_financial_tool` | node gọi tool số liệu | Chỉ span node, không có con |
| `business_news_tool` | node gọi tool tin tức + sinh câu trả lời | Chứa span LLM con |

### 4.3. Span LLM (litellm autolog)

| Vị trí | Hàm | Nguồn |
|---|---|---|
| Trong `query_understand` | `QueryUnderstandClient.complete()` | `litellm.completion` |
| Trong `business_news_tool` | `_generate_final_answer()` | `litellm.completion` |

Mỗi span LLM ghi: `model`, `messages`/prompt đã render, `response`, **token usage**, **cost**, latency.

### 4.4. KHÔNG được trace (cần thủ công nếu muốn)

| Thành phần | Vì sao không được trace |
|---|---|
| `call_mcp_tool` + MCP server | Không phải LLM call lẫn LangChain runnable |
| Logic routing `route_after_understand` | Không phải callable được autolog |
| Load prompt template từ MLflow Prompt Registry | Không phải LLM/langchain call |
| Parse `QueryUnderstandResult` | Xử lý thuần Python |
| `call_llm.py` (OpenAI client, luồng khác) | Dùng OpenAI client, không phải litellm; cũng không nằm trong `graph_v2` |

## 5. Khởi tạo trace — `tracing/graph/setup.py`

`setup_tracing()` bọc `@st.cache_resource` → chỉ thực thi **một lần** cho cả process và mọi session;
các lần Streamlit rerun sau tự động bỏ qua.

Công việc khi chạy lần đầu:

1. Set `MLFLOW_TRACKING_URI` / `MLFLOW_REGISTRY_URI` (mặc định `databricks` / `databricks-uc`).
2. Set `MLFLOW_TRACING_SQL_WAREHOUSE_ID` (nếu có) — phải set **trước** khi tạo experiment.
3. Bật autolog: `mlflow.litellm.autolog()`, `mlflow.langchain.autolog()`.
4. `mlflow.set_experiment(...)` với `trace_location=UnityCatalog(...)` — binding UC chỉ gán được
   lúc **tạo** experiment, nên experiment phải là mới ở lần chạy đầu.

Cấu hình (thứ tự: env → `.streamlit/secrets.toml` → mặc định):

| Biến | Mặc định |
|---|---|
| `MLFLOW_TRACKING_URI` | `databricks` |
| `MLFLOW_REGISTRY_URI` | `databricks-uc` |
| `MLFLOW_TRACING_SQL_WAREHOUSE_ID` | *(không có)* |
| `MLFLOW_TRACING_EXPERIMENT` | `/Users/nguyenlecattuong21@gmail.com/Trace__AI__FloatingChat` |
| `MLFLOW_TRACING_UC_CATALOG` | `tracing_finance_agent` |
| `MLFLOW_TRACING_UC_SCHEMA` | `agent_floating_chat` |
| `MLFLOW_TRACING_UC_TABLE_PREFIX` | `graph_v2` |

Điều kiện phía Databricks: catalog/schema phải **tồn tại trước**; identity của app cần quyền ghi
schema và quyền dùng warehouse.

## 6. Nối vào app (chưa làm)

Tracing chỉ hoạt động đúng khi `setup_tracing()` được gọi **trước** mọi lời gọi graph. Hiện
`app.py` **chưa** gọi. Cần thêm cạnh `warm_up()`:

```python
from tracing.graph.setup import setup_tracing

setup_tracing()
```

Nếu không gọi `setup_tracing()`, `@mlflow.trace` vẫn tạo trace nhưng ghi vào **experiment mặc định**
(hoặc có thể không ghi được), không vào UC đã cấu hình.

## 7. Hành vi khi Streamlit rerun

- Streamlit chạy lại `app.py` từ trên xuống mỗi lần tương tác → `setup_tracing()` **được gọi lại**.
- Nhưng `@st.cache_resource` đã cache → các rerun sau **không chạy lại** phần cấu hình.
- Đổi config (env/secrets) giữa lúc chạy **không** có tác dụng cho tới khi **restart process** hoặc
  **clear cache**.
- Sửa code hàm `setup_tracing` cũng làm cache invalidate → chạy lại.

## 8. Giới hạn & hướng mở rộng

### 8.1. Thêm span thủ công cho MCP (Bước tiếp theo)

Bọc `call_mcp_tool` trong node bằng `mlflow.start_span` để thấy input/output và latency của tool:

```python
def call_business_financial(state: ChatState) -> dict[str, Any]:
    with mlflow.start_span(name="mcp.business_financial", span_type="TOOL") as span:
        span.set_inputs({"question": state["question"]})
        answer = call_mcp_tool("business_financial", state["question"])
        span.set_outputs({"answer": answer})
    return {"answer": answer}
```

Tương tự cho `call_business_news`. Đặt span ở **luồng gọi** (bọc quanh `call_mcp_tool`), không
decorate hàm chạy trong thread.

### 8.2. Gắn metadata / tag cho trace

Thêm `user_id`, `session_id`, `question_type` làm tag để filter trên MLflow UI:

```python
mlflow.update_current_trace(tags={"question_type": result.question_type})
```

### 8.3. Sampling

Env `MLFLOW_TRACE_SAMPLING_RATIO` (0–1) — nếu < 1 thì không phải mọi câu hỏi đều được ghi.

## 9. Ghi chú kỹ thuật

- **1 trace / 1 câu hỏi**, root là `run_chat`; không phải gom nhiều câu vào một trace.
- **Autolog phạm vi toàn process** → trace mọi `litellm.completion()` và callable LangChain/langgraph,
  kể cả ngoài chatbot nếu có.
- **Async logging mặc định bật** → ghi trace không chặn request; payload lớn có thể bị cắt theo giới hạn.
- **MCP call không được trace tự động** — phải thêm thủ công (mục 8.1).
- **`build_graph` dùng `lru_cache`** nhưng autolog patch runtime nên vẫn trace bình thường ở mỗi `invoke`.
- Phần gọi MCP đã **bỏ `ThreadPoolExecutor`** nên contextvars giữ nguyên → span không bị tách trace.
