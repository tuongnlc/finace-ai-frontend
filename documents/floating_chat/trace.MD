# Trace — AI Chatbot graph_v2 (MLflow)

Tài liệu mô tả **logic tracing bằng MLflow** cho AI Chatbot graph.

Phạm vi: cách thiết kế trace, những gì được trace / không được trace, cây span,
khởi tạo, và **cơ chế nối span giữa hai tiến trình** (frontend ↔ MCP server).
Chi tiết luồng graph xem `system_design/graph_v1.MD`.

File liên quan:

| File | Vai trò |
|---|---|
| `tracing/graph/setup.py` | Khởi tạo tracing (gọi 1 lần lúc app start) |
| `components/chat/floating_chat/state.py` | Root span `run_floating_chat_graph` (quanh `run_graph`) |
| `applications/market_info/agents/ai_chatbot/graph_v2.py` | Các node graph (autolog tự trace) |
| `applications/market_info/agents/ai_chatbot/tools/call_mcp.py` | Span `mcp_call_*` + gửi trace context sang MCP server |
| `app.py` | Nơi gọi `setup_tracing()` trước mọi lời gọi graph |
| *(MCP server)* `server/app.py` | Đăng ký `MlflowTracingMiddleware` + `capture_headers` |
| *(MCP server)* `server/tracing.py` | `setup_tracing()` + middleware nối span tool (xem mục 8.4) |

## 1. Tổng quan

Dùng **MLflow Tracing**, route trace vào **Unity Catalog** (cấu hình trong `setup.py`).
Trace hoạt động theo **4 tầng**:

| Tầng | Cơ chế | Bắt gì | Có sẵn? |
|---|---|---|---|
| Khởi tạo | `setup_tracing()` (`@st.cache_resource`) | Set URI, warehouse, experiment, bật autolog | ✅ |
| Tự động | `mlflow.litellm.autolog()` | Mọi `litellm.completion()` | ✅ |
| Tự động | `mlflow.langchain.autolog()` | Graph stream + từng node (LangGraph) | ✅ |
| Thủ công | `mlflow.start_span` trong `run_graph` | Root span `run_floating_chat_graph` | ✅ |
| Thủ công | `mlflow.start_span` quanh MCP call | Tool call `business_financial` / `business_news` | ✅ |

## 2. Cách thiết kế trace

Nguyên tắc:

1. **1 trace / 1 câu hỏi.** Mỗi lần `run_graph()` chạy = một trace độc lập, không gom
   nhiều câu vào một trace.
2. **Root tường minh.** `run_graph` được bọc `mlflow.start_span(name="run_floating_chat_graph")`
   để mỗi trace có một span gốc tên rõ, bao trùm `build_graph().stream(...)`.
3. **Tự động cho LLM + graph.** Không viết tay span cho LLM/node — để autolog lo.
4. **Thủ công cho phần autolog không bắt.** MCP call không phải LLM call lẫn LangChain
   runnable, nên bọc `mlflow.start_span` trong `call_mcp_tool`.

Root span (trong `state.py`):

```python
def run_graph(self, on_node=None):
    question = self.pending_question()
    ...
    with mlflow.start_span(name="run_floating_chat_graph", span_type="CHAIN") as span:
        span.set_inputs({"question": question})
        state = {}
        for chunk in build_graph().stream({"question": question}, stream_mode="updates"):
            ...
        span.set_outputs(state)
    return state
```

Các span con do autolog sinh ra **tự nest** dưới `run_floating_chat_graph` vì cùng
ngữ cảnh (contextvars). Phần gọi MCP đã bỏ `ThreadPoolExecutor` nên **không còn ranh
giới thread** phá context → tracing sạch trong cùng tiến trình.

## 3. Cây span một lần chạy

Mỗi lần chạy chỉ đi **một nhánh** sau `query_understand`:

```
run_floating_chat_graph              ← root (start_span, span_type=CHAIN)
└── LangGraph                         ← langchain autolog
    └── node: query_understand        ← langchain autolog
        └── litellm completion        ← litellm autolog (QueryUnderstandClient.complete)
    │
    ├── (question_type = business_financial)
    │   └── node: business_financial_tool
    │       └── mcp_call_business_financial   ← start_span trong call_mcp_tool
    │
    └── (question_type = news)
        └── node: business_news_tool
            ├── mcp_call_business_news        ← start_span trong call_mcp_tool
            └── litellm completion            ← litellm autolog (_generate_final_answer)
```

Với `irrelevant` / `greeting` / `economy_knowledge`: sau `query_understand` là dừng
(`END`), không vào node tool.

