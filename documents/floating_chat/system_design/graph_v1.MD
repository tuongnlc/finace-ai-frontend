# Graph — Luồng Query Understand (bản hiện tại)

Tài liệu mô tả **phiên bản graph hiện tại** của AI Chatbot:
`applications/market_info/agents/ai_chatbot/graph_v2.py`. Đây là bản viết lại luồng chat
theo hướng **LangGraph** .

Kiến trúc mục tiêu gồm **2 node**: `query_understand` → `agent`.
**Hiện tại chỉ triển khai node `query_understand`**; node `agent` sẽ thêm sau.

Phạm vi: cấu trúc graph, state, node, định tuyến và vòng đời state. Chi tiết các tài liệu
khác xem `chat_flow.MD`, `cache_process.MD`, `render.MD`.

## 1. Sơ đồ luồng

```
Step 1: user input
   │
   ▼
[START] ──▶ node query_understand        (Step 2)
               │  gọi QueryUnderstandClient.complete()
               │  → QueryUnderstandResult.question_type
               ▼
         conditional edge: route_after_understand   (Step 3)
               │
      ┌────────┴─────────────────────────┐
      ▼                                  ▼
Step 3.1: trả lời ngay            Step 3.2: chuyển agent
(không liên quan / chào hỏi)      (tin tức / kiến thức)
      │                                  │
      ▼                                  ▼   chưa có node agent
    [END]                        print("Cai nay can tien hanh them sau ...") → [END]
```

Hai node dự kiến:

| Node | Trạng thái | Nhiệm vụ |
|---|---|---|
| `query_understand` | ✅ đã có | Phân loại câu hỏi, gán `question_type` |
| `agent` | ⛔ chưa có | Xử lý câu hỏi liên quan (thêm sau) |

## 2. State — `ChatState`

State là một `TypedDict`, do LangGraph quản lý nội bộ giữa các bước:

```python
class ChatState(TypedDict):
    question: str                               # câu hỏi gốc của user (Step 1)
    result: NotRequired[QueryUnderstandResult]  # output của query_understand
    answer: NotRequired[str]                     # câu trả lời trả về cho user
```

| Field | Bắt buộc | Do ai ghi | Ý nghĩa |
|---|---|---|---|
| `question` | Có | Caller (input của `invoke`) | Câu hỏi gốc của user |
| `result` | Không | node `query_understand` | `QueryUnderstandResult` (xem `chat_flow.MD` mục 4.2) |
| `answer` | Không | node `query_understand` | Chỉ set ở nhánh trả lời ngay (Step 3.1) |

Điểm cần nắm:

- `NotRequired`: lúc bắt đầu chỉ có `question`; `result`/`answer` được sinh trong lúc chạy.
- **Không khai báo reducer** cho key nào → LangGraph dùng mặc định **ghi đè (last-write-wins)**.
  Khác `AgentState` cũ (dùng `operator.add` cho `messages` để cộng dồn lịch sử).
- **Không nhớ giữa các lần gọi**: mỗi `invoke` là một state mới; chưa có `checkpointer` nên đây
  là graph **single-turn**.

## 3. Node `query_understand` (Step 2)

```python
def query_understand(state: ChatState) -> dict[str, Any]:
    result = understand_client.complete(
        question=state["question"],
        model_name=model,            # QUERY_UNDERSTAND_MODEL
        api_key=_gcp_project_key(),  # GCP_KEY
    )
    reply = IMMEDIATE_REPLIES.get(result.question_type)
    if reply is not None:                                  # Step 3.1
        return {"result": result, "answer": reply}
    return {"result": result}                              # Step 3.2
```

1. Gọi `QueryUnderstandClient.complete(...)` → `QueryUnderstandResult`
   (chi tiết client xem `chat_flow.MD` mục 4.1).
2. Nếu `question_type` thuộc `IMMEDIATE_REPLIES` → set luôn `answer`.
3. Ngược lại → chỉ set `result`, để router quyết định bước kế tiếp.

Node **trả về dict update** (partial), không sửa state trực tiếp; LangGraph merge vào state.

## 4. Định tuyến — `route_after_understand` (Step 3)

```python
def route_after_understand(state: ChatState) -> str:
    if state["result"].question_type in IMMEDIATE_REPLIES:   # Step 3.1
        return END
    print("Cai nay can tien hanh them sau ...")              # Step 3.2 (tạm)
    return END
```

Router là **conditional edge**: nó chỉ **đọc** state và **trả về tên bước kế tiếp**
(`END` hoặc tên node), **không** trả dict và không mutate state.

- **Step 3.1** — nhãn nằm trong `IMMEDIATE_REPLIES` → `END` (dừng, `answer` đã có sẵn để trả user).
- **Step 3.2** — còn lại → *tạm thời* in placeholder rồi `END`. Khi thêm node `agent`, thay bằng
  `return "agent"`.

## 5. Bảng nhánh theo `question_type`

`IMMEDIATE_REPLIES` là hằng số module-level (không nằm trong state), ánh xạ nhãn → câu trả lời
tĩnh (trả lời ngay trong code, **không** gọi thêm model):

| `question_type` | Nhánh | Câu trả lời |
|---|---|---|
| `câu hỏi không liên quan` | Step 3.1 (trả lời ngay) | "Xin lỗi, tôi chỉ hỗ trợ các câu hỏi liên quan đến tài chính, chứng khoán và thị trường." |
| `câu chào hỏi` | Step 3.1 (trả lời ngay) | "Xin chào! Tôi là trợ lý tài chính, tôi có thể giúp gì cho bạn?" |
| `tin tức thị trường` | Step 3.2 (→ agent) | *(chờ node agent)* |
| `kiến thức kinh tế` | Step 3.2 (→ agent) | *(chờ node agent)* |

