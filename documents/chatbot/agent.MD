# chat_agent — Cấu trúc code hiện tại

Tài liệu mô tả cấu trúc của package `shared/chat_agent/` (agent hội thoại dùng
LangGraph) tại thời điểm hiện tại.

## 1. Tổng quan

`chat_agent` là tầng orchestration của chatbot tài chính: nhận câu hỏi của user,
phân loại câu hỏi (query understand), rồi quyết định trả lời trực tiếp hay đi
tiếp sang bước tra cứu dữ liệu (đang dựng dần).

- Graph engine: **LangGraph** (`StateGraph`, `START`, `END`, `stream`).
- Gọi model/prompt: **LiteLLM** + **MLflow Prompt Registry** (qua integration).
- Không phụ thuộc Streamlit: tầng chạy graph (`runner`) thuần Python để dùng
  chung cho nhiều nơi (page `financial_chatbot`, khung `floating_chat`, ...).

## 2. Cây thư mục

```
shared/chat_agent/
├── state.py                       # TypedDict ChatState (state của graph)
├── graph_v2.py                    # build_graph(): lắp ráp & compile graph
├── runner.py                      # run_graph(): chạy graph + MLflow tracing
└── node/
    └── query_understand_node.py    # node query_understand + IMMEDIATE_REPLIES
```

Thư mục liên quan (không nằm trong `chat_agent` nhưng là phụ thuộc):

```
config.py                                            # get_gcp_key() (có cache)
shared/integrations/call_llm_query_understand.py     # QueryUnderstandClient
applications/schemas/ai_chatbot/query_understand.py  # QueryUnderstandResult
applications/market_info/agents/ai_chatbot/tools/call_mcp.py  # call_mcp_tool
```

## 3. Vai trò từng file

### `state.py`
Định nghĩa `ChatState` (TypedDict) — state truyền giữa các node:

| Field | Kiểu | Ý nghĩa |
| --- | --- | --- |
| `question` | `str` | Câu hỏi gốc của user (Step 1) |
| `result` | `NotRequired[QueryUnderstandResult]` | Output của `query_understand` |
| `answer` | `NotRequired[str]` | Câu trả lời trả về cho user |

### `node/query_understand_node.py`
Chứa node `query_understand` và các hằng số/cache của bước này:

- `IMMEDIATE_REPLIES`: map `question_type -> câu trả lời tĩnh` cho các nhãn
  `greeting` (chào hỏi) và `irrelevant` (ngoài phạm vi).
- `QUERY_UNDERSTAND_MODEL`: model dùng cho bước phân loại.
- `_get_query_understand_client()`: cache (`lru_cache`) client → tái sử dụng
  kết nối.
- `_get_prompt_template()`: cache prompt template load từ MLflow.
- `query_understand(state)`: gọi `QueryUnderstandClient.complete(...)`, gán
  `result`; nếu `question_type` có trong `IMMEDIATE_REPLIES` thì gán thêm
  `answer`.

### `graph_v2.py`
- Gọi `get_gcp_key()` ở top-level để **warm cache** GCP key ngay khi import.
- `build_graph()` (bọc `@lru_cache(maxsize=1)`): tạo `StateGraph(ChatState)`,
  thêm node `query_understand`, nối cạnh và `graph.compile()`.
  Cache để không dựng lại graph mỗi tin nhắn.
- `route_after_understand(state)`: hàm điều hướng có điều kiện sau
  `query_understand`.
- `FINAL_ANSWER_MODEL` + các helper `_news_question_context` /
  `_generate_final_answer`: hiện **đang comment** (dành cho bước 3.2).

### `runner.py`
- `run_graph(graph, question, on_node=None) -> dict[str, Any]`: chạy graph cho
  một câu hỏi, không đụng `st.session_state`.
  - Mở MLflow span `run_floating_chat_graph` (`span_type="CHAIN"`), log input.
  - `graph.stream({"question": question}, stream_mode="updates")` để nhận tiến
    độ theo từng node.
  - Gọi `on_node(node_name, state)` sau mỗi node (nếu có) để tầng UI cập nhật
    dòng trạng thái.
  - `span.set_outputs(state)` và trả về `state` cuối cùng.

## 4. Luồng chạy (data flow)

```
user input
   │
   ▼
run_graph(graph, question)          # runner.py
   │  (MLflow span + stream updates)
   ▼
START ──▶ query_understand ──▶ route_after_understand ──▶ END
            │(node)                  │(điều hướng)
            │                        ├─ có answer  -> END (trả lời tĩnh)
            ▼                        └─ còn lại    -> END (tầng gọi tự xử lý)
   QueryUnderstandClient.complete()
   → QueryUnderstandResult
```

Sau khi graph trả `state`:

- Nếu `state["answer"]` có giá trị (greeting / irrelevant): tầng gọi hiển thị
  luôn, không gọi thêm model.
- Nếu chỉ có `state["result"]`: tầng gọi dùng `result` để stream câu trả lời
  (bước `final_answer`).

## 5. Phụ thuộc

- `config.get_gcp_key()` — lấy và cache GCP key (env hoặc
  `.streamlit/secrets.toml`).
- `shared.integrations.call_llm_query_understand.QueryUnderstandClient` — load
  prompt từ MLflow Prompt Registry, gọi LiteLLM, parse thành
  `QueryUnderstandResult`.
- `applications.market_info.agents.ai_chatbot.tools.call_mcp.call_mcp_tool` —
  gọi tool MCP (dùng cho các node tool đang dựng).

## 6. Nơi đang sử dụng

- `pages/chatbot/financial_chatbot.py` — import `build_graph` + `run_graph`,
  chạy graph trước khi trả lời.
- `components/chat/floating_chat/state.py` — hiện vẫn import `build_graph` từ
  `applications.market_info.agents.ai_chatbot.graph_v2` (bản market_info), chưa
  chuyển sang bản shared.

## 7. Trạng thái hiện tại & TODO

- Graph hiện chỉ chạy node `query_understand`; `route_after_understand` luôn
  trả `END` (cả 2 nhánh).
- Các node `business_financial_tool` / `business_news_tool` và helper sinh câu
  trả lời cuối đang bị **comment** trong `graph_v2.py`.
- Còn trùng lặp: `applications/market_info/agents/ai_chatbot/graph_v2.py` là bản
  gốc với logic tương tự + `ChatState`/`_gcp_project_key` riêng.
- Naming cần lưu ý: có nhiều class `ChatState` và nhiều file `graph_v2` trong
  repo (shared vs market_info).