## 4. Những gì được trace

### 4.1. Span `run_floating_chat_graph`

| Trường | Nội dung |
|---|---|
| Inputs | `{"question": <câu hỏi gốc>}` |
| Outputs | `state` cuối: `{result, answer}` |
| Span type | `CHAIN` |
| Latency | Toàn bộ vòng `stream(...)` |
| Status | `OK`, hoặc `ERROR` + exception nếu raise |

### 4.2. Span node (langchain autolog)

| Span | Nguồn |
|---|---|
| `LangGraph` | `graph.stream(...)` — bao các node |
| `query_understand` | node phân loại — chứa span LLM con |
| `business_financial_tool` | node gọi tool số liệu |
| `business_news_tool` | node gọi tool tin tức + sinh câu trả lời — chứa span LLM con |

### 4.3. Span LLM (litellm autolog)

| Vị trí | Hàm |
|---|---|
| Trong `query_understand` | `QueryUnderstandClient.complete()` |
| Trong `business_news_tool` | `_generate_final_answer()` |

Mỗi span LLM ghi: `model`, messages/prompt đã render, `response`, **token usage**,
**cost**, latency.

### 4.4. Span MCP (`mcp_call_*`)

Trong `call_mcp.py`:

```python
with mlflow.start_span(name=f"mcp_call_{tool_name}", span_type="TOOL") as span:
    span.set_inputs({"tool": tool_name, "question": question})
    ...
    span.set_outputs(result)
```

| Trường | Nội dung |
|---|---|
| Inputs | `{"tool", "question"}` |
| Outputs | Kết quả tool (JSON) |
| Span type | `TOOL` |
| Latency | Gồm cả HTTP round-trip tới MCP server |

Bên trong span này, **phía MCP server** tạo thêm span `tool:<tên tool>`
(`span_type=TOOL`) bằng `MlflowTracingMiddleware`, treo dưới `mcp_call_*` qua
`traceparent` (xem mục 8.4):

```
mcp_call_business_news              ← frontend (call_mcp.py)
└── tool:business_news             ← MCP server (MlflowTracingMiddleware)
```

### 4.5. KHÔNG được trace tự động

| Thành phần | Vì sao |
|---|---|
| Logic routing `route_after_understand` | Không phải callable được autolog |
| Load prompt template từ MLflow Prompt Registry | Không phải LLM/langchain call |
| Parse `QueryUnderstandResult` | Xử lý thuần Python |

## 5. Khởi tạo trace — `tracing/graph/setup.py`

`setup_tracing()` bọc `@st.cache_resource` → chỉ thực thi **một lần** cho cả process;
các lần Streamlit rerun sau tự động bỏ qua.

Công việc khi chạy lần đầu:

1. Set `MLFLOW_TRACE_PROPAGATE_TO_OTEL_CONTEXT=true` — để span MLflow có mặt trong
   OTel context toàn cục, phục vụ nối span sang MCP (xem mục 8).
2. Set tracking / registry URI (`databricks` / `databricks-uc`).
3. Set `MLFLOW_TRACING_SQL_WAREHOUSE_ID` (nếu có) — phải set **trước** khi tạo experiment.
4. Bật autolog: `mlflow.litellm.autolog()`, `mlflow.langchain.autolog()`.
5. `mlflow.set_experiment(...)` với `trace_location=UnityCatalog(...)` — binding UC chỉ
   gán được lúc **tạo** experiment.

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

Điều kiện phía Databricks: catalog/schema phải **tồn tại trước**; identity của app cần
quyền ghi schema và quyền dùng warehouse.

## 6. Nối vào app

`setup_tracing()` được gọi trong `app.py` **trước** mọi lời gọi graph. Nếu không gọi,
`start_span` vẫn tạo trace nhưng ghi vào **experiment mặc định**, không vào UC đã cấu hình.

## 7. Hành vi khi Streamlit rerun

- `setup_tracing()` được gọi lại mỗi rerun nhưng `@st.cache_resource` cache → không chạy lại.
- Đổi config giữa lúc chạy **không** có tác dụng cho tới khi **restart process** hoặc
  **clear cache**.
- Sửa code `setup_tracing` cũng làm cache invalidate → chạy lại.

## 8. Cơ chế nối span giữa hai tiến trình (frontend ↔ MCP server)

MCP server là **Databricks App riêng** (không cùng tiến trình, có thể khác máy).
Contextvars **không đi qua ranh giới tiến trình**, nên phải mang `trace_id` / `span_id`
qua đường truyền dưới dạng **W3C Trace Context**.