> Thêm một loại "trả lời ngay" mới chỉ cần thêm 1 dòng vào `IMMEDIATE_REPLIES`, không phải sửa
> node hay router.

## 6. Vòng đời state trong một lần `invoke`

State không được "truyền tay" — LangGraph giữ nội bộ và đưa **snapshot** cho từng bước:

```
run_chat(question)
  └─ graph.invoke({"question": ...})       (1) input
        └─ [LangGraph tạo INITIAL STATE]   (2) chỉ gồm key có trong input
              └─ START ─▶ query_understand(state)   (3) node đọc state, trả dict update
                    └─ [MERGE update vào STATE]     (4) reducer (ghi đè)
                          └─ route_after_understand(state)   (5) router đọc state → END
                                └─ invoke trả về STATE CUỐI   (6)
```

Ví dụ với `run_chat("Good morning?")`:

| Bước | State |
|---|---|
| Input | `{"question": "Good morning?"}` |
| Node trả về | `{"result": QUR(chào hỏi), "answer": "Xin chào! ..."}` |
| Sau merge | `{"question": ..., "result": QUR, "answer": "Xin chào! ..."}` |
| Router | `"câu chào hỏi" in IMMEDIATE_REPLIES` → `END` |
| Kết quả | state 3 key, có `answer` |

Với câu liên quan ("Giá vàng hôm nay..."): node chỉ trả `{"result": ...}` → state **không có
`answer`** → router `print(...)` + `END`.

## 7. Cấu hình

| Thành phần | Hằng / biến | Ghi chú |
|---|---|---|
| Model query understand | `QUERY_UNDERSTAND_MODEL` | `gemini/gemini-3.5-flash-lite` |
| API key | `GCP_KEY` | Ưu tiên env, fallback `.streamlit/secrets.toml`; thiếu → `RuntimeError` |
| Client | `_get_query_understand_client()` | Cache bằng `functools.lru_cache(maxsize=1)` (khác `st.cache_resource` của luồng chat) |
| Prompt | MLflow Prompt Registry | `DEFAULT_PROMPT_NAME` trong `call_llm_query_understand.py` |

`build_graph(*, client=None, model=QUERY_UNDERSTAND_MODEL)` cho phép **inject** `client`/`model`
để test mà không cần key thật.

## 8. Cách chạy

```python
from applications.market_info.agents.ai_chatbot.graph_v2 import run_chat

run_chat("Thời tiết hôm nay thế nào?")   # -> answer = câu trả lời "không liên quan"
run_chat("Xin chào")                      # -> answer = câu chào hỏi
run_chat("Giá vàng hôm nay bao nhiêu?")   # -> in "Cai nay can tien hanh them sau ..."
```

`run_chat` trả về **state cuối** (dict) — muốn thấy kết quả phải `print(...)`, không tự hiển thị.

## 9. Giới hạn hiện tại

- **Chỉ có 1 node**: câu hỏi liên quan chưa được xử lý, chỉ in placeholder (Step 3.2).
- **Single-turn**: không có `checkpointer`, state không giữ giữa các lần gọi.
- **Chưa nối vào luồng chat**: `floating_chat` hiện vẫn dùng `ChatState.query_understand_answer()`
  trực tiếp (xem `chat_flow.MD`), chưa gọi graph này.
- **Import hỏng**: `agents/ai_chatbot/__init__.py` còn import từ `graph` (module đã xoá) →
  `import applications.market_info.agents.ai_chatbot` sẽ lỗi `ModuleNotFoundError`.

## 10. Hướng mở rộng — thêm node `agent`

Khi bổ sung node xử lý câu hỏi liên quan, chỉ cần 3 việc trong `build_graph`:

1. `graph.add_node("agent", agent_node)`.
2. Ở `route_after_understand`: thay `print(...) + return END` bằng `return "agent"`.
3. `graph.add_edge("agent", END)`.

Không phải sửa state, `IMMEDIATE_REPLIES`, hay phần router của nhánh "trả lời ngay".

## 11. Ghi chú kỹ thuật

- **"Hiểu (prompt) → quyết (code)"**: `query_understand` lo phần *hiểu* (thêm dấu + gán nhãn);
  việc rẽ nhánh là *quyết định của code* (`if ... in IMMEDIATE_REPLIES`), không để model tự quyết.
- **Nhánh trả lời ngay cố tình không gọi model lớn** → nhanh và rẻ; nội dung lấy từ hằng số tĩnh.
- **Router chỉ đọc state**: node trả dict update, router trả tên bước kế tiếp — tránh nhầm lẫn
  hai loại giá trị trả về của LangGraph.
- **`question_type` phải khớp đúng chuỗi** với nhãn trong prompt/schema
  (`câu hỏi không liên quan`, `câu chào hỏi`). Mô tả `question_type` trong
  `applications/schemas/ai_chatbot/query_understand.py` được đưa vào JSON schema của
  `response_format`, nên cần cập nhật đồng bộ khi thêm nhãn mới.
- **Dòng debug ở cuối file** (`print(run_chat("Good morning?"))`) chạy ngay khi import module —
  nên xoá trước khi nối graph vào luồng chat thật.