### 8.1. Nguyên tắc W3C Trace Context

Chuỗi `traceparent` có dạng:

```
00-<trace_id 32 hex>-<parent_span_id 16 hex>-<flags 2 hex>
```

- `trace_id`: xác định trace chung (giữ nguyên xuyên suốt).
- `parent_span_id`: span mà span mới sẽ nest dưới đó.
- Bên nhận dùng `trace_id` + `parent_span_id` này làm **parent** cho span của mình →
  span mới nằm trong cùng trace và đúng vị trí.

### 8.2. Frontend gửi trace context qua 2 kênh

Trong `call_mcp.py`, ngay sau khi mở span `mcp_call_*` (span còn active):

```python
trace_headers = get_tracing_context_headers_for_http_request()
# trace_headers = {"traceparent": "00-<trace_id>-<span_id của mcp_call_*>-01"}
```

Rồi truyền qua **2 kênh song song**:

1. **HTTP header** — cho gateway / tầng trung gian (Databricks ingress) đọc và tự
   tham gia trace:

   ```python
   headers.update(trace_headers)
   http_client = create_mcp_http_client(headers=headers)
   ```

2. **JSON-RPC `_meta`** — mang trace context ở tầng ứng dụng MCP:

   ```python
   result = await session.call_tool(tool_name, arguments=..., meta=trace_headers)
   ```

Hai kênh phục vụ **hai tầng khác nhau**, không phải trùng lặp:
- header → hạ tầng (gateway) **và** middleware tracing của MCP server (server đọc
  header để lấy parent — xem mục 8.4);
- `_meta` → dự phòng ở tầng JSON-RPC (server hiện **in raw để debug**, chưa dùng làm
  parent).

### 8.3. Vai trò của `MLFLOW_TRACE_PROPAGATE_TO_OTEL_CONTEXT`

MLflow (ở chế độ tracer-provider tách biệt) **mặc định không** đẩy span vào OTel context
toàn cục. MCP SDK lại đọc OTel context để tự inject `traceparent` vào `_meta`. Bật cờ
này trong `setup.py` để span MLflow có mặt trong OTel context.

`get_tracing_context_headers_for_http_request()` là lớp "bảo hiểm thứ hai" — vì phần
MCP chạy trong `asyncio.run` (event loop mới), không dựa vào ambient context, nên lấy
header **tường minh** ngay khi span còn active rồi truyền xuống.

### 8.4. Middleware tracing phía MCP server

MCP server là một **FastMCP** app riêng (`server/app.py` + `server/tracing.py`, Databricks
App). Việc nối span làm bằng một **middleware** của FastMCP — khác tiến trình nên không
thể dựa vào contextvars như trong frontend.

**Khởi tạo (import time, fail-fast)** — `server/app.py`:

```python
mcp_server = FastMCP(name="custom-mcp-server")

# BẮT BUỘC: init tracing trước khi có span nào; lỗi thì dừng app ngay.
setup_tracing()

# Ghi mỗi lời gọi tool thành một span MLflow, nối vào trace của process gọi.
mcp_server.add_middleware(MlflowTracingMiddleware())
```

`setup_tracing()` (trong `server/tracing.py`) trỏ tracking/registry sang Databricks và
`set_experiment(..., trace_location=UnityCatalog(...))` **dùng chung** experiment + bảng
UC với frontend → hai bên ghi về cùng một chỗ. Khác frontend, server **không bật
autolog** (tầng tool không dùng litellm/langchain); span tool tạo thủ công.

**Thu thập header** — HTTP middleware lưu header request vào `header_store`:

```python
@combined_app.middleware("http")
async def capture_headers(request: Request, call_next):
    header_store.set(dict(request.headers))
    return await call_next(request)
```

**Nối span** — `MlflowTracingMiddleware.on_call_tool(...)` (hook của FastMCP cho
`tools/call`), rút gọn:

```python
class MlflowTracingMiddleware(Middleware):
    async def on_call_tool(self, context, call_next):
        headers = _incoming_headers(context)          # ưu tiên header_store
        traceparent = (
            headers.get("x-databricks-original-traceparent")
            or headers.get("traceparent")
        )
        if traceparent:
            headers = {**headers, "traceparent": traceparent}

        parent = (
            set_tracing_context_from_http_request_headers(headers)
            if traceparent else nullcontext()
        )
        with parent, mlflow.start_span(
            name=f"tool:{context.message.name}", span_type="TOOL"
        ) as span:
            span.set_inputs(context.message.arguments or {})
            result = await call_next(context)          # chạy tool thật
            span.set_outputs(_tool_outputs(result))
            return result
```

Cơ chế từng bước:

1. **Hook `on_call_tool`**: FastMCP gọi middleware trước khi thực thi mỗi tool
   (`tools/call`) — đúng tầng cần bọc span.
2. **Đọc header**: `_incoming_headers` ưu tiên `header_store` (đã set ở
   `capture_headers`), fallback đọc thẳng
   `context.fastmcp_context.request_context.request.headers`.
3. **Chọn `traceparent`**: ưu tiên **`x-databricks-original-traceparent`** (bản gốc của
   agent) hơn `traceparent` (đã bị gateway sửa — xem 8.5).
4. **Đặt parent**: `set_tracing_context_from_http_request_headers(headers)` trả về
   context manager set span remote làm parent cho span tạo bên trong.
5. **Tạo span**: `mlflow.start_span(name=f"tool:{...}", span_type="TOOL")` → span tool
   nằm cùng trace và nest dưới parent đã chọn. Không có `traceparent` thì vẫn tạo span
   như một trace gốc bình thường.
6. **Ghi IO**: `set_inputs(arguments)` / `set_outputs(parse content)`.

`_request_meta()` chỉ **in raw `_meta`** agent gửi để debug — đọc từ
`context.fastmcp_context.request_context.meta` (FastMCP dựng lại `context.message` chỉ
với `name`/`arguments`, nên `_meta` không còn ở `context.message.meta`).

### 8.5. Hành vi qua Databricks Apps ingress

Log xác nhận: `trace_id` **trùng khớp** giữa frontend và MCP server → nối trace thành
công. Nhưng `traceparent` trên HTTP header đã bị **Databricks Apps ingress (Nephos) ghi
đè**: giữ nguyên `trace_id`, chèn **span của gateway** làm parent rồi forward xuống app.
Giá trị gốc của agent được lưu ở header `x-databricks-original-traceparent`.

| | trace_id | parent_span_id |
|---|---|---|
| Frontend gửi (`_meta` + header gốc) | `f585...e4` | `c9decfa62b582c1f` (`mcp_call_*`) |
| `traceparent` server nhận (đã bị sửa) | `f585...e4` | `3fa57d819b843c73` (span gateway) |
| `x-databricks-original-traceparent` server nhận | `f585...e4` | `c9decfa62b582c1f` (bản gốc) |

Vì middleware **ưu tiên `x-databricks-original-traceparent`**, span tool treo đúng dưới
`mcp_call_*`:

```
mcp_call_* (c9decfa62b582c1f)          ← frontend (mlflow.start_span)
└── tool:business_news                 ← MCP server (MlflowTracingMiddleware)
```

> Nếu đọc `traceparent` (bị ghi đè) thay vì bản gốc, tool span sẽ là **cháu** của
> `mcp_call_*` qua một span trung gian của gateway — đó chính là hiện tượng quan sát được
> trước khi middleware ưu tiên `x-databricks-original-traceparent`.

## 9. Giới hạn & hướng mở rộng

### 9.1. Gắn metadata / tag cho trace

Thêm `user_id`, `session_id`, `question_type` làm tag để filter trên MLflow UI:

```python
mlflow.update_current_trace(tags={"question_type": result.question_type})
```

### 9.2. Sampling

Env `MLFLOW_TRACE_SAMPLING_RATIO` (0–1) — nếu < 1 thì không phải mọi câu hỏi đều được ghi.

## 10. Ghi chú kỹ thuật

- **1 trace / 1 câu hỏi**, root là `run_floating_chat_graph`.
- **Autolog phạm vi toàn process** → trace mọi `litellm.completion()` và callable
  LangChain/langgraph.
- **Async logging mặc định bật** → ghi trace không chặn request.
- **Trong cùng tiến trình** span nối bằng contextvars; **qua MCP server** nối bằng W3C
  `traceparent` (HTTP header) — server dùng `MlflowTracingMiddleware` ƯU TIÊN header gốc
  `x-databricks-original-traceparent` để tránh span gateway chen giữa.
- **`build_graph` dùng `lru_cache`** nhưng autolog patch runtime → vẫn trace mỗi `stream`.
- Phần gọi MCP đã **bỏ `ThreadPoolExecutor`** nên contextvars giữ nguyên → span không
  bị tách trace trong tiến trình frontend.
- **Phía MCP server**: `setup_tracing()` fail-fast lúc import; **không autolog**, span
  tool tạo thủ công trong middleware; dùng chung experiment + bảng UC với frontend.
